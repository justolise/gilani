import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { mobileApi } from "../api/client";
import type {
  AdminSchool,
  AdminStudentSchoolMembership,
  AdminTeacherApplication,
} from "../api/client";
import { useToast } from "../context/ToastContext";
import { getFriendlyErrorMessage } from "../lib/errors";
import type { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

type ReviewTab = "applications" | "schools" | "memberships";

export function AdminTeacherReviewSection({ accessToken }: { accessToken: string }) {
  const { colors } = useTheme();
  const toast = useToast();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const [tab, setTab] = useState<ReviewTab>("applications");
  const [applications, setApplications] = useState<AdminTeacherApplication[]>([]);
  const [schools, setSchools] = useState<AdminSchool[]>([]);
  const [memberships, setMemberships] = useState<AdminStudentSchoolMembership[]>([]);
  const [applicationStatus, setApplicationStatus] = useState("pending");
  const [schoolStatus, setSchoolStatus] = useState("pending");
  const [membershipStatus, setMembershipStatus] = useState("pending");
  const [applicationNotes, setApplicationNotes] = useState<Record<string, string>>({});
  const [schoolNotes, setSchoolNotes] = useState<Record<string, string>>({});
  const [newSchoolName, setNewSchoolName] = useState("");
  const [newSchoolEmail, setNewSchoolEmail] = useState("");
  const [creatingSchool, setCreatingSchool] = useState(false);
  const [membershipNotes, setMembershipNotes] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      if (tab === "applications") {
        const result = await mobileApi.listAdminTeacherApplications(
          accessToken,
          applicationStatus,
          100,
        );
        setApplications(result.items ?? []);
      } else if (tab === "schools") {
        const result = await mobileApi.listAdminTeacherSchools(accessToken, schoolStatus, 100);
        setSchools(result.items ?? []);
      } else {
        const result = await mobileApi.listAdminStudentSchoolMemberships(
          accessToken,
          membershipStatus,
          100,
        );
        setMemberships(result.items ?? []);
      }
    } catch (err) {
      Alert.alert("Teacher administration", getFriendlyErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [accessToken, tab, applicationStatus, schoolStatus, membershipStatus]);

  useEffect(() => {
    void load();
  }, [load]);

  const reviewApplication = async (
    application: AdminTeacherApplication,
    status: "approved" | "rejected" | "needs_information",
  ) => {
    const note = (applicationNotes[application.id] ?? "").trim();
    if ((status === "rejected" || status === "needs_information") && !note) {
      Alert.alert(
        "Review note required",
        "Add a note before rejecting or requesting more information.",
      );
      return;
    }
    if (
      status === "approved" &&
      application.application_type === "school" &&
      application.school_status !== "verified"
    ) {
      Alert.alert("School not verified", "Verify the school before approving this teacher.");
      return;
    }
    setBusyId(application.id);
    try {
      await mobileApi.reviewAdminTeacherApplication(accessToken, application.id, {
        status,
        ...(note ? { review_note: note } : {}),
      });
      toast.success(
        status === "approved"
          ? "Teacher approved."
          : status === "rejected"
            ? "Application rejected."
            : "More information requested.",
      );
      await load();
    } catch (err) {
      Alert.alert("Review failed", getFriendlyErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const reviewSchool = async (
    school: AdminSchool,
    status: "verified" | "rejected" | "suspended",
  ) => {
    const note = (schoolNotes[school.id] ?? "").trim();
    if ((status === "rejected" || status === "suspended") && !note) {
      Alert.alert("Review note required", "Add a note before rejecting or suspending a school.");
      return;
    }
    setBusyId(school.id);
    try {
      await mobileApi.reviewAdminTeacherSchool(accessToken, school.id, {
        status,
        ...(note ? { review_note: note } : {}),
      });
      toast.success(
        status === "verified"
          ? "School verified."
          : status === "rejected"
            ? "School rejected."
            : "School suspended.",
      );
      await load();
    } catch (err) {
      Alert.alert("School review failed", getFriendlyErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const reviewMembership = async (
    membership: AdminStudentSchoolMembership,
    status: "active" | "rejected",
  ) => {
    const note = (membershipNotes[membership.id] ?? "").trim();
    if (status === "rejected" && !note) {
      Alert.alert("Review note required", "Add a note before rejecting this membership request.");
      return;
    }
    setBusyId(membership.id);
    try {
      await mobileApi.reviewAdminStudentSchoolMembership(accessToken, membership.id, {
        status,
        ...(note ? { review_note: note } : {}),
      });
      toast.success(
        status === "active"
          ? "Student school membership approved."
          : "Membership request rejected.",
      );
      await load();
    } catch (err) {
      Alert.alert("Membership review failed", getFriendlyErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const handleCreateSchool = async () => {
    if (!newSchoolName.trim()) {
      Alert.alert("School name required", "Enter a school name.");
      return;
    }
    setCreatingSchool(true);
    try {
      await mobileApi.createAdminSchool(accessToken, {
        name: newSchoolName.trim(),
        contact_email: newSchoolEmail.trim() || null,
        country: "KE",
        status: "verified",
      });
      toast.success(`Created verified school "${newSchoolName.trim()}".`);
      setNewSchoolName("");
      setNewSchoolEmail("");
      setSchoolStatus("verified");
      await load();
    } catch (err) {
      Alert.alert("Create school failed", getFriendlyErrorMessage(err));
    } finally {
      setCreatingSchool(false);
    }
  };

  return (
    <View style={styles.root}>
      <View style={styles.tabs}>
        {(["applications", "schools", "memberships"] as const).map((value) => (
          <Pressable
            key={value}
            onPress={() => setTab(value)}
            style={[styles.tab, tab === value && styles.tabActive]}
          >
            <Text style={[styles.tabText, tab === value && styles.tabTextActive]}>
              {value === "applications"
                ? "Applications"
                : value === "schools"
                  ? "Schools"
                  : "Memberships"}
            </Text>
          </Pressable>
        ))}
      </View>

      <View style={styles.filters}>
        {(tab === "applications"
          ? [
              ["pending", "Pending"],
              ["needs_information", "Needs info"],
              ["all", "All"],
            ]
          : tab === "schools"
            ? [
                ["pending", "Pending"],
                ["verified", "Verified"],
                ["all", "All"],
              ]
            : [
                ["pending", "Pending"],
                ["active", "Approved"],
                ["rejected", "Rejected"],
                ["all", "All"],
              ]
        ).map(([value, label]) => {
          const active =
            tab === "applications"
              ? applicationStatus === value
              : tab === "schools"
                ? schoolStatus === value
                : membershipStatus === value;
          return (
            <Pressable
              key={value}
              onPress={() => {
                if (tab === "applications") setApplicationStatus(value);
                else if (tab === "schools") setSchoolStatus(value);
                else setMembershipStatus(value);
              }}
              style={[styles.filter, active && styles.filterActive]}
            >
              <Text style={[styles.filterText, active && styles.filterTextActive]}>{label}</Text>
            </Pressable>
          );
        })}
        <Pressable onPress={() => void load()} style={styles.refresh}>
          <Ionicons name="refresh" size={17} color={colors.primary} />
        </Pressable>
      </View>

      {loading ? (
        <View style={styles.loading}>
          <ActivityIndicator color={colors.primary} />
          <Text style={styles.muted}>Loading records…</Text>
        </View>
      ) : (
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
          {tab === "applications" ? (
            applications.length === 0 ? (
              <Text style={styles.empty}>No teacher applications match this filter.</Text>
            ) : (
              applications.map((application) => (
                <View key={application.id} style={styles.card}>
                  <View style={styles.rowBetween}>
                    <Text style={styles.cardTitle}>
                      {application.user_display_name ||
                        application.user_email ||
                        application.user_id}
                    </Text>
                    <Text style={[styles.status, statusStyle(application.status, colors)]}>
                      {application.status.replaceAll("_", " ")}
                    </Text>
                  </View>
                  <Text style={styles.muted}>{application.user_email || application.user_id}</Text>
                  <Text style={styles.body}>
                    {application.application_type === "independent"
                      ? "Independent teacher"
                      : application.school_name || "School-affiliated teacher"}
                    {" · "}
                    {application.years_experience} years
                  </Text>
                  <Text style={styles.body}>Subjects: {application.subjects.join(", ")}</Text>
                  <Text style={styles.body}>
                    Qualifications: {application.qualifications.join(", ")}
                  </Text>
                  <Text style={styles.body}>{application.professional_bio}</Text>
                  {application.application_type === "school" ? (
                    <Text style={styles.muted}>
                      School status: {application.school_status || "unknown"}
                    </Text>
                  ) : null}
                  {application.review_note ? (
                    <Text style={styles.note}>{application.review_note}</Text>
                  ) : null}
                  {["pending", "needs_information"].includes(application.status) ? (
                    <>
                      <TextInput
                        value={applicationNotes[application.id] ?? ""}
                        onChangeText={(value) =>
                          setApplicationNotes((current) => ({
                            ...current,
                            [application.id]: value,
                          }))
                        }
                        placeholder="Administrator note (required for rejection or information request)"
                        placeholderTextColor={colors.textMuted}
                        multiline
                        style={styles.input}
                      />
                      <View style={styles.actions}>
                        <Pressable
                          disabled={
                            busyId === application.id ||
                            (application.application_type === "school" &&
                              application.school_status !== "verified")
                          }
                          onPress={() => void reviewApplication(application, "approved")}
                          style={[styles.action, styles.approve, styles.actionFlex]}
                        >
                          <Text style={styles.actionText}>
                            {busyId === application.id ? "Saving…" : "Approve"}
                          </Text>
                        </Pressable>
                        <Pressable
                          disabled={busyId === application.id}
                          onPress={() => void reviewApplication(application, "needs_information")}
                          style={[styles.action, styles.neutral, styles.actionFlex]}
                        >
                          <Text style={styles.actionText}>Request info</Text>
                        </Pressable>
                        <Pressable
                          disabled={busyId === application.id}
                          onPress={() => void reviewApplication(application, "rejected")}
                          style={[styles.action, styles.reject, styles.actionFlex]}
                        >
                          <Text style={styles.actionText}>Reject</Text>
                        </Pressable>
                      </View>
                    </>
                  ) : null}
                </View>
              ))
            )
          ) : tab === "schools" ? (
            <>
              <View style={styles.card}>
                <Text style={styles.cardTitle}>Create Verified School</Text>
                <TextInput
                  value={newSchoolName}
                  onChangeText={setNewSchoolName}
                  placeholder="School name (e.g. Alliance High School)"
                  placeholderTextColor={colors.textMuted}
                  style={styles.input}
                />
                <TextInput
                  value={newSchoolEmail}
                  onChangeText={setNewSchoolEmail}
                  placeholder="Contact email (optional)"
                  placeholderTextColor={colors.textMuted}
                  autoCapitalize="none"
                  style={styles.input}
                />
                <Pressable
                  disabled={creatingSchool}
                  onPress={() => void handleCreateSchool()}
                  style={[styles.action, styles.approve]}
                >
                  <Text style={styles.actionText}>
                    {creatingSchool ? "Creating…" : "Create Verified School"}
                  </Text>
                </Pressable>
              </View>
              {schools.length === 0 ? (
                <Text style={styles.empty}>No schools match this filter.</Text>
              ) : (
                schools.map((school) => (
                  <View key={school.id} style={styles.card}>
                    <View style={styles.rowBetween}>
                      <Text style={styles.cardTitle}>{school.name}</Text>
                      <Text style={[styles.status, statusStyle(school.status, colors)]}>
                        {school.status}
                      </Text>
                    </View>
                    <Text style={styles.muted}>{school.contact_email || "No contact email"}</Text>
                    {school.website ? <Text style={styles.muted}>{school.website}</Text> : null}
                    {school.address ? <Text style={styles.body}>{school.address}</Text> : null}
                    {school.review_note ? (
                      <Text style={styles.note}>{school.review_note}</Text>
                    ) : null}
                    <TextInput
                      value={schoolNotes[school.id] ?? ""}
                      onChangeText={(value) =>
                        setSchoolNotes((current) => ({ ...current, [school.id]: value }))
                      }
                      placeholder="Administrator note (required for rejection or suspension)"
                      placeholderTextColor={colors.textMuted}
                      multiline
                      style={styles.input}
                    />
                    <View style={styles.actions}>
                      {school.status !== "verified" ? (
                        <Pressable
                          disabled={busyId === school.id}
                          onPress={() => void reviewSchool(school, "verified")}
                          style={[styles.action, styles.approve]}
                        >
                          <Text style={styles.actionText}>Verify</Text>
                        </Pressable>
                      ) : null}
                      {school.status !== "rejected" ? (
                        <Pressable
                          disabled={busyId === school.id}
                          onPress={() => void reviewSchool(school, "rejected")}
                          style={[styles.action, styles.neutral]}
                        >
                          <Text style={styles.actionText}>Reject</Text>
                        </Pressable>
                      ) : null}
                      {school.status !== "suspended" ? (
                        <Pressable
                          disabled={busyId === school.id}
                          onPress={() => void reviewSchool(school, "suspended")}
                          style={[styles.action, styles.reject]}
                        >
                          <Text style={styles.actionText}>Suspend</Text>
                        </Pressable>
                      ) : null}
                    </View>
                  </View>
                ))
              )}
            </>
          ) : memberships.length === 0 ? (
            <Text style={styles.empty}>No student membership requests match this filter.</Text>
          ) : (
            memberships.map((membership) => (
              <View key={membership.id} style={styles.card}>
                <View style={styles.rowBetween}>
                  <Text style={styles.cardTitle}>
                    {membership.student_display_name || membership.student_email}
                  </Text>
                  <Text style={[styles.status, statusStyle(membership.status, colors)]}>
                    {membership.status}
                  </Text>
                </View>
                <Text style={styles.muted}>{membership.student_email}</Text>
                <Text style={styles.body}>
                  {membership.school_name} · {membership.country}
                </Text>
                <Text style={styles.muted}>
                  {[membership.grade_level, membership.curriculum].filter(Boolean).join(" · ") ||
                    "Student profile details unavailable"}
                </Text>
                {membership.review_note ? (
                  <Text style={styles.note}>{membership.review_note}</Text>
                ) : null}
                {membership.status === "pending" ? (
                  <>
                    <TextInput
                      value={membershipNotes[membership.id] ?? ""}
                      onChangeText={(value) =>
                        setMembershipNotes((current) => ({
                          ...current,
                          [membership.id]: value,
                        }))
                      }
                      placeholder="Review note (required if rejecting)"
                      placeholderTextColor={colors.textMuted}
                      multiline
                      style={styles.input}
                    />
                    <View style={styles.actions}>
                      <Pressable
                        disabled={busyId === membership.id}
                        onPress={() => void reviewMembership(membership, "active")}
                        style={[styles.action, styles.approve, styles.actionFlex]}
                      >
                        <Text style={styles.actionText}>Approve</Text>
                      </Pressable>
                      <Pressable
                        disabled={busyId === membership.id}
                        onPress={() => void reviewMembership(membership, "rejected")}
                        style={[styles.action, styles.reject, styles.actionFlex]}
                      >
                        <Text style={styles.actionText}>Reject</Text>
                      </Pressable>
                    </View>
                  </>
                ) : null}
              </View>
            ))
          )}
        </ScrollView>
      )}
    </View>
  );
}

function statusStyle(status: string, colors: ThemeColors) {
  if (status === "approved" || status === "verified" || status === "active")
    return { color: colors.success, borderColor: colors.success };
  if (status === "rejected" || status === "suspended" || status === "revoked")
    return { color: colors.danger, borderColor: colors.danger };
  return { color: colors.warning, borderColor: colors.warning };
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    root: { flex: 1, gap: 8 },
    tabs: { flexDirection: "row", gap: 8, paddingHorizontal: 14, paddingTop: 6 },
    tab: {
      paddingHorizontal: 14,
      paddingVertical: 9,
      borderRadius: 10,
      borderWidth: 1,
      borderColor: colors.border,
    },
    tabActive: { backgroundColor: colors.primary + "18", borderColor: colors.primary },
    tabText: { color: colors.textMuted, fontSize: 12, fontWeight: "700" },
    tabTextActive: { color: colors.primary },
    filters: { flexDirection: "row", gap: 6, alignItems: "center", paddingHorizontal: 14 },
    filter: {
      paddingHorizontal: 10,
      paddingVertical: 6,
      borderRadius: 18,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
    },
    filterActive: { backgroundColor: colors.primary + "18", borderColor: colors.primary },
    filterText: { color: colors.textMuted, fontSize: 11, fontWeight: "700" },
    filterTextActive: { color: colors.primary },
    refresh: { marginLeft: "auto", padding: 8 },
    loading: { flex: 1, alignItems: "center", justifyContent: "center", gap: 8 },
    content: { padding: 14, gap: 10, paddingBottom: 32 },
    card: {
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 14,
      padding: 13,
      gap: 8,
    },
    rowBetween: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "space-between",
      gap: 8,
    },
    cardTitle: { color: colors.text, fontSize: 14, fontWeight: "800", flexShrink: 1 },
    body: { color: colors.text, fontSize: 12, lineHeight: 18 },
    muted: { color: colors.textMuted, fontSize: 11, lineHeight: 16 },
    status: {
      borderWidth: 1,
      borderRadius: 20,
      paddingHorizontal: 8,
      paddingVertical: 3,
      fontSize: 10,
      fontWeight: "800",
      overflow: "hidden",
      textTransform: "capitalize",
    },
    note: {
      color: colors.text,
      backgroundColor: colors.bg,
      borderRadius: 9,
      padding: 9,
      fontSize: 12,
    },
    input: {
      minHeight: 42,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 9,
      color: colors.text,
      padding: 10,
      backgroundColor: colors.bg,
      fontSize: 12,
    },
    actions: { flexDirection: "row", gap: 6, flexWrap: "wrap" },
    action: {
      minHeight: 36,
      paddingHorizontal: 10,
      paddingVertical: 8,
      borderRadius: 9,
      alignItems: "center",
      justifyContent: "center",
    },
    actionFlex: { flex: 1 },
    approve: { backgroundColor: colors.primary },
    neutral: { backgroundColor: colors.border },
    reject: { backgroundColor: colors.danger },
    actionText: { color: colors.white, fontSize: 11, fontWeight: "800" },
    empty: { color: colors.textMuted, textAlign: "center", padding: 24, fontSize: 13 },
  });
