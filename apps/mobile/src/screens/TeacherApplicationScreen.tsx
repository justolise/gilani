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
  TeacherApplication,
  TeacherApplicationType,
  TeacherSchoolOption,
} from "../api/client";
import { getFriendlyErrorMessage } from "../lib/errors";
import { useToast } from "../context/ToastContext";
import type { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

type TeacherProfileSummary = {
  application_type: TeacherApplicationType;
  school_id?: string | null;
  subjects: string[];
  qualifications: string[];
  years_experience: number;
  professional_bio: string;
  verification_status: string;
};

function splitItems(value: string): string[] {
  return [
    ...new Set(
      value
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean),
    ),
  ];
}

export function TeacherApplicationScreen({ accessToken }: { accessToken: string }) {
  const { colors } = useTheme();
  const toast = useToast();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const [application, setApplication] = useState<TeacherApplication | null>(null);
  const [teacherProfile, setTeacherProfile] = useState<TeacherProfileSummary | null>(null);
  const [schools, setSchools] = useState<TeacherSchoolOption[]>([]);
  const [applicationType, setApplicationType] = useState<TeacherApplicationType>("independent");
  const [schoolId, setSchoolId] = useState("");
  const [schoolSearch, setSchoolSearch] = useState("");
  const [schoolName, setSchoolName] = useState("");
  const [schoolEmail, setSchoolEmail] = useState("");
  const [schoolWebsite, setSchoolWebsite] = useState("");
  const [subjects, setSubjects] = useState("");
  const [qualifications, setQualifications] = useState("");
  const [yearsExperience, setYearsExperience] = useState("0");
  const [professionalBio, setProfessionalBio] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [withdrawing, setWithdrawing] = useState(false);
  const [error, setError] = useState("");

  const isOpen = Boolean(
    application && ["pending", "needs_information"].includes(application.status),
  );
  const isApproved =
    application?.status === "approved" || teacherProfile?.verification_status === "verified";

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [status, schoolList] = await Promise.all([
        mobileApi.getTeacherApplicationStatus(accessToken),
        mobileApi.listTeacherSchools(accessToken),
      ]);
      const current = status.application ?? null;
      const profile = status.teacher_profile ?? null;
      setApplication(current);
      setTeacherProfile(profile);
      setSchools(schoolList.items ?? []);
      const source = current ?? profile;
      if (source) {
        setApplicationType(source.application_type);
        setSchoolId(source.school_id ?? "");
        setSubjects(source.subjects.join(", "));
        setQualifications(source.qualifications.join(", "));
        setYearsExperience(String(source.years_experience));
        setProfessionalBio(source.professional_bio);
      }
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not load teacher application details."));
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    void load();
  }, [load]);

  const searchSchools = async () => {
    try {
      const result = await mobileApi.listTeacherSchools(accessToken, schoolSearch);
      setSchools(result.items ?? []);
    } catch (err) {
      Alert.alert("School search failed", getFriendlyErrorMessage(err));
    }
  };

  const submit = async () => {
    const subjectItems = splitItems(subjects);
    const qualificationItems = splitItems(qualifications);
    const experience = Number(yearsExperience);
    if (!subjectItems.length || !qualificationItems.length) {
      setError("Enter at least one subject and one qualification.");
      return;
    }
    if (!Number.isInteger(experience) || experience < 0 || experience > 60) {
      setError("Enter years of experience from 0 to 60.");
      return;
    }
    if (professionalBio.trim().length < 30) {
      setError("Your professional summary must contain at least 30 characters.");
      return;
    }
    if (
      applicationType === "school" &&
      !isOpen &&
      !schoolId &&
      (!schoolName.trim() || !schoolEmail.trim())
    ) {
      setError("Select a verified school or provide the school's name and contact email.");
      return;
    }

    setSaving(true);
    setError("");
    try {
      if (isOpen && application) {
        await mobileApi.updateTeacherApplication(accessToken, application.id, {
          subjects: subjectItems,
          qualifications: qualificationItems,
          years_experience: experience,
          professional_bio: professionalBio.trim(),
        });
        toast.success("Your teacher application was updated.");
      } else {
        await mobileApi.submitTeacherApplication(accessToken, {
          application_type: applicationType,
          ...(applicationType === "school"
            ? schoolId
              ? { school_id: schoolId }
              : {
                  school_name: schoolName.trim(),
                  school_contact_email: schoolEmail.trim(),
                  ...(schoolWebsite.trim() ? { school_website: schoolWebsite.trim() } : {}),
                }
            : {}),
          subjects: subjectItems,
          qualifications: qualificationItems,
          years_experience: experience,
          professional_bio: professionalBio.trim(),
        });
        toast.success("Your teacher application has been submitted.");
      }
      await load();
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not submit your teacher application.");
      setError(message);
      Alert.alert("Application not submitted", message);
    } finally {
      setSaving(false);
    }
  };

  const withdraw = async () => {
    if (!application || !isOpen) return;
    setWithdrawing(true);
    try {
      await mobileApi.withdrawTeacherApplication(accessToken, application.id);
      toast.success("Your application has been withdrawn.");
      await load();
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not withdraw your application.");
      Alert.alert("Could not withdraw", message);
    } finally {
      setWithdrawing(false);
    }
  };

  if (loading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator color={colors.primary} />
        <Text style={styles.muted}>Loading teacher application…</Text>
      </View>
    );
  }

  return (
    <ScrollView
      style={styles.root}
      contentContainerStyle={styles.content}
      keyboardShouldPersistTaps="handled"
    >
      <View style={styles.card}>
        <View style={styles.row}>
          <Ionicons name="school-outline" size={22} color={colors.primary} />
          <Text style={styles.title}>
            {isApproved ? "Teacher affiliation" : "Become a teacher"}
          </Text>
        </View>
        <Text style={styles.muted}>
          Apply as an independent teacher or request affiliation with a verified school.
          Administrators review every application before teacher access is granted.
        </Text>
        <Text style={styles.helper}>
          Teacher applications are available to adult accounts. Your age declaration and onboarding
          status are checked by GilaniAI.
        </Text>
      </View>

      {error ? <Text style={styles.error}>{error}</Text> : null}

      {application ? (
        <View style={styles.card}>
          <View style={styles.rowBetween}>
            <Text style={styles.cardTitle}>Latest application</Text>
            <Text style={[styles.status, statusStyle(application.status, colors)]}>
              {application.status.replaceAll("_", " ")}
            </Text>
          </View>
          <Text style={styles.body}>
            {application.application_type === "independent"
              ? "Independent teacher"
              : application.school_name || "School-affiliated teacher"}
          </Text>
          <Text style={styles.muted}>
            Submitted {new Date(application.submitted_at).toLocaleString()}
          </Text>
          {application.review_note ? (
            <View style={styles.note}>
              <Text style={styles.cardTitle}>Administrator feedback</Text>
              <Text style={styles.body}>{application.review_note}</Text>
            </View>
          ) : null}
          {application.status === "pending" ? (
            <Text style={styles.muted}>Your application is awaiting administrator review.</Text>
          ) : null}
        </View>
      ) : null}

      {teacherProfile ? (
        <View style={styles.card}>
          <View style={styles.rowBetween}>
            <Text style={styles.cardTitle}>Teacher profile</Text>
            <Text style={[styles.status, statusStyle(teacherProfile.verification_status, colors)]}>
              {teacherProfile.verification_status}
            </Text>
          </View>
          <Text style={styles.body}>
            {teacherProfile.application_type === "independent"
              ? "Independent teacher"
              : "School-affiliated teacher"}
            {" · "}
            {teacherProfile.subjects.join(", ")}
          </Text>
        </View>
      ) : null}

      <View style={styles.card}>
        <Text style={styles.cardTitle}>
          {isOpen
            ? "Update your application"
            : isApproved
              ? "Request an affiliation change"
              : "Application details"}
        </Text>
        {!isOpen ? (
          <>
            <Text style={styles.label}>Teacher type</Text>
            <View style={styles.row}>
              {(["independent", "school"] as const).map((type) => (
                <Pressable
                  key={type}
                  onPress={() => {
                    setApplicationType(type);
                    setSchoolId("");
                  }}
                  style={[styles.choice, applicationType === type && styles.choiceActive]}
                >
                  <Text
                    style={[styles.choiceText, applicationType === type && styles.choiceTextActive]}
                  >
                    {type === "independent" ? "Independent" : "School-affiliated"}
                  </Text>
                </Pressable>
              ))}
            </View>
          </>
        ) : (
          <Text style={styles.helper}>
            Application type and school cannot be changed while review is in progress.
          </Text>
        )}

        {applicationType === "school" && !isOpen ? (
          <View style={styles.subCard}>
            <Text style={styles.label}>Find a verified school</Text>
            <View style={styles.row}>
              <TextInput
                value={schoolSearch}
                onChangeText={setSchoolSearch}
                placeholder="Search school name"
                placeholderTextColor={colors.textMuted}
                style={[styles.input, { flex: 1 }]}
              />
              <Pressable onPress={searchSchools} style={styles.smallButton}>
                <Ionicons name="search" size={18} color={colors.white} />
              </Pressable>
            </View>
            {schools.slice(0, 8).map((school) => (
              <Pressable
                key={school.id}
                onPress={() => setSchoolId(school.id)}
                style={[styles.schoolOption, schoolId === school.id && styles.choiceActive]}
              >
                <Ionicons
                  name={schoolId === school.id ? "radio-button-on" : "radio-button-off"}
                  size={18}
                  color={colors.primary}
                />
                <Text style={styles.body}>{school.name}</Text>
              </Pressable>
            ))}
            <Pressable
              onPress={() => setSchoolId("")}
              style={[styles.schoolOption, !schoolId && styles.choiceActive]}
            >
              <Ionicons
                name={!schoolId ? "radio-button-on" : "radio-button-off"}
                size={18}
                color={colors.primary}
              />
              <Text style={styles.body}>My school is not listed — register it</Text>
            </Pressable>
            {!schoolId ? (
              <>
                <TextInput
                  value={schoolName}
                  onChangeText={setSchoolName}
                  placeholder="School name"
                  placeholderTextColor={colors.textMuted}
                  style={styles.input}
                />
                <TextInput
                  value={schoolEmail}
                  onChangeText={setSchoolEmail}
                  placeholder="School contact email"
                  keyboardType="email-address"
                  autoCapitalize="none"
                  placeholderTextColor={colors.textMuted}
                  style={styles.input}
                />
                <TextInput
                  value={schoolWebsite}
                  onChangeText={setSchoolWebsite}
                  placeholder="School website (optional, https://…)"
                  autoCapitalize="none"
                  placeholderTextColor={colors.textMuted}
                  style={styles.input}
                />
              </>
            ) : null}
          </View>
        ) : null}

        <Text style={styles.label}>Subjects (comma-separated)</Text>
        <TextInput
          value={subjects}
          onChangeText={setSubjects}
          placeholder="Mathematics, Physics, Chemistry"
          placeholderTextColor={colors.textMuted}
          style={styles.input}
        />
        <Text style={styles.label}>Qualifications (comma-separated)</Text>
        <TextInput
          value={qualifications}
          onChangeText={setQualifications}
          placeholder="BEd, PGDE, BSc Mathematics"
          placeholderTextColor={colors.textMuted}
          style={styles.input}
        />
        <Text style={styles.label}>Years of experience</Text>
        <TextInput
          value={yearsExperience}
          onChangeText={setYearsExperience}
          keyboardType="number-pad"
          placeholder="0"
          placeholderTextColor={colors.textMuted}
          style={styles.input}
        />
        <Text style={styles.label}>Professional summary (minimum 30 characters)</Text>
        <TextInput
          value={professionalBio}
          onChangeText={setProfessionalBio}
          multiline
          textAlignVertical="top"
          maxLength={2000}
          placeholder="Describe your teaching experience, qualifications, and approach to helping learners."
          placeholderTextColor={colors.textMuted}
          style={[styles.input, styles.multiline]}
        />
        <Text style={styles.muted}>{professionalBio.trim().length}/2000 characters</Text>

        <Pressable
          disabled={saving || withdrawing}
          onPress={submit}
          style={[styles.primaryButton, (saving || withdrawing) && styles.disabled]}
        >
          {saving ? (
            <ActivityIndicator color={colors.white} />
          ) : (
            <Text style={styles.primaryButtonText}>
              {isOpen ? "Update application" : "Submit application"}
            </Text>
          )}
        </Pressable>
        {isOpen ? (
          <Pressable
            disabled={saving || withdrawing}
            onPress={withdraw}
            style={styles.secondaryButton}
          >
            <Text style={styles.secondaryButtonText}>
              {withdrawing ? "Withdrawing…" : "Withdraw application"}
            </Text>
          </Pressable>
        ) : null}
        <Pressable onPress={() => void load()} style={styles.secondaryButton}>
          <Text style={styles.secondaryButtonText}>Refresh application status</Text>
        </Pressable>
      </View>
    </ScrollView>
  );
}

function statusStyle(status: string, colors: ThemeColors) {
  if (status === "approved" || status === "verified") {
    return { color: colors.success, borderColor: colors.success };
  }
  if (status === "rejected" || status === "suspended") {
    return { color: colors.danger, borderColor: colors.danger };
  }
  return { color: colors.warning, borderColor: colors.warning };
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    root: { flex: 1, backgroundColor: colors.bg },
    content: { padding: 16, gap: 12, paddingBottom: 36 },
    center: {
      flex: 1,
      alignItems: "center",
      justifyContent: "center",
      gap: 8,
      backgroundColor: colors.bg,
    },
    card: {
      backgroundColor: colors.surface,
      borderRadius: 16,
      borderWidth: 1,
      borderColor: colors.border,
      padding: 14,
      gap: 10,
    },
    subCard: {
      backgroundColor: colors.bg,
      borderRadius: 12,
      borderWidth: 1,
      borderColor: colors.border,
      padding: 12,
      gap: 9,
    },
    row: { flexDirection: "row", alignItems: "center", gap: 8 },
    rowBetween: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "space-between",
      gap: 8,
    },
    title: { color: colors.text, fontSize: 19, fontWeight: "800" },
    cardTitle: { color: colors.text, fontSize: 15, fontWeight: "700" },
    body: { color: colors.text, fontSize: 14, lineHeight: 20 },
    muted: { color: colors.textMuted, fontSize: 12, lineHeight: 18 },
    helper: {
      color: colors.textMuted,
      fontSize: 12,
      lineHeight: 18,
      backgroundColor: colors.bg,
      padding: 10,
      borderRadius: 10,
    },
    label: { color: colors.text, fontSize: 13, fontWeight: "700", marginTop: 4 },
    input: {
      minHeight: 44,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 10,
      paddingHorizontal: 12,
      paddingVertical: 10,
      color: colors.text,
      backgroundColor: colors.bg,
      fontSize: 14,
    },
    multiline: { minHeight: 112, paddingTop: 12 },
    choice: {
      flex: 1,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 10,
      padding: 10,
      alignItems: "center",
    },
    choiceActive: { borderColor: colors.primary, backgroundColor: colors.primary + "18" },
    choiceText: { color: colors.textMuted, fontSize: 12, fontWeight: "700" },
    choiceTextActive: { color: colors.primary },
    schoolOption: {
      flexDirection: "row",
      alignItems: "center",
      gap: 9,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 9,
      padding: 10,
    },
    smallButton: {
      backgroundColor: colors.primary,
      borderRadius: 10,
      minWidth: 44,
      alignItems: "center",
      justifyContent: "center",
    },
    primaryButton: {
      minHeight: 46,
      borderRadius: 11,
      backgroundColor: colors.primary,
      alignItems: "center",
      justifyContent: "center",
      padding: 12,
      marginTop: 4,
    },
    primaryButtonText: { color: colors.white, fontSize: 14, fontWeight: "800" },
    secondaryButton: {
      minHeight: 42,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 10,
      alignItems: "center",
      justifyContent: "center",
      padding: 10,
    },
    secondaryButtonText: { color: colors.text, fontSize: 13, fontWeight: "700" },
    disabled: { opacity: 0.55 },
    status: {
      borderWidth: 1,
      borderRadius: 20,
      paddingHorizontal: 9,
      paddingVertical: 4,
      fontSize: 11,
      fontWeight: "800",
      overflow: "hidden",
      textTransform: "capitalize",
    },
    note: { backgroundColor: colors.bg, borderRadius: 10, padding: 10, gap: 5 },
    error: {
      color: colors.danger,
      fontSize: 13,
      backgroundColor: colors.danger + "18",
      padding: 10,
      borderRadius: 10,
    },
  });
