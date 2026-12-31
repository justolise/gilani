import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import * as DocumentPicker from "expo-document-picker";
import { Ionicons } from "@expo/vector-icons";
import {
  AdminAuditLogItem,
  AdminDailyActivityItem,
  AdminNotificationHealthResponse,
  AdminPlatformReportResponse,
  AdminContactMessage,
  AdminFeedbackItem,
  AdminPaymentItem,
  AdminResourceItem,
  AdminStatsResponse,
  AdminUserItem,
  EscalationItem,
  mobileApi,
} from "../api/client";
import { SkeletonCard } from "../components/SkeletonLoader";
import { AdminTeacherReviewSection } from "./AdminTeacherReviewSection";
import { useToast } from "../context/ToastContext";
import { getFriendlyErrorMessage } from "../lib/errors";
import { useResponsiveLayout } from "../lib/responsive";
import { ADMIN_RESOURCE_PICKER_MIME_TYPES, resolveUploadMimeType } from "../lib/uploads";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

type AdminSection =
  "overview" | "users" | "teachers" | "resources" | "escalations" | "payments" | "comms" | "audit";

function unwrapItems<T>(res: T[] | { items?: T[]; users?: T[] } | null | undefined): T[] {
  if (Array.isArray(res)) return res;
  if (res && Array.isArray(res.items)) return res.items;
  if (res && Array.isArray(res.users)) return res.users;
  return [];
}

export function AdminScreen({ accessToken }: { accessToken: string }) {
  const { colors } = useTheme();
  const toast = useToast();
  const { isTablet, gridColumns, maxContentWidth } = useResponsiveLayout();
  const styles = useMemo(
    () => createStyles(colors, gridColumns, isTablet, maxContentWidth),
    [colors, gridColumns, isTablet, maxContentWidth],
  );

  const [section, setSection] = useState<AdminSection>("overview");
  const [loading, setLoading] = useState(false);

  const [stats, setStats] = useState<AdminStatsResponse | null>(null);
  const [users, setUsers] = useState<AdminUserItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AdminAuditLogItem[]>([]);
  const [notificationHealth, setNotificationHealth] =
    useState<AdminNotificationHealthResponse | null>(null);
  const [activityReport, setActivityReport] = useState<AdminPlatformReportResponse | null>(null);
  const [statusTarget, setStatusTarget] = useState<AdminUserItem | null>(null);
  const [statusReason, setStatusReason] = useState("");
  const [savingStatus, setSavingStatus] = useState(false);
  const [userSearch, setUserSearch] = useState("");
  const [roleChangeReason, setRoleChangeReason] = useState("");
  const [userOffset, setUserOffset] = useState(0);
  const [userTotal, setUserTotal] = useState(0);
  const [escalations, setEscalations] = useState<EscalationItem[]>([]);
  const [escalationNotes, setEscalationNotes] = useState<Record<string, string>>({});
  const [payments, setPayments] = useState<AdminPaymentItem[]>([]);
  const [resources, setResources] = useState<AdminResourceItem[]>([]);
  const [resourceOffset, setResourceOffset] = useState(0);
  const [resourceTotal, setResourceTotal] = useState(0);
  const [contacts, setContacts] = useState<AdminContactMessage[]>([]);
  const [subscribersCount, setSubscribersCount] = useState(0);
  const [feedbackItems, setFeedbackItems] = useState<AdminFeedbackItem[]>([]);

  const [broadcastTitle, setBroadcastTitle] = useState("");
  const [broadcastBody, setBroadcastBody] = useState("");
  const [sendingBroadcast, setSendingBroadcast] = useState(false);

  const [resTitle, setResTitle] = useState("");
  const [resCurriculum, setResCurriculum] = useState("KNEC KCSE");
  const [resSubject, setResSubject] = useState("");
  const [resLevel, setResLevel] = useState("Form 4");
  const [uploadingResource, setUploadingResource] = useState(false);

  const loadSection = useCallback(
    async (target: AdminSection, search?: string, offset = 0) => {
      setLoading(true);
      try {
        if (target === "overview") {
          const [statsResult, healthResult, reportResult] = await Promise.allSettled([
            mobileApi.getAdminStats(accessToken),
            mobileApi.getAdminNotificationHealth(accessToken),
            mobileApi.getAdminActivityReport(accessToken, 30),
          ]);
          if (statsResult.status === "fulfilled") setStats(statsResult.value);
          if (healthResult.status === "fulfilled") setNotificationHealth(healthResult.value);
          if (reportResult.status === "fulfilled") setActivityReport(reportResult.value);
        } else if (target === "users") {
          const res = await mobileApi.listAdminUsers(accessToken, search, 50, offset);
          setUsers(res.users);
          setUserTotal(res.total);
          setUserOffset(offset);
        } else if (target === "resources") {
          const res = await mobileApi.listAdminResources(accessToken, 50, offset);
          setResources(res.items || []);
          setResourceTotal(res.total || 0);
          setResourceOffset(offset);
        } else if (target === "escalations") {
          const res = await mobileApi.listAdminEscalations(accessToken);
          setEscalations(unwrapItems(res));
        } else if (target === "payments") {
          const res = await mobileApi.listAdminPayments(accessToken);
          setPayments(unwrapItems(res));
        } else if (target === "audit") {
          const result = await mobileApi.listAdminAuditLogs(accessToken, { limit: 50, offset: 0 });
          setAuditLogs(result.items);
        } else if (target === "comms") {
          const [c, sub, fb] = await Promise.allSettled([
            mobileApi.listAdminContactMessages(accessToken),
            mobileApi.listAdminNewsletterSubscribers(accessToken),
            mobileApi.listAdminFeedback(accessToken),
          ]);
          if (c.status === "fulfilled") setContacts(unwrapItems(c.value));
          if (sub.status === "fulfilled") setSubscribersCount(unwrapItems(sub.value).length);
          if (fb.status === "fulfilled") setFeedbackItems(unwrapItems(fb.value));
        }
      } catch (err) {
        Alert.alert("Admin Error", getFriendlyErrorMessage(err));
      } finally {
        setLoading(false);
      }
    },
    [accessToken],
  );

  useEffect(() => {
    void loadSection(section, userSearch);
  }, [section]); // eslint-disable-line react-hooks/exhaustive-deps

  const inspectAccountDeletion = async (userId: string, email?: string | null) => {
    try {
      const status = await mobileApi.getAdminAccountDeletionStatus(accessToken, userId);
      const details = [
        `Status: ${status.status}`,
        `Stage: ${status.stage || "—"}`,
        `Attempts: ${status.attempts}`,
        `Last failure: ${status.last_error_category || "None"}`,
        `Next retry: ${status.next_attempt_at ? new Date(status.next_attempt_at).toLocaleString() : "Not scheduled"}`,
      ].join("\n");
      const canRetry =
        Boolean(status.event_id) &&
        ["pending", "failed"].includes(status.status) &&
        status.attempts > 0;
      Alert.alert(
        "Account deletion status",
        `${email || userId}\n\n${details}`,
        canRetry
          ? [
              { text: "Close", style: "cancel" },
              {
                text: "Retry now",
                style: "destructive",
                onPress: () => {
                  const reason = roleChangeReason.trim();
                  if (reason.length < 10) {
                    Alert.alert(
                      "Audit reason required",
                      "Enter an administrator audit reason of at least 10 characters in the field above.",
                    );
                    return;
                  }
                  Alert.alert(
                    "Confirm deletion retry",
                    "This queues the existing deletion job immediately. It does not create a new request or bypass owner confirmation.",
                    [
                      { text: "Cancel", style: "cancel" },
                      {
                        text: "Retry",
                        style: "destructive",
                        onPress: () => {
                          void mobileApi
                            .retryAdminAccountDeletion(accessToken, status.event_id!, reason)
                            .then(() => {
                              setRoleChangeReason("");
                              toast.success("Deletion job queued for immediate retry.");
                            })
                            .catch((err) =>
                              Alert.alert("Retry failed", getFriendlyErrorMessage(err)),
                            );
                        },
                      },
                    ],
                  );
                },
              },
            ]
          : [{ text: "Close" }],
      );
    } catch (err) {
      Alert.alert("Deletion status unavailable", getFriendlyErrorMessage(err));
    }
  };

  const updateEscalation = async (
    escalationId: string,
    status: "in_review" | "resolved" | "closed",
  ) => {
    const note = escalationNotes[escalationId]?.trim() ?? "";
    if (status === "resolved" && !note) {
      Alert.alert(
        "Resolution note required",
        "Add a resolution note before resolving this escalation.",
      );
      return;
    }
    try {
      await mobileApi.reviewTeacherEscalation(accessToken, escalationId, {
        status,
        resolution_note: status === "resolved" ? note : undefined,
      });
      setEscalationNotes((current) => ({ ...current, [escalationId]: "" }));
      toast.success(
        status === "in_review"
          ? "Escalation claimed for review."
          : `Escalation marked as ${status}.`,
      );
      await loadSection("escalations");
    } catch (err) {
      Alert.alert("Escalation update failed", getFriendlyErrorMessage(err));
    }
  };

  const handleUploadResource = async () => {
    if (!resTitle.trim() || !resSubject.trim()) {
      Alert.alert("Missing details", "Enter a resource title and subject first.");
      return;
    }
    const picked = await DocumentPicker.getDocumentAsync({
      type: ADMIN_RESOURCE_PICKER_MIME_TYPES,
      copyToCacheDirectory: true,
    });
    if (picked.canceled || !picked.assets?.[0]) return;
    const asset = picked.assets[0];
    const name = asset.name || `resource-${Date.now()}.pdf`;
    setUploadingResource(true);
    try {
      await mobileApi.uploadAdminResource(
        accessToken,
        {
          uri: asset.uri,
          name,
          type: resolveUploadMimeType(name, asset.mimeType),
        },
        {
          title: resTitle.trim(),
          curriculum: resCurriculum.trim() || "KNEC KCSE",
          subject: resSubject.trim(),
          level: resLevel.trim() || "Grade 1",
          resource_type: "notes",
        },
      );
      setResTitle("");
      setResSubject("");
      toast.success("Resource uploaded as a draft.");
      void loadSection("resources", undefined, 0);
    } catch (err) {
      Alert.alert("Upload failed", getFriendlyErrorMessage(err, "Could not upload resource."));
    } finally {
      setUploadingResource(false);
    }
  };

  const handleBroadcast = async () => {
    if (!broadcastTitle.trim() || !broadcastBody.trim()) return;
    setSendingBroadcast(true);
    try {
      await mobileApi.broadcastAdminNotification(accessToken, {
        title: broadcastTitle.trim(),
        message: broadcastBody.trim(),
        type: "announcement",
      });
      setBroadcastTitle("");
      setBroadcastBody("");
      toast.success("Broadcast sent to all users.");
    } catch (err) {
      Alert.alert("Broadcast failed", getFriendlyErrorMessage(err));
    } finally {
      setSendingBroadcast(false);
    }
  };

  const handleUpdateStatus = async () => {
    if (!statusTarget) return;
    if (statusReason.trim().length < 5) {
      Alert.alert("Reason required", "Enter an audit reason of at least five characters.");
      return;
    }
    const nextStatus = statusTarget.status === "suspended" ? "active" : "suspended";
    setSavingStatus(true);
    try {
      const result = await mobileApi.updateAdminUserStatus(
        accessToken,
        statusTarget.user_id,
        nextStatus,
        statusReason.trim(),
      );
      setStatusTarget(null);
      setStatusReason("");
      if (nextStatus === "suspended") {
        toast.success(
          `Account suspended. ${result.revoked_assignments} relationships and ${result.revoked_memberships} school memberships revoked.`,
        );
      } else {
        toast.success("Account reactivated. Previous relationships remain revoked.");
      }
      await loadSection("users", userSearch, userOffset);
    } catch (err) {
      Alert.alert("Account update failed", getFriendlyErrorMessage(err));
    } finally {
      setSavingStatus(false);
    }
  };

  return (
    <View style={styles.root}>
      <View style={styles.header}>
        <Text style={styles.headerTitle}>Admin Console</Text>
        <Pressable onPress={() => loadSection(section, userSearch)}>
          <Ionicons name="refresh" size={20} color={colors.primary} />
        </Pressable>
      </View>

      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        style={styles.tabBar}
        contentContainerStyle={styles.tabBarContent}
      >
        {(
          [
            ["overview", "Overview"],
            ["users", "Users"],
            ["teachers", "Teachers"],
            ["resources", "Resources"],
            ["escalations", "Escalations"],
            ["payments", "Payments"],
            ["comms", "Comms"],
            ["audit", "Audit"],
          ] as Array<[AdminSection, string]>
        ).map(([key, label]) => (
          <Pressable
            key={key}
            onPress={() => setSection(key)}
            style={[styles.tabPill, section === key && styles.tabPillActive]}
          >
            <Text style={[styles.tabText, section === key && styles.tabTextActive]}>{label}</Text>
          </Pressable>
        ))}
      </ScrollView>

      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl
            refreshing={loading}
            onRefresh={() => void loadSection(section, userSearch)}
          />
        }
      >
        {loading ? (
          <View style={{ gap: 10 }}>
            <SkeletonCard lines={2} />
            <SkeletonCard lines={3} />
          </View>
        ) : null}

        {section === "overview" && stats && (
          <View style={styles.grid}>
            {[
              ["Users", stats.total_users ?? "—"],
              ["Active", stats.active_users ?? "—"],
              ["Threads", stats.total_conversations ?? "—"],
              ["Messages", stats.total_messages ?? "—"],
              ["Pending Esc.", stats.pending_escalations ?? "—"],
              ["Revenue (KES)", stats.revenue_kes ?? "—"],
            ].map(([label, val]) => (
              <View key={String(label)} style={styles.statCard}>
                <Text style={styles.statVal}>{String(val)}</Text>
                <Text style={styles.statLabel}>{String(label)}</Text>
              </View>
            ))}
          </View>
        )}

        {section === "overview" && notificationHealth ? (
          <View style={styles.card}>
            <Text style={styles.cardTitle}>Notification delivery health</Text>
            <View style={styles.grid}>
              {[
                ["Pending", notificationHealth.pending_outbox_events],
                ["Due to retry", notificationHealth.due_outbox_events],
                ["Failed outbox", notificationHealth.failed_outbox_events],
                ["Failed email (24h)", notificationHealth.failed_email_deliveries_24h],
              ].map(([label, value]) => (
                <View key={String(label)} style={styles.statCard}>
                  <Text style={styles.statVal}>{String(value)}</Text>
                  <Text style={styles.statLabel}>{String(label)}</Text>
                </View>
              ))}
            </View>
            <Text style={styles.cardSub}>
              {notificationHealth.processed_outbox_events_24h} events processed in the last 24
              hours.
            </Text>
            {notificationHealth.oldest_pending_at ? (
              <Text style={styles.cardSub}>
                Oldest pending: {new Date(notificationHealth.oldest_pending_at).toLocaleString()}
              </Text>
            ) : null}
          </View>
        ) : null}

        {section === "overview" && activityReport ? (
          <View style={styles.card}>
            <Text style={styles.cardTitle}>Platform activity report · 30 days</Text>
            <View style={styles.grid}>
              {[
                ["New users", activityReport.totals.new_users],
                ["Conversations", activityReport.totals.conversations],
                ["Messages", activityReport.totals.messages],
                ["Quiz attempts", activityReport.totals.quiz_attempts],
                ["Study tasks", activityReport.totals.completed_study_items],
                ["Teacher applications", activityReport.pending_teacher_applications],
                ["School memberships", activityReport.pending_school_memberships],
              ].map(([label, value]) => (
                <View key={String(label)} style={styles.statCard}>
                  <Text style={styles.statVal}>{String(value)}</Text>
                  <Text style={styles.statLabel}>{String(label)}</Text>
                </View>
              ))}
            </View>
            <Text style={[styles.cardSub, { marginTop: 10 }]}>Daily activity · last 7 days</Text>
            {activityReport.daily
              .slice(-7)
              .reverse()
              .map((day: AdminDailyActivityItem) => (
                <View key={day.date} style={[styles.row, styles.reportRow]}>
                  <Text style={styles.reportDate}>{day.date}</Text>
                  <Text style={styles.reportMetric}>U {day.new_users}</Text>
                  <Text style={styles.reportMetric}>C {day.conversations}</Text>
                  <Text style={styles.reportMetric}>M {day.messages}</Text>
                  <Text style={styles.reportMetric}>Q {day.quiz_attempts}</Text>
                </View>
              ))}
          </View>
        ) : null}

        {section === "users" && (
          <>
            <View style={styles.searchRow}>
              <TextInput
                value={userSearch}
                onChangeText={setUserSearch}
                placeholder="Search users by email or name..."
                placeholderTextColor={colors.textMuted}
                autoCapitalize="none"
                style={[styles.input, { flex: 1 }]}
              />
              <Pressable
                onPress={() => loadSection("users", userSearch, 0)}
                style={styles.searchBtn}
              >
                <Ionicons name="search" size={18} color={colors.white} />
              </Pressable>
            </View>
            <View style={styles.card}>
              <Text style={styles.cardTitle}>Administrator action audit reason</Text>
              <Text style={styles.cardSub}>
                Required for role changes and manual deletion retries. The reason is saved in the
                administrator audit history.
              </Text>
              <TextInput
                value={roleChangeReason}
                onChangeText={setRoleChangeReason}
                placeholder="Explain why this administrator action is necessary"
                placeholderTextColor={colors.textMuted}
                multiline
                style={[styles.input, { minHeight: 76, textAlignVertical: "top" }]}
              />
            </View>
            <View style={styles.row}>
              <Pressable
                disabled={userOffset === 0 || loading}
                onPress={() => loadSection("users", userSearch, Math.max(0, userOffset - 50))}
                style={styles.chip}
              >
                <Text style={styles.chipText}>Previous</Text>
              </Pressable>
              <Text style={styles.cardSub}>
                {userTotal === 0 ? 0 : userOffset + 1}–
                {Math.min(userOffset + users.length, userTotal)} of {userTotal}
              </Text>
              <Pressable
                disabled={userOffset + users.length >= userTotal || loading}
                onPress={() => loadSection("users", userSearch, userOffset + 50)}
                style={styles.chip}
              >
                <Text style={styles.chipText}>Next</Text>
              </Pressable>
            </View>
            {users.map((u) => (
              <View key={u.user_id} style={styles.card}>
                <Text style={styles.cardTitle}>{u.display_name || u.email}</Text>
                <Text style={styles.cardSub}>
                  {u.email} · Role: {u.role} · Plan: {u.plan_key || "free"} · Status: {u.status}
                </Text>
                <View style={styles.row}>
                  {(["student", "teacher", "admin"] as const).map((role) => (
                    <Pressable
                      key={role}
                      onPress={() => {
                        if (u.role === role) return;
                        const reason = roleChangeReason.trim();
                        if (!reason) {
                          Alert.alert(
                            "Audit reason required",
                            "Enter a reason above before changing an account role.",
                          );
                          return;
                        }
                        Alert.alert(
                          "Confirm role change",
                          `Change ${u.email || u.user_id} from ${u.role} to ${role}?`,
                          [
                            { text: "Cancel", style: "cancel" },
                            {
                              text: "Confirm",
                              onPress: () => {
                                void (async () => {
                                  try {
                                    await mobileApi.updateAdminUserRole(
                                      accessToken,
                                      u.user_id,
                                      role,
                                      reason,
                                    );
                                    setRoleChangeReason("");
                                    toast.success(`Role updated to ${role}.`);
                                    void loadSection("users", userSearch, userOffset);
                                  } catch (err) {
                                    Alert.alert("Error", getFriendlyErrorMessage(err));
                                  }
                                })();
                              },
                            },
                          ],
                        );
                      }}
                      style={[styles.chip, u.role === role && styles.chipActive]}
                    >
                      <Text style={styles.chipText}>{role}</Text>
                    </Pressable>
                  ))}
                  {u.role !== "admin" ? (
                    <Pressable
                      style={styles.chip}
                      onPress={() => void inspectAccountDeletion(u.user_id, u.email)}
                    >
                      <Text style={styles.chipText}>Deletion Status</Text>
                    </Pressable>
                  ) : null}
                  <Pressable
                    style={styles.chip}
                    onPress={() => {
                      setStatusTarget(u);
                      setStatusReason("");
                    }}
                  >
                    <Text style={styles.chipText}>
                      {u.status === "suspended" ? "Reactivate" : "Suspend"}
                    </Text>
                  </Pressable>
                  {statusTarget?.user_id === u.user_id ? (
                    <View style={styles.statusForm}>
                      <Text style={styles.cardSub}>
                        {u.status === "suspended"
                          ? "Reactivation requires a reason. Previous relationships will not be restored."
                          : "Suspension immediately revokes sessions, active learning relationships, and school memberships."}
                      </Text>
                      <TextInput
                        value={statusReason}
                        onChangeText={setStatusReason}
                        placeholder="Required audit reason (minimum 5 characters)"
                        placeholderTextColor={colors.textMuted}
                        multiline
                        style={[styles.input, styles.statusReasonInput]}
                      />
                      <View style={styles.row}>
                        <Pressable
                          style={styles.chip}
                          onPress={() => {
                            setStatusTarget(null);
                            setStatusReason("");
                          }}
                        >
                          <Text style={styles.chipText}>Cancel</Text>
                        </Pressable>
                        <Pressable
                          disabled={savingStatus || statusReason.trim().length < 5}
                          style={[styles.chip, styles.chipActive]}
                          onPress={() => void handleUpdateStatus()}
                        >
                          <Text style={styles.chipText}>
                            {savingStatus
                              ? "Saving…"
                              : u.status === "suspended"
                                ? "Confirm reactivation"
                                : "Confirm suspension"}
                          </Text>
                        </Pressable>
                      </View>
                    </View>
                  ) : null}
                  <Pressable
                    style={styles.chip}
                    onPress={() =>
                      Alert.alert(
                        "Grant Pro for 30 days?",
                        `This updates the subscription plan for ${u.email || u.user_id}.`,
                        [
                          { text: "Cancel", style: "cancel" },
                          {
                            text: "Grant Pro",
                            onPress: () => {
                              void mobileApi
                                .updateAdminUserPlan(accessToken, u.user_id, "pro", 30)
                                .then(() => {
                                  toast.success("Pro plan assigned for 30 days.");
                                  void loadSection("users", userSearch, userOffset);
                                })
                                .catch((err) =>
                                  Alert.alert("Plan update failed", getFriendlyErrorMessage(err)),
                                );
                            },
                          },
                        ],
                      )
                    }
                  >
                    <Text style={styles.chipText}>Grant Pro 30d</Text>
                  </Pressable>
                  <Pressable
                    style={styles.chip}
                    onPress={() =>
                      Alert.alert(
                        "Set plan to Free?",
                        `This cancels the active Pro subscription for ${u.email || u.user_id}.`,
                        [
                          { text: "Cancel", style: "cancel" },
                          {
                            text: "Set Free",
                            style: "destructive",
                            onPress: () => {
                              void mobileApi
                                .updateAdminUserPlan(accessToken, u.user_id, "free")
                                .then(() => {
                                  toast.success("Plan changed to Free.");
                                  void loadSection("users", userSearch, userOffset);
                                })
                                .catch((err) =>
                                  Alert.alert("Plan update failed", getFriendlyErrorMessage(err)),
                                );
                            },
                          },
                        ],
                      )
                    }
                  >
                    <Text style={styles.chipText}>Set Free</Text>
                  </Pressable>
                  <Pressable
                    onPress={async () => {
                      try {
                        await mobileApi.resetAdminRateLimits(accessToken, u.user_id);
                        toast.success("Rate limits reset.");
                      } catch (err) {
                        Alert.alert("Error", getFriendlyErrorMessage(err));
                      }
                    }}
                    style={styles.chip}
                  >
                    <Text style={styles.chipText}>Reset Quota</Text>
                  </Pressable>
                  {u.role !== "admin" ? (
                    <Pressable
                      onPress={() => {
                        const reason = roleChangeReason.trim();
                        if (reason.length < 10) {
                          Alert.alert(
                            "Audit reason required",
                            "Enter at least 10 characters in the audit reason field above.",
                          );
                          return;
                        }
                        Alert.alert(
                          "Request account deletion",
                          `Send an OTP confirmation request to ${u.email || u.user_id}? No account data is deleted until the owner confirms the code.`,
                          [
                            { text: "Cancel", style: "cancel" },
                            {
                              text: "Send confirmation",
                              style: "destructive",
                              onPress: () => {
                                void mobileApi
                                  .requestAdminAccountDeletion(accessToken, u.user_id, reason)
                                  .then((result) => {
                                    toast.success(result.message);
                                    setRoleChangeReason("");
                                  })
                                  .catch((err) =>
                                    Alert.alert(
                                      "Deletion request failed",
                                      getFriendlyErrorMessage(err),
                                    ),
                                  );
                              },
                            },
                          ],
                        );
                      }}
                      style={styles.chip}
                    >
                      <Text style={styles.chipText}>Request Deletion</Text>
                    </Pressable>
                  ) : null}
                </View>
              </View>
            ))}
          </>
        )}

        {section === "audit" && (
          <>
            <Text style={styles.sectionHeading}>Recent audit events ({auditLogs.length})</Text>
            {auditLogs.length === 0 ? (
              <View style={styles.card}>
                <Text style={styles.cardTitle}>No audit events found</Text>
                <Text style={styles.cardSub}>Privileged operations will appear here.</Text>
              </View>
            ) : (
              auditLogs.map((item) => (
                <View key={item.id} style={styles.card}>
                  <Text style={styles.cardTitle}>{item.action}</Text>
                  <Text style={styles.cardSub}>{new Date(item.created_at).toLocaleString()}</Text>
                  <Text style={styles.cardSub}>Actor: {item.actor_id || "System"}</Text>
                  <Text style={styles.cardSub}>Subject: {item.subject_id || "—"}</Text>
                  {Object.keys(item.metadata).length > 0 ? (
                    <Text style={styles.cardSub}>
                      {Object.entries(item.metadata)
                        .map(([key, value]) => `${key.replaceAll("_", " ")}: ${String(value)}`)
                        .join(" · ")}
                    </Text>
                  ) : null}
                </View>
              ))
            )}
          </>
        )}
        {section === "teachers" && <AdminTeacherReviewSection accessToken={accessToken} />}

        {section === "resources" && (
          <>
            <View style={styles.card}>
              <Text style={styles.cardTitle}>Upload Curriculum Resource</Text>
              <Text style={styles.cardSub}>Supports PDF, DOCX, TXT, and Markdown (.md) files.</Text>
              <TextInput
                value={resTitle}
                onChangeText={setResTitle}
                placeholder="Resource title (e.g. KCSE Chemistry Paper 2 Notes)"
                placeholderTextColor={colors.textMuted}
                style={styles.input}
              />
              <TextInput
                value={resCurriculum}
                onChangeText={setResCurriculum}
                placeholder="Curriculum (e.g. KNEC KCSE, CBC, IGCSE)"
                placeholderTextColor={colors.textMuted}
                style={styles.input}
              />
              <TextInput
                value={resSubject}
                onChangeText={setResSubject}
                placeholder="Subject (e.g. Chemistry)"
                placeholderTextColor={colors.textMuted}
                style={styles.input}
              />
              <TextInput
                value={resLevel}
                onChangeText={setResLevel}
                placeholder="Level (e.g. Form 4, Grade 8)"
                placeholderTextColor={colors.textMuted}
                style={styles.input}
              />
              <Pressable
                onPress={handleUploadResource}
                disabled={uploadingResource}
                style={styles.primaryBtn}
              >
                <Text style={styles.primaryBtnText}>
                  {uploadingResource ? "Uploading…" : "Pick File & Upload Resource"}
                </Text>
              </Pressable>
            </View>

            <View style={styles.card}>
              <View style={styles.row}>
                <Text style={styles.cardTitle}>Resource Library ({resourceTotal})</Text>
                <Pressable onPress={() => void loadSection("resources", undefined, 0)}>
                  <Ionicons name="refresh" size={18} color={colors.primary} />
                </Pressable>
              </View>
              {resources.length === 0 ? (
                <Text style={styles.cardSub}>No uploaded resources found.</Text>
              ) : (
                resources.map((resource) => (
                  <View key={resource.id} style={styles.resourceRow}>
                    <Text style={styles.cardTitle}>{resource.title}</Text>
                    <Text style={styles.cardSub}>
                      {resource.curriculum}
                      {" · "}
                      {resource.subject}
                      {" · "}
                      {resource.level || "Unspecified level"}
                    </Text>
                    <Text style={styles.cardSub}>
                      {resource.publication_status} · indexing: {resource.ingestion_status}
                    </Text>
                    <View style={styles.row}>
                      {resource.ingestion_status === "failed" ? (
                        <Pressable
                          style={styles.chip}
                          onPress={async () => {
                            try {
                              await mobileApi.retryAdminResourceIngestion(accessToken, resource.id);
                              toast.success("Indexing retry queued.");
                              void loadSection("resources", undefined, resourceOffset);
                            } catch (err) {
                              Alert.alert("Retry failed", getFriendlyErrorMessage(err));
                            }
                          }}
                        >
                          <Text style={styles.chipText}>Retry indexing</Text>
                        </Pressable>
                      ) : null}
                      {resource.publication_status === "draft" &&
                      resource.ingestion_status === "ready" ? (
                        <Pressable
                          style={styles.chip}
                          onPress={() =>
                            Alert.alert(
                              "Publish resource?",
                              "The API will verify publication and redistribution requirements before publishing.",
                              [
                                { text: "Cancel", style: "cancel" },
                                {
                                  text: "Publish",
                                  onPress: () => {
                                    void mobileApi
                                      .updateAdminResource(accessToken, resource.id, {
                                        publication_status: "published",
                                      })
                                      .then(() => {
                                        toast.success("Resource published.");
                                        void loadSection("resources", undefined, resourceOffset);
                                      })
                                      .catch((err) =>
                                        Alert.alert("Publish failed", getFriendlyErrorMessage(err)),
                                      );
                                  },
                                },
                              ],
                            )
                          }
                        >
                          <Text style={styles.chipText}>Publish</Text>
                        </Pressable>
                      ) : null}
                      {resource.publication_status !== "archived" ? (
                        <Pressable
                          style={styles.chip}
                          onPress={() =>
                            Alert.alert(
                              "Archive resource?",
                              "Archived resources will no longer appear in the learner catalogue.",
                              [
                                { text: "Cancel", style: "cancel" },
                                {
                                  text: "Archive",
                                  style: "destructive",
                                  onPress: () => {
                                    void mobileApi
                                      .archiveAdminResource(accessToken, resource.id)
                                      .then(() => {
                                        toast.success("Resource archived.");
                                        void loadSection("resources", undefined, resourceOffset);
                                      })
                                      .catch((err) =>
                                        Alert.alert("Archive failed", getFriendlyErrorMessage(err)),
                                      );
                                  },
                                },
                              ],
                            )
                          }
                        >
                          <Text style={styles.chipText}>Archive</Text>
                        </Pressable>
                      ) : null}
                    </View>
                  </View>
                ))
              )}
              {resourceOffset + resources.length < resourceTotal ? (
                <Pressable
                  style={styles.chip}
                  disabled={loading}
                  onPress={() => void loadSection("resources", undefined, resourceOffset + 50)}
                >
                  <Text style={styles.chipText}>Load more resources</Text>
                </Pressable>
              ) : null}
            </View>
          </>
        )}

        {section === "escalations" &&
          (escalations.length === 0 ? (
            <Text style={styles.cardSub}>There are no platform escalations to review.</Text>
          ) : (
            escalations.map((esc) => (
              <View key={esc.id} style={styles.card}>
                <Text style={styles.cardTitle}>
                  {esc.student_display_name || esc.user_display_name || "Student"} · {esc.status}
                </Text>
                {esc.reason ? <Text style={styles.cardSub}>{esc.reason}</Text> : null}
                {esc.status === "open" || esc.status === "pending" ? (
                  <Pressable
                    style={styles.primaryBtn}
                    disabled={loading}
                    onPress={() => void updateEscalation(esc.id, "in_review")}
                  >
                    <Text style={styles.primaryBtnText}>Start Review</Text>
                  </Pressable>
                ) : esc.status === "in_review" ? (
                  <View style={{ gap: 10 }}>
                    <TextInput
                      value={escalationNotes[esc.id] ?? ""}
                      onChangeText={(value) =>
                        setEscalationNotes((current) => ({ ...current, [esc.id]: value }))
                      }
                      placeholder="Add the resolution guidance for the student"
                      placeholderTextColor={colors.textMuted}
                      multiline
                      style={[styles.input, { minHeight: 76, textAlignVertical: "top" }]}
                    />
                    <View style={styles.row}>
                      <Pressable
                        style={styles.chip}
                        disabled={loading}
                        onPress={() => void updateEscalation(esc.id, "closed")}
                      >
                        <Text style={styles.chipText}>Close</Text>
                      </Pressable>
                      <Pressable
                        style={styles.primaryBtn}
                        disabled={loading || !(escalationNotes[esc.id] ?? "").trim()}
                        onPress={() => void updateEscalation(esc.id, "resolved")}
                      >
                        <Text style={styles.primaryBtnText}>Resolve</Text>
                      </Pressable>
                    </View>
                  </View>
                ) : null}
              </View>
            ))
          ))}

        {section === "payments" && (
          <>
            <Pressable
              onPress={async () => {
                try {
                  await mobileApi.checkAdminStuckPayments(accessToken);
                  toast.success("Stuck payment reconciliation completed.");
                  void loadSection("payments");
                } catch (err) {
                  Alert.alert("Error", getFriendlyErrorMessage(err));
                }
              }}
              style={styles.primaryBtn}
            >
              <Text style={styles.primaryBtnText}>Run Stuck Payment Check</Text>
            </Pressable>
            {payments.map((p) => (
              <View key={p.id} style={styles.card}>
                <Text style={styles.cardTitle}>
                  KES {p.amount_kes} · {p.status}
                </Text>
                <Text style={styles.cardSub}>
                  {p.user_email || p.user_id} · {p.plan_key || "topup"}
                  {p.provider_receipt ? ` · ${p.provider_receipt}` : ""}
                </Text>
              </View>
            ))}
          </>
        )}

        {section === "comms" && (
          <>
            <View style={styles.card}>
              <Text style={styles.cardTitle}>Broadcast Notification</Text>
              <Text style={styles.cardSub}>Newsletter subscribers: {subscribersCount}</Text>
              <TextInput
                value={broadcastTitle}
                onChangeText={setBroadcastTitle}
                placeholder="Announcement title"
                placeholderTextColor={colors.textMuted}
                style={styles.input}
              />
              <TextInput
                value={broadcastBody}
                onChangeText={setBroadcastBody}
                placeholder="Message to all learners and teachers..."
                placeholderTextColor={colors.textMuted}
                multiline
                style={[styles.input, { minHeight: 72 }]}
              />
              <Pressable
                onPress={handleBroadcast}
                disabled={sendingBroadcast}
                style={styles.primaryBtn}
              >
                <Text style={styles.primaryBtnText}>
                  {sendingBroadcast ? "Sending…" : "Send Broadcast"}
                </Text>
              </Pressable>
            </View>

            <Text style={styles.sectionHeading}>Contact Messages ({contacts.length})</Text>
            {contacts.slice(0, 15).map((c) => (
              <View key={c.id} style={styles.card}>
                <Text style={styles.cardTitle}>{c.subject}</Text>
                <Text style={styles.cardSub}>
                  {c.name} ({c.email})
                </Text>
                <Text style={styles.cardSub}>{c.message}</Text>
              </View>
            ))}

            <Text style={styles.sectionHeading}>Recent Feedback ({feedbackItems.length})</Text>
            {feedbackItems.slice(0, 15).map((f) => (
              <View key={f.id} style={styles.card}>
                <Text style={styles.cardTitle}>Rating: {f.rating}/5</Text>
                {f.comment ? <Text style={styles.cardSub}>{f.comment}</Text> : null}
              </View>
            ))}
          </>
        )}
      </ScrollView>
    </View>
  );
}

const createStyles = (
  colors: ThemeColors,
  gridColumns: 2 | 3 | 4,
  isTablet: boolean,
  maxContentWidth: number,
) =>
  StyleSheet.create({
    root: { flex: 1, backgroundColor: colors.bg },
    header: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "space-between",
      paddingHorizontal: 16,
      paddingVertical: 12,
      backgroundColor: colors.surface,
      borderBottomWidth: 1,
      borderBottomColor: colors.border,
    },
    headerTitle: { fontSize: 18, fontWeight: "800", color: colors.text },
    tabBar: {
      maxHeight: 50,
      backgroundColor: colors.surface,
      borderBottomWidth: 1,
      borderBottomColor: colors.border,
    },
    tabBarContent: {
      paddingHorizontal: 12,
      paddingVertical: 8,
      gap: 8,
      alignItems: "center",
    },
    tabPill: {
      paddingHorizontal: 14,
      paddingVertical: 6,
      borderRadius: 999,
      backgroundColor: colors.surfaceMuted,
    },
    tabPillActive: { backgroundColor: colors.primary },
    tabText: { fontSize: 13, fontWeight: "600", color: colors.textSecondary },
    tabTextActive: { color: colors.white },
    content: {
      padding: isTablet ? 20 : 14,
      gap: 12,
      paddingBottom: 32,
      width: "100%",
      maxWidth: maxContentWidth,
      alignSelf: "center",
    },
    grid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
    statCard: {
      width: gridColumns === 4 ? "23.5%" : gridColumns === 3 ? "31.8%" : "47%",
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 14,
      padding: 14,
      gap: 4,
    },
    statVal: { fontSize: 22, fontWeight: "800", color: colors.primary },
    statLabel: { fontSize: 12, color: colors.textMuted, fontWeight: "600" },
    searchRow: { flexDirection: "row", gap: 8, alignItems: "center" },
    searchBtn: {
      backgroundColor: colors.primary,
      borderRadius: 12,
      padding: 12,
      justifyContent: "center",
      alignItems: "center",
    },
    card: {
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 14,
      padding: 14,
      gap: 8,
    },
    cardTitle: { fontSize: 15, fontWeight: "700", color: colors.text },
    reportRow: {
      justifyContent: "space-between",
      paddingVertical: 6,
      borderBottomWidth: StyleSheet.hairlineWidth,
      borderBottomColor: colors.border,
    },
    reportDate: { flex: 1.3, fontSize: 10, color: colors.text },
    reportMetric: { flex: 0.7, fontSize: 10, color: colors.textMuted, textAlign: "right" },
    cardSub: { fontSize: 13, color: colors.textSecondary, lineHeight: 19 },
    resourceRow: {
      borderTopWidth: 1,
      borderTopColor: colors.border,
      paddingTop: 12,
      gap: 8,
    },
    sectionHeading: { fontSize: 14, fontWeight: "800", color: colors.text, marginTop: 4 },
    row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
    chip: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      borderRadius: 999,
      paddingHorizontal: 10,
      paddingVertical: 6,
      backgroundColor: colors.surfaceMuted,
    },
    chipActive: {
      borderColor: colors.primary,
      backgroundColor: colors.primarySoft,
    },
    chipText: { fontSize: 12, fontWeight: "600", color: colors.text },
    statusForm: {
      width: "100%",
      gap: 8,
      padding: 10,
      borderRadius: 12,
      backgroundColor: colors.surfaceMuted,
    },
    statusReasonInput: { minHeight: 64, textAlignVertical: "top" },
    input: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      borderRadius: 12,
      paddingHorizontal: 12,
      paddingVertical: 10,
      fontSize: 14,
      color: colors.text,
      backgroundColor: colors.bg,
    },
    primaryBtn: {
      backgroundColor: colors.primary,
      borderRadius: 12,
      paddingVertical: 12,
      alignItems: "center",
    },
    primaryBtnText: { color: colors.white, fontSize: 14, fontWeight: "700" },
  });
