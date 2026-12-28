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

import {
  mobileApi,
  type TeacherAssignmentItem,
  type TeacherLearnerProgressResponse,
  type TeacherSchoolRosterItem,
} from "../api/client";
import { useTheme } from "../theme/ThemeContext";
import type { ThemeColors } from "../theme/colors";

type AssignmentMode = "teacher" | "student";
type AssignmentFilter = "all" | "pending" | "active" | "declined" | "revoked";

interface Props {
  accessToken: string;
  mode: AssignmentMode;
  onBack: () => void;
}

const FILTERS: AssignmentFilter[] = ["all", "pending", "active", "declined", "revoked"];

function formatDate(value: string): string {
  return new Date(value).toLocaleDateString();
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

export function TeacherStudentAssignmentsScreen({ accessToken, mode, onBack }: Props) {
  const { colors } = useTheme();
  const styles = createStyles(colors);
  const [assignments, setAssignments] = useState<TeacherAssignmentItem[]>([]);
  const [progressByStudent, setProgressByStudent] = useState<
    Record<string, TeacherLearnerProgressResponse>
  >({});
  const [expandedProgressId, setExpandedProgressId] = useState<string | null>(null);
  const [progressLoadingId, setProgressLoadingId] = useState<string | null>(null);
  const [studentEmail, setStudentEmail] = useState("");
  const [schoolName, setSchoolName] = useState<string | null>(null);
  const [schoolRoster, setSchoolRoster] = useState<TeacherSchoolRosterItem[] | null>(null);
  const [rosterSearch, setRosterSearch] = useState("");
  const [rosterBusyId, setRosterBusyId] = useState<string | null>(null);
  const [filter, setFilter] = useState<AssignmentFilter>("all");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [progressByStudent, setProgressByStudent] = useState<
    Record<string, TeacherLearnerProgressResponse>
  >({});
  const [expandedProgressId, setExpandedProgressId] = useState<string | null>(null);
  const [progressLoadingId, setProgressLoadingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (mode === "teacher") {
      return mobileApi.listTeacherAssignments(accessToken, filter, 100);
    }
    return mobileApi.listStudentTeacherAssignments(accessToken, filter, 100);
  }, [accessToken, filter, mode]);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const result = await load();
      setAssignments(result.items);
    } catch (error) {
      Alert.alert("Unable to load relationships", errorMessage(error, "Please try again."));
    } finally {
      setLoading(false);
    }
  }, [load]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (mode !== "teacher") return;
    let active = true;
    void mobileApi
      .listTeacherSchoolRoster(accessToken, undefined, 100)
      .then((result) => {
        if (!active) return;
        setSchoolName(result.school_name);
        setSchoolRoster(result.students);
      })
      .catch(() => {
        if (active) setSchoolRoster(null);
      });
    return () => {
      active = false;
    };
  }, [accessToken, mode]);

  const filteredRoster = useMemo(() => {
    const query = rosterSearch.trim().toLowerCase();
    if (!query) return schoolRoster ?? [];
    return (schoolRoster ?? []).filter((student) =>
      [student.display_name, student.grade_level, student.curriculum]
        .filter(Boolean)
        .some((value) => value?.toLowerCase().includes(query)),
    );
  }, [rosterSearch, schoolRoster]);

  const toggleLearnerProgress = async (studentId: string) => {
    if (expandedProgressId === studentId) {
      setExpandedProgressId(null);
      return;
    }
    setExpandedProgressId(studentId);
    if (progressByStudent[studentId]) return;

    setProgressLoadingId(studentId);
    try {
      const summary = await mobileApi.getTeacherLearnerProgress(accessToken, studentId);
      setProgressByStudent((current) => ({ ...current, [studentId]: summary }));
    } catch (error) {
      Alert.alert(
        "Progress unavailable",
        errorMessage(error, "This learner's progress could not be loaded."),
      );
      setExpandedProgressId(null);
    } finally {
      setProgressLoadingId(null);
    }
  };

  const requestRosterStudent = async (student: TeacherSchoolRosterItem) => {
    setRosterBusyId(student.student_id);
    try {
      await mobileApi.createTeacherAssignmentByStudent(accessToken, student.student_id);
      setFilter("all");
      Alert.alert(
        "Request sent",
        "The student must accept before you can access their learning profile.",
      );
      const result = await mobileApi.listTeacherAssignments(accessToken, "all", 100);
      setAssignments(result.items);
    } catch (error) {
      Alert.alert("Request not sent", errorMessage(error, "Please try again."));
    } finally {
      setRosterBusyId(null);
    }
  };

  const createRequest = async () => {
    const email = studentEmail.trim();
    if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      Alert.alert("Check the email", "Enter the student's verified account email.");
      return;
    }
    setSaving(true);
    try {
      await mobileApi.createTeacherAssignment(accessToken, email);
      setStudentEmail("");
      setFilter("all");
      Alert.alert(
        "Request sent",
        "The student must accept before you can access their learning profile.",
      );
      const result = await mobileApi.listTeacherAssignments(accessToken, "all", 100);
      setAssignments(result.items);
    } catch (error) {
      Alert.alert("Request not sent", errorMessage(error, "Please check the email and try again."));
    } finally {
      setSaving(false);
    }
  };

  const revoke = async (assignment: TeacherAssignmentItem) => {
    setBusyId(assignment.id);
    try {
      await mobileApi.revokeTeacherAssignment(accessToken, assignment.id);
      Alert.alert(
        "Relationship ended",
        assignment.status === "pending"
          ? "The pending request was cancelled."
          : "The teacher relationship has ended.",
      );
      await refresh();
    } catch (error) {
      Alert.alert("Unable to end relationship", errorMessage(error, "Please try again."));
    } finally {
      setBusyId(null);
    }
  };

  const endAsStudent = async (assignment: TeacherAssignmentItem) => {
    setBusyId(assignment.id);
    try {
      await mobileApi.endStudentTeacherAssignment(accessToken, assignment.id);
      Alert.alert("Relationship ended", "You ended this teacher relationship.");
      await refresh();
    } catch (error) {
      Alert.alert("Unable to end relationship", errorMessage(error, "Please try again."));
    } finally {
      setBusyId(null);
    }
  };

  const respond = async (assignment: TeacherAssignmentItem, status: "active" | "declined") => {
    setBusyId(assignment.id);
    try {
      await mobileApi.respondToTeacherAssignment(accessToken, assignment.id, status);
      Alert.alert(
        status === "active" ? "Teacher accepted" : "Request declined",
        status === "active"
          ? "You can now work with this teacher."
          : "The teacher has been notified of your decision.",
      );
      await refresh();
    } catch (error) {
      Alert.alert("Unable to update request", errorMessage(error, "Please try again."));
    } finally {
      setBusyId(null);
    }
  };

  const title = mode === "teacher" ? "My Learners" : "My Teachers";
  const description =
    mode === "teacher"
      ? "Request a learning relationship with a verified student. Students must accept before their learning profile is shared."
      : "Review teacher requests. A teacher can access your permitted learning profile only after you accept.";

  const toggleProgress = async (assignment: TeacherAssignmentItem) => {
    if (expandedProgressId === assignment.id) {
      setExpandedProgressId(null);
      return;
    }
    setExpandedProgressId(assignment.id);
    if (progressByStudent[assignment.student_id]) return;

    setProgressLoadingId(assignment.id);
    try {
      const progress = await mobileApi.getTeacherLearnerProgress(
        accessToken,
        assignment.student_id,
      );
      setProgressByStudent((current) => ({
        ...current,
        [assignment.student_id]: progress,
      }));
    } catch (error) {
      setExpandedProgressId(null);
      Alert.alert("Unable to load progress", errorMessage(error, "Please try again."));
    } finally {
      setProgressLoadingId(null);
    }
  };

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
      <Pressable onPress={onBack} style={styles.backButton}>
        <Text style={styles.backText}>‹ Back</Text>
      </Pressable>

      <Text style={styles.eyebrow}>
        {mode === "teacher" ? "TEACHER WORKSPACE" : "LEARNING SUPPORT"}
      </Text>
      <Text style={styles.title}>{title}</Text>
      <Text style={styles.description}>{description}</Text>

      {mode === "teacher" ? (
        <View style={styles.panel}>
          <Text style={styles.sectionTitle}>Request a student relationship</Text>
          <Text style={styles.helper}>
            Enter the student's verified account email. School scope and teacher approval are
            checked by GilaniAI.
          </Text>
          <TextInput
            value={studentEmail}
            onChangeText={setStudentEmail}
            placeholder="student@example.com"
            placeholderTextColor={colors.textMuted}
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            style={styles.input}
          />
          <Pressable
            onPress={() => void createRequest()}
            disabled={saving}
            style={[styles.primaryButton, saving && styles.disabledButton]}
          >
            <Text style={styles.primaryButtonText}>{saving ? "Sending…" : "Send request"}</Text>
          </Pressable>
        </View>
      ) : null}

      {mode === "teacher" && schoolRoster !== null ? (
        <View style={styles.panel}>
          <Text style={styles.sectionTitle}>School student roster</Text>
          <Text style={styles.helper}>
            {schoolName ? `${schoolName} · ` : ""}
            {schoolRoster.length} active student memberships
          </Text>
          <TextInput
            value={rosterSearch}
            onChangeText={setRosterSearch}
            placeholder="Search school roster"
            placeholderTextColor={colors.textMuted}
            style={styles.input}
          />
          {filteredRoster.length === 0 ? (
            <Text style={styles.helper}>No active students match this search.</Text>
          ) : (
            filteredRoster.map((student) => {
              const existing = assignments.find(
                (item) =>
                  item.student_id === student.student_id &&
                  ["pending", "active"].includes(item.status),
              );
              return (
                <View key={student.student_id} style={styles.rosterItem}>
                  <View style={styles.person}>
                    <Text style={styles.personName}>{student.display_name}</Text>
                    <Text style={styles.helper}>
                      {[student.grade_level, student.curriculum].filter(Boolean).join(" · ") ||
                        "Student profile details not shared"}
                    </Text>
                  </View>
                  <Pressable
                    disabled={Boolean(existing) || rosterBusyId === student.student_id}
                    onPress={() => void requestRosterStudent(student)}
                    style={[
                      styles.secondaryButton,
                      (existing || rosterBusyId === student.student_id) && styles.disabledButton,
                    ]}
                  >
                    <Text style={styles.secondaryButtonText}>
                      {rosterBusyId === student.student_id
                        ? "Sending…"
                        : existing?.status === "active"
                          ? "Connected"
                          : existing?.status === "pending"
                            ? "Awaiting consent"
                            : "Request"}
                    </Text>
                  </Pressable>
                </View>
              );
            })
          )}
          <Text style={styles.helper}>
            Roster details are limited to school directory information. Learning activity stays
            private until the student accepts.
          </Text>
        </View>
      ) : null}

      <View style={styles.filterRow}>
        {FILTERS.map((value) => (
          <Pressable
            key={value}
            onPress={() => setFilter(value)}
            style={[styles.filterPill, filter === value && styles.filterPillActive]}
          >
            <Text style={[styles.filterText, filter === value && styles.filterTextActive]}>
              {value === "all" ? "All" : value.replace("_", " ")}
            </Text>
          </Pressable>
        ))}
      </View>

      {loading ? (
        <View style={styles.loading}>
          <ActivityIndicator color={colors.primary} />
          <Text style={styles.helper}>Loading relationships…</Text>
        </View>
      ) : assignments.length === 0 ? (
        <View style={styles.empty}>
          <Text style={styles.sectionTitle}>No relationships found</Text>
          <Text style={styles.helper}>
            {mode === "teacher"
              ? "Send a request to a student. Their learning profile becomes available after they accept."
              : "When a verified teacher requests a relationship, you can review it here."}
          </Text>
        </View>
      ) : (
        assignments.map((assignment) => {
          const personName =
            mode === "teacher"
              ? assignment.student_display_name || "Student"
              : assignment.teacher_display_name || "Verified teacher";
          const subtitle =
            mode === "teacher"
              ? [
                  assignment.student_grade_level,
                  assignment.student_curriculum,
                  assignment.school_name,
                ]
                  .filter(Boolean)
                  .join(" · ")
              : [
                  assignment.teacher_subjects.join(", "),
                  assignment.school_name || "Independent teacher",
                ]
                  .filter(Boolean)
                  .join(" · ");

          return (
            <View key={assignment.id} style={styles.assignmentCard}>
              <View style={styles.cardHeader}>
                <View style={styles.person}>
                  <Text style={styles.personName}>{personName}</Text>
                  {subtitle ? <Text style={styles.helper}>{subtitle}</Text> : null}
                </View>
                <View style={[styles.statusPill, statusStyle(colors, assignment.status)]}>
                  <Text style={styles.statusText}>{assignment.status.replace("_", " ")}</Text>
                </View>
              </View>

              {mode === "student" && assignment.teacher_professional_bio ? (
                <Text style={styles.bodyText}>{assignment.teacher_professional_bio}</Text>
              ) : null}

              {assignment.status === "pending" ? (
                <Text style={styles.helper}>
                  {mode === "teacher"
                    ? "Waiting for the student to accept."
                    : "This teacher is requesting permission to support your learning."}
                </Text>
              ) : assignment.status === "active" ? (
                <Text style={styles.helper}>
                  {mode === "teacher"
                    ? "The student accepted this relationship."
                    : "You accepted this teacher relationship."}
                </Text>
              ) : null}

              {mode === "teacher" && assignment.status === "active" ? (
                <View style={styles.progressSection}>
                  <Pressable
                    onPress={() => void toggleLearnerProgress(assignment.student_id)}
                    disabled={progressLoadingId === assignment.student_id}
                    style={styles.secondaryButton}
                  >
                    <Text style={styles.secondaryButtonText}>
                      {progressLoadingId === assignment.student_id
                        ? "Loading progress…"
                        : expandedProgressId === assignment.student_id
                          ? "Hide learning progress"
                          : "View learning progress"}
                    </Text>
                  </Pressable>
                  {expandedProgressId === assignment.student_id &&
                  progressByStudent[assignment.student_id] ? (
                    <View style={styles.progressPanel}>
                      <View style={styles.progressMetric}>
                        <Text style={styles.helper}>Quiz accuracy</Text>
                        <Text style={styles.progressValue}>
                          {progressByStudent[assignment.student_id].quiz_average_accuracy_percent}%
                        </Text>
                        <Text style={styles.helper}>
                          {progressByStudent[assignment.student_id].quiz_attempts} attempts
                        </Text>
                      </View>
                      <View style={styles.progressMetric}>
                        <Text style={styles.helper}>Study tasks</Text>
                        <Text style={styles.progressValue}>
                          {progressByStudent[assignment.student_id].study_tasks_completed}/
                          {progressByStudent[assignment.student_id].study_tasks_total}
                        </Text>
                        <Text style={styles.helper}>
                          {progressByStudent[assignment.student_id].study_tasks_completion_percent}%
                          completed
                        </Text>
                      </View>
                      <View style={styles.progressMetric}>
                        <Text style={styles.helper}>Upcoming tasks</Text>
                        <Text style={styles.progressValue}>
                          {progressByStudent[assignment.student_id].upcoming_study_tasks}
                        </Text>
                      </View>
                      <Text style={styles.helper}>
                        Last activity:{" "}
                        {progressByStudent[assignment.student_id].last_activity_at
                          ? new Date(
                              progressByStudent[assignment.student_id].last_activity_at as string,
                            ).toLocaleString()
                          : "No recorded activity"}
                      </Text>
                      <Text style={styles.helper}>
                        Aggregate learning metrics only. Private answers, chat messages, and study
                        topics are not shared.
                      </Text>
                    </View>
                  ) : null}
                </View>
              ) : null}

              <Text style={styles.dateText}>Requested {formatDate(assignment.created_at)}</Text>

              {mode === "student" && assignment.status === "active" ? (
                <Text style={styles.helper}>
                  Your teacher can view aggregate quiz performance, study-task completion and
                  upcoming study tasks, but not your chat messages or conversation content.
                </Text>
              ) : null}

              {mode === "teacher" && expandedProgressId === assignment.id ? (
                <View style={styles.panel}>
                  <Text style={styles.sectionTitle}>Learning progress</Text>
                  {progressLoadingId === assignment.id ? (
                    <ActivityIndicator color={colors.primary} />
                  ) : progressByStudent[assignment.student_id] ? (
                    <>
                      <Text style={styles.helper}>
                        Quiz attempts: {progressByStudent[assignment.student_id].quiz_attempts}
                        {" · "}Average accuracy:{" "}
                        {progressByStudent[assignment.student_id].quiz_average_accuracy_percent.toFixed(1)}%
                      </Text>
                      <Text style={styles.helper}>
                        Study tasks: {progressByStudent[assignment.student_id].study_tasks_completed}/
                        {progressByStudent[assignment.student_id].study_tasks_total} completed
                        {" · "}{progressByStudent[assignment.student_id].study_tasks_completion_percent.toFixed(1)}%
                      </Text>
                      <Text style={styles.helper}>
                        Upcoming study tasks: {progressByStudent[assignment.student_id].upcoming_study_tasks}
                      </Text>
                      <Text style={styles.helper}>
                        Last activity:{" "}
                        {progressByStudent[assignment.student_id].last_activity_at
                          ? new Date(
                              progressByStudent[assignment.student_id].last_activity_at!,
                            ).toLocaleString()
                          : "No activity recorded"}
                      </Text>
                      <Text style={styles.helper}>
                        Aggregate metrics only. Chat messages and conversation content remain private.
                      </Text>
                    </>
                  ) : null}
                </View>
              ) : null}

              {mode === "teacher" && assignment.status === "active" ? (
                <View style={styles.actionRow}>
                  <Pressable
                    onPress={() => void toggleProgress(assignment)}
                    disabled={progressLoadingId === assignment.id}
                    style={styles.secondaryButton}
                  >
                    <Text style={styles.secondaryButtonText}>
                      {expandedProgressId === assignment.id ? "Hide progress" : "View progress"}
                    </Text>
                  </Pressable>
                  <Pressable
                    onPress={() => void revoke(assignment)}
                    disabled={busyId === assignment.id}
                    style={styles.secondaryButton}
                  >
                    <Text style={styles.secondaryButtonText}>
                      {busyId === assignment.id ? "Saving…" : "End relationship"}
                    </Text>
                  </Pressable>
                </View>
              ) : null}

              {mode === "teacher" && assignment.status === "pending" ? (
                <Pressable
                  onPress={() => void revoke(assignment)}
                  disabled={busyId === assignment.id}
                  style={styles.secondaryButton}
                >
                  <Text style={styles.secondaryButtonText}>
                    {busyId === assignment.id ? "Saving…" : "Cancel request"}
                  </Text>
                </Pressable>
              ) : null}

              {mode === "student" && assignment.status === "active" ? (
                <Pressable
                  onPress={() => void endAsStudent(assignment)}
                  disabled={busyId === assignment.id}
                  style={styles.secondaryButton}
                >
                  <Text style={styles.secondaryButtonText}>
                    {busyId === assignment.id ? "Saving…" : "End relationship"}
                  </Text>
                </Pressable>
              ) : null}

              {mode === "student" && assignment.status === "pending" ? (
                <View style={styles.actionRow}>
                  <Pressable
                    onPress={() => void respond(assignment, "declined")}
                    disabled={busyId === assignment.id}
                    style={styles.secondaryButton}
                  >
                    <Text style={styles.secondaryButtonText}>Decline</Text>
                  </Pressable>
                  <Pressable
                    onPress={() => void respond(assignment, "active")}
                    disabled={busyId === assignment.id}
                    style={styles.primaryButton}
                  >
                    <Text style={styles.primaryButtonText}>
                      {busyId === assignment.id ? "Saving…" : "Accept teacher"}
                    </Text>
                  </Pressable>
                </View>
              ) : null}
            </View>
          );
        })
      )}
    </ScrollView>
  );
}

function statusStyle(colors: ThemeColors, status: TeacherAssignmentItem["status"]) {
  if (status === "active") return { backgroundColor: colors.success + "20" };
  if (status === "pending") return { backgroundColor: colors.warning + "20" };
  return { backgroundColor: colors.surfaceMuted };
}

function createStyles(colors: ThemeColors) {
  return StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.bg },
    content: { padding: 18, paddingBottom: 36, gap: 14 },
    backButton: { alignSelf: "flex-start", paddingVertical: 6 },
    backText: { color: colors.primary, fontSize: 14, fontWeight: "700" },
    eyebrow: { color: colors.primary, fontSize: 11, fontWeight: "800", letterSpacing: 1.1 },
    title: { color: colors.text, fontSize: 25, fontWeight: "800" },
    description: { color: colors.textMuted, fontSize: 13, lineHeight: 19 },
    panel: {
      padding: 14,
      borderRadius: 14,
      borderWidth: 1,
      borderColor: colors.border,
      backgroundColor: colors.surface,
      gap: 10,
    },
    sectionTitle: { color: colors.text, fontSize: 15, fontWeight: "800" },
    helper: { color: colors.textMuted, fontSize: 12, lineHeight: 18 },
    input: {
      minHeight: 46,
      borderRadius: 10,
      borderWidth: 1,
      borderColor: colors.border,
      backgroundColor: colors.bg,
      color: colors.text,
      paddingHorizontal: 12,
      fontSize: 14,
    },
    primaryButton: {
      minHeight: 42,
      paddingHorizontal: 14,
      paddingVertical: 10,
      borderRadius: 10,
      backgroundColor: colors.primary,
      alignItems: "center",
      justifyContent: "center",
      flex: 1,
    },
    primaryButtonText: { color: colors.white, fontSize: 13, fontWeight: "800" },
    disabledButton: { opacity: 0.55 },
    filterRow: { flexDirection: "row", flexWrap: "wrap", gap: 7 },
    filterPill: {
      paddingHorizontal: 11,
      paddingVertical: 7,
      borderRadius: 999,
      backgroundColor: colors.surfaceMuted,
    },
    filterPillActive: { backgroundColor: colors.primary },
    filterText: {
      color: colors.textMuted,
      fontSize: 11,
      fontWeight: "700",
      textTransform: "capitalize",
    },
    filterTextActive: { color: colors.white },
    loading: { alignItems: "center", gap: 10, paddingVertical: 28 },
    empty: {
      alignItems: "center",
      padding: 24,
      borderRadius: 14,
      borderWidth: 1,
      borderColor: colors.border,
      backgroundColor: colors.surface,
      gap: 8,
    },
    rosterItem: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "space-between",
      gap: 10,
      borderTopWidth: 1,
      borderTopColor: colors.border,
      paddingVertical: 10,
    },
    actionRow: { flexDirection: "row", gap: 8 },
    progressSection: { gap: 8 },
    progressPanel: {
      padding: 12,
      borderRadius: 10,
      backgroundColor: colors.surfaceMuted,
      gap: 10,
    },
    progressMetric: { gap: 2 },
    progressValue: { color: colors.text, fontSize: 19, fontWeight: "800" },
    assignmentCard: {
      padding: 14,
      borderRadius: 14,
      borderWidth: 1,
      borderColor: colors.border,
      backgroundColor: colors.surface,
      gap: 10,
    },
    cardHeader: {
      flexDirection: "row",
      alignItems: "flex-start",
      justifyContent: "space-between",
      gap: 10,
    },
    person: { flex: 1, gap: 4 },
    personName: { color: colors.text, fontSize: 15, fontWeight: "800" },
    statusPill: { borderRadius: 999, paddingHorizontal: 9, paddingVertical: 5 },
    statusText: {
      color: colors.text,
      fontSize: 10,
      fontWeight: "800",
      textTransform: "capitalize",
    },
    bodyText: { color: colors.text, fontSize: 13, lineHeight: 19 },
    dateText: { color: colors.textMuted, fontSize: 11 },
    secondaryButton: {
      minHeight: 40,
      paddingHorizontal: 14,
      paddingVertical: 9,
      borderRadius: 10,
      borderWidth: 1,
      borderColor: colors.border,
      alignItems: "center",
      justifyContent: "center",
      flex: 1,
    },
    secondaryButtonText: { color: colors.text, fontSize: 12, fontWeight: "700" },
  });
}
