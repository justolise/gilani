import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import {
  MeProfile,
  mobileApi,
  QuizProgressResponse,
  RateLimitStatusResponse,
  ThreadSummary,
  StudyPlanResponse,
  RevisionScheduleItem,
  WalletBalanceResponse,
} from "../api/client";
import { useResponsiveLayout } from "../lib/responsive";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

interface DashboardScreenProps {
  accessToken: string;
  profile: MeProfile | null;
  onOpenTutor: (threadId?: string) => void;
  onOpenStudyTab: (subTab: "notes" | "quizzes" | "planner" | "library") => void;
  onOpenMoreTab: (subPage: "billing" | "notifications") => void;
  unreadCount: number;
}

export function DashboardScreen({
  accessToken,
  profile,
  onOpenTutor,
  onOpenStudyTab,
  onOpenMoreTab,
  unreadCount,
}: DashboardScreenProps) {
  const { colors } = useTheme();
  const { isTablet, gridColumns, maxContentWidth } = useResponsiveLayout();
  const styles = useMemo(
    () => createStyles(colors, gridColumns, isTablet, maxContentWidth),
    [colors, gridColumns, isTablet, maxContentWidth],
  );

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [wallet, setWallet] = useState<WalletBalanceResponse | null>(null);
  const [rateLimits, setRateLimits] = useState<RateLimitStatusResponse | null>(null);
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [dueCount, setDueCount] = useState<number | null>(null);
  const [revisionItems, setRevisionItems] = useState<RevisionScheduleItem[]>([]);
  const [activePlan, setActivePlan] = useState<StudyPlanResponse | null>(null);
  const [quizProgress, setQuizProgress] = useState<QuizProgressResponse | null>(null);
  const [notesCount, setNotesCount] = useState<number | null>(null);
  const [failedWidgets, setFailedWidgets] = useState<string[]>([]);

  const loadDashboard = useCallback(async () => {
    try {
      const [w, rl, t, rev, qp, n, plans] = await Promise.allSettled([
        mobileApi.getWallet(accessToken),
        mobileApi.getRateLimits(accessToken),
        mobileApi.listThreads(accessToken, 5, 0),
        mobileApi.getRevisionSchedule(accessToken),
        mobileApi.getQuizProgress(accessToken),
        mobileApi.listNotes(accessToken),
        mobileApi.listStudyPlans(accessToken, 1, 0),
      ]);
      if (w.status === "fulfilled") setWallet(w.value);
      if (rl.status === "fulfilled") setRateLimits(rl.value);
      if (t.status === "fulfilled") setThreads(t.value.threads || []);
      if (rev.status === "fulfilled") {
        setDueCount(rev.value.due_count || 0);
        setRevisionItems(rev.value.items || []);
      }
      if (qp.status === "fulfilled") setQuizProgress(qp.value);
      if (plans.status === "fulfilled") setActivePlan(plans.value.plans?.[0] ?? null);
      if (n.status === "fulfilled") {
        setNotesCount(n.value.total ?? (n.value.items || []).length);
      }

      const failures: string[] = [];
      if (w.status === "rejected") failures.push("plan details");
      if (rl.status === "rejected") failures.push("daily usage");
      if (t.status === "rejected") failures.push("recent conversations");
      if (rev.status === "rejected") failures.push("revision schedule");
      if (qp.status === "rejected") failures.push("quiz progress");
      if (n.status === "rejected") failures.push("study notes");
      if (plans.status === "rejected") failures.push("study plans");
      setFailedWidgets(failures);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [accessToken]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  if (loading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color={colors.primary} />
      </View>
    );
  }

  const name = profile?.display_name || profile?.email?.split("@")[0] || "Student";

  const now = new Date();
  const todayKey = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  const todayTasks = activePlan?.items.filter((item) => item.scheduled_date === todayKey) ?? [];

  const quotaBuckets = [
    { label: "Tutor Messages", bucket: rateLimits?.messages },
    { label: "Quizzes", bucket: rateLimits?.quizzes },
    { label: "Notes Uploads", bucket: rateLimits?.notes },
    { label: "Study Plans", bucket: rateLimits?.planners },
  ].filter((q) => q.bucket && q.bucket.limit > 0);

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.content}
      refreshControl={
        <RefreshControl
          refreshing={refreshing}
          onRefresh={() => {
            setRefreshing(true);
            loadDashboard();
          }}
        />
      }
    >
      <View style={styles.headerRow}>
        <View style={styles.headerText}>
          <Text style={styles.greeting}>Welcome back, {name}</Text>
          <Text style={styles.meta}>
            {profile?.curriculum || "General"}
            {profile?.grade_level ? ` · ${profile.grade_level}` : ""}
          </Text>
        </View>
        <View style={styles.headerRight}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={
              unreadCount > 0 ? `Notifications, ${unreadCount} unread` : "Notifications"
            }
            onPress={() => onOpenMoreTab("notifications")}
            style={styles.notificationBtn}
            hitSlop={8}
          >
            <Ionicons name="notifications-outline" size={20} color={colors.text} />
            {unreadCount > 0 ? (
              <View style={styles.notificationBadge}>
                <Text style={styles.notificationBadgeText}>
                  {unreadCount > 99 ? "99+" : unreadCount}
                </Text>
              </View>
            ) : null}
          </Pressable>
          <Pressable
            accessibilityRole="button"
            onPress={() => onOpenMoreTab("billing")}
            style={styles.planBadge}
          >
            <Text style={styles.planBadgeText}>
              {wallet ? (wallet.active_plan || "free").toUpperCase() : "PLAN —"}
            </Text>
          </Pressable>
        </View>
      </View>

      {failedWidgets.length > 0 && (
        <View style={styles.errorCard}>
          <Text style={styles.errorText}>
            Some dashboard data could not be loaded ({failedWidgets.join(", ")}). Figures shown
            below may be incomplete.
          </Text>
          <Pressable
            onPress={() => {
              setRefreshing(true);
              void loadDashboard();
            }}
            disabled={refreshing}
          >
            <Text style={styles.errorRetry}>{refreshing ? "Retrying…" : "Retry failed data"}</Text>
          </Pressable>
        </View>
      )}

      <View style={styles.statsGrid}>
        <View style={styles.statCard}>
          <Text style={styles.statValue}>{dueCount ?? "—"}</Text>
          <Text style={styles.statLabel}>Topics Due</Text>
        </View>
        <View style={styles.statCard}>
          <Text style={styles.statValue}>
            {quizProgress?.average_score != null
              ? `${Math.round(quizProgress.average_score)}%`
              : "—"}
          </Text>
          <Text style={styles.statLabel}>Avg Quiz</Text>
        </View>
        <View style={styles.statCard}>
          <Text style={styles.statValue}>{notesCount ?? "—"}</Text>
          <Text style={styles.statLabel}>Study Notes</Text>
        </View>
      </View>

      <View style={styles.card}>
        <View style={styles.sectionHeader}>
          <Text style={styles.sectionTitle}>Today's Study</Text>
          <Pressable onPress={() => onOpenStudyTab("planner")}>
            <Text style={styles.linkText}>Open planner</Text>
          </Pressable>
        </View>
        {todayTasks.length ? (
          todayTasks.map((item) => (
            <View key={item.id} style={styles.topicRow}>
              <Ionicons
                name={item.completed ? "checkmark-circle" : "ellipse-outline"}
                size={17}
                color={item.completed ? colors.success : colors.primary}
              />
              <View style={{ flex: 1 }}>
                <Text style={styles.topicName}>
                  {item.subject}: {item.topic}
                </Text>
                <Text style={styles.threadSub}>{item.duration_minutes} minutes</Text>
              </View>
              <Text style={styles.threadSub}>{item.completed ? "Done" : "To do"}</Text>
            </View>
          ))
        ) : (
          <Text style={styles.threadSub}>
            No sessions scheduled for today in your current plan.
          </Text>
        )}
      </View>

      <Text style={styles.sectionTitle}>Quick Actions</Text>
      <View style={styles.actionsGrid}>
        <Pressable onPress={() => onOpenTutor()} style={[styles.actionCard, styles.actionPrimary]}>
          <Ionicons name="sparkles" size={20} color={colors.white} />
          <Text style={styles.actionPrimaryTitle}>Ask AI Tutor</Text>
          <Text style={styles.actionPrimarySub}>Step-by-step help</Text>
        </Pressable>

        <Pressable onPress={() => onOpenStudyTab("quizzes")} style={styles.actionCard}>
          <Ionicons name="help-buoy" size={20} color={colors.primary} />
          <Text style={styles.actionTitle}>Practice Quiz</Text>
          <Text style={styles.actionSub}>Test mastery</Text>
        </Pressable>

        <Pressable onPress={() => onOpenStudyTab("notes")} style={styles.actionCard}>
          <Ionicons name="document-text" size={20} color={colors.success} />
          <Text style={styles.actionTitle}>Study Notes</Text>
          <Text style={styles.actionSub}>Upload PDF / photo</Text>
        </Pressable>

        <Pressable onPress={() => onOpenStudyTab("planner")} style={styles.actionCard}>
          <Ionicons name="calendar" size={20} color={colors.warning} />
          <Text style={styles.actionTitle}>Study Planner</Text>
          <Text style={styles.actionSub}>Daily revision</Text>
        </Pressable>
      </View>

      {activePlan ? (
        <View style={styles.card}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Current Study Plan</Text>
            <Pressable onPress={() => onOpenStudyTab("planner")}>
              <Text style={styles.linkText}>View planner</Text>
            </Pressable>
          </View>
          <Text style={styles.threadTitle}>{activePlan.goal}</Text>
          <Text style={styles.threadSub}>
            {activePlan.items.filter((item) => item.completed).length}/{activePlan.items.length}{" "}
            tasks complete
            {activePlan.exam_date ? ` · Exam: ${activePlan.exam_date}` : ""}
          </Text>
          <View style={styles.progressTrack}>
            <View
              style={[
                styles.progressFill,
                {
                  width: `${
                    activePlan.items.length
                      ? Math.round(
                          (activePlan.items.filter((item) => item.completed).length /
                            activePlan.items.length) *
                            100,
                        )
                      : 0
                  }%`,
                  backgroundColor: colors.success,
                },
              ]}
            />
          </View>
          {activePlan.items.slice(0, 3).map((item) => (
            <View key={item.id} style={styles.topicRow}>
              <Ionicons
                name={item.completed ? "checkbox" : "square-outline"}
                size={16}
                color={item.completed ? colors.success : colors.textMuted}
              />
              <Text style={styles.threadSub} numberOfLines={1}>
                {item.subject}: {item.topic}
              </Text>
            </View>
          ))}
        </View>
      ) : null}

      <View style={styles.card}>
        <View style={styles.sectionHeader}>
          <Text style={styles.sectionTitle}>Due for Spaced Repetition</Text>
          <Pressable onPress={() => onOpenStudyTab("planner")}>
            <Text style={styles.linkText}>Open planner</Text>
          </Pressable>
        </View>
        {failedWidgets.includes("revision schedule") ? (
          <Text style={styles.threadSub}>Your revision schedule is temporarily unavailable.</Text>
        ) : revisionItems.filter((item) => item.is_due).length > 0 ? (
          revisionItems
            .filter((item) => item.is_due)
            .slice(0, 5)
            .map((item) => (
              <Pressable
                key={item.id}
                onPress={() => onOpenStudyTab("planner")}
                style={styles.topicRow}
              >
                <View style={{ flex: 1 }}>
                  <Text style={styles.topicName}>{item.topic}</Text>
                  <Text style={styles.threadSub}>
                    {item.last_accuracy}% last accuracy · {item.interval_days}-day interval
                  </Text>
                </View>
                <Text style={styles.reviewPill}>Due now</Text>
              </Pressable>
            ))
        ) : revisionItems.length > 0 ? (
          <Text style={styles.threadSub}>
            You are up to date. Your next revision is scheduled for{" "}
            {new Date(revisionItems[0].next_review_at).toLocaleDateString()}.
          </Text>
        ) : (
          <Text style={styles.threadSub}>
            Complete a practice quiz to build your spaced-revision schedule.
          </Text>
        )}
      </View>

      {quizProgress && quizProgress.topic_performance.length > 0 && (
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Topic Mastery Analytics</Text>
          {quizProgress.topic_performance.slice(0, 5).map((tp) => {
            const pct = Math.max(0, Math.min(100, Math.round(tp.accuracy)));
            return (
              <View key={tp.topic} style={styles.topicRow}>
                <View style={styles.topicHeader}>
                  <Text style={styles.topicName} numberOfLines={1}>
                    {tp.topic}
                  </Text>
                  <View style={styles.topicMeta}>
                    {tp.needs_review && <Text style={styles.reviewPill}>Needs Review</Text>}
                    <Text style={styles.topicPct}>{pct}%</Text>
                  </View>
                </View>
                <View style={styles.progressTrack}>
                  <View
                    style={[
                      styles.progressFill,
                      {
                        width: `${pct}%`,
                        backgroundColor: tp.needs_review ? colors.warning : colors.success,
                      },
                    ]}
                  />
                </View>
              </View>
            );
          })}
        </View>
      )}

      {quotaBuckets.length > 0 && (
        <View style={styles.card}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Daily Usage</Text>
            <Pressable onPress={() => onOpenMoreTab("billing")}>
              <Text style={styles.linkText}>Upgrade</Text>
            </Pressable>
          </View>
          {quotaBuckets.map(({ label, bucket }) => {
            if (!bucket) return null;
            const pct = Math.min(100, Math.round((bucket.used / bucket.limit) * 100));
            return (
              <View key={label} style={styles.topicRow}>
                <View style={styles.topicHeader}>
                  <Text style={styles.quotaLabel}>{label}</Text>
                  <Text style={styles.quotaValue}>
                    {bucket.used}/{bucket.limit}
                  </Text>
                </View>
                <View style={styles.progressTrack}>
                  <View
                    style={[
                      styles.progressFill,
                      {
                        width: `${pct}%`,
                        backgroundColor: pct >= 90 ? colors.danger : colors.primary,
                      },
                    ]}
                  />
                </View>
              </View>
            );
          })}
        </View>
      )}

      <View style={styles.sectionHeader}>
        <Text style={styles.sectionTitle}>Recent Sessions</Text>
        <Pressable onPress={() => onOpenTutor()}>
          <Text style={styles.linkText}>Open Tutor</Text>
        </Pressable>
      </View>

      {failedWidgets.includes("recent conversations") ? (
        <View style={styles.emptyCard}>
          <Text style={styles.emptyText}>Recent conversations are temporarily unavailable.</Text>
        </View>
      ) : threads.length === 0 ? (
        <View style={styles.emptyCard}>
          <Text style={styles.emptyText}>
            No study conversations yet. Tap Ask AI Tutor to begin.
          </Text>
        </View>
      ) : (
        <View style={styles.list}>
          {threads.map((t) => (
            <Pressable key={t.id} onPress={() => onOpenTutor(t.id)} style={styles.threadCard}>
              <Ionicons name="chatbubble-ellipses-outline" size={18} color={colors.primary} />
              <View style={styles.threadInfo}>
                <Text style={styles.threadTitle} numberOfLines={1}>
                  {t.title || "New Study Session"}
                </Text>
                {t.subject ? <Text style={styles.threadSub}>{t.subject}</Text> : null}
              </View>
              <Ionicons name="chevron-forward" size={16} color={colors.textMuted} />
            </Pressable>
          ))}
        </View>
      )}
    </ScrollView>
  );
}

const createStyles = (
  colors: ThemeColors,
  gridColumns: 2 | 3 | 4,
  isTablet: boolean,
  maxContentWidth: number,
) =>
  StyleSheet.create({
    container: { flex: 1, backgroundColor: colors.bg },
    content: {
      padding: isTablet ? 24 : 16,
      paddingBottom: 32,
      gap: 16,
      width: "100%",
      maxWidth: maxContentWidth,
      alignSelf: "center",
    },
    center: { flex: 1, justifyContent: "center", alignItems: "center" },
    errorCard: {
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.warning,
      borderRadius: 12,
      padding: 12,
      gap: 8,
    },
    errorText: { color: colors.text, fontSize: 12, lineHeight: 18 },
    errorRetry: { color: colors.primary, fontWeight: "700", fontSize: 12 },
    headerRow: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "flex-start",
    },
    headerText: { flex: 1, marginRight: 12 },
    headerRight: { flexDirection: "row", alignItems: "center", gap: 8 },
    notificationBtn: {
      width: 44,
      height: 44,
      alignItems: "center",
      justifyContent: "center",
      borderRadius: 999,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      position: "relative",
    },
    notificationBadge: {
      position: "absolute",
      top: -3,
      right: -4,
      minWidth: 17,
      height: 17,
      paddingHorizontal: 4,
      borderRadius: 9,
      alignItems: "center",
      justifyContent: "center",
      backgroundColor: colors.danger,
      borderWidth: 1,
      borderColor: colors.bg,
    },
    notificationBadgeText: {
      color: colors.white,
      fontSize: 9,
      fontWeight: "800",
      lineHeight: 12,
    },
    greeting: {
      fontSize: 24,
      lineHeight: 30,
      fontWeight: "800",
      letterSpacing: -0.5,
      color: colors.text,
    },
    meta: { fontSize: 12, color: colors.textMuted, marginTop: 2 },
    planBadge: {
      backgroundColor: colors.primarySoft,
      paddingHorizontal: 12,
      paddingVertical: 6,
      borderRadius: 999,
    },
    planBadgeText: { fontSize: 11, fontWeight: "800", color: colors.primary },
    statsGrid: { flexDirection: "row", gap: 10 },
    statCard: {
      flex: 1,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 16,
      padding: 14,
      alignItems: "center",
      elevation: 1,
    },
    statValue: { fontSize: 22, fontWeight: "800", color: colors.text },
    statLabel: { fontSize: 11, color: colors.textMuted, marginTop: 2 },
    sectionHeader: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
      marginTop: 4,
    },
    sectionTitle: { fontSize: 16, fontWeight: "700", color: colors.text },
    linkText: { fontSize: 12, fontWeight: "600", color: colors.primary },
    actionsGrid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
    actionCard: {
      width: gridColumns === 4 ? "23.5%" : gridColumns === 3 ? "31.8%" : "48.5%",
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 18,
      padding: 16,
      minHeight: 112,
      gap: 5,
    },
    actionPrimary: {
      backgroundColor: colors.primary,
      borderColor: colors.primary,
    },
    actionPrimaryTitle: {
      fontSize: 14,
      fontWeight: "700",
      color: colors.white,
      marginTop: 4,
    },
    actionPrimarySub: { fontSize: 11, color: colors.primaryMutedText },
    actionTitle: {
      fontSize: 14,
      fontWeight: "700",
      color: colors.text,
      marginTop: 4,
    },
    actionSub: { fontSize: 11, color: colors.textMuted },
    card: {
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 18,
      padding: 16,
      gap: 12,
      elevation: 1,
    },
    topicRow: { gap: 4 },
    topicHeader: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
      gap: 8,
    },
    topicName: { flex: 1, fontSize: 13, fontWeight: "600", color: colors.text },
    topicMeta: { flexDirection: "row", alignItems: "center", gap: 6 },
    reviewPill: {
      fontSize: 10,
      fontWeight: "700",
      color: colors.warning,
      backgroundColor: colors.warningSoft,
      paddingHorizontal: 6,
      paddingVertical: 2,
      borderRadius: 999,
    },
    topicPct: { fontSize: 12, fontWeight: "700", color: colors.textSecondary },
    quotaLabel: { fontSize: 12, color: colors.textSecondary },
    quotaValue: { fontSize: 12, fontWeight: "700", color: colors.text },
    progressTrack: {
      height: 6,
      backgroundColor: colors.surfaceMuted,
      borderRadius: 999,
      overflow: "hidden",
    },
    progressFill: { height: 6, borderRadius: 999 },
    emptyCard: {
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 14,
      padding: 16,
    },
    emptyText: { fontSize: 13, color: colors.textMuted, textAlign: "center" },
    list: { gap: 8 },
    threadCard: {
      flexDirection: "row",
      alignItems: "center",
      gap: 10,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 16,
      padding: 14,
      minHeight: 60,
      elevation: 1,
    },
    threadInfo: { flex: 1 },
    threadTitle: { fontSize: 14, fontWeight: "600", color: colors.text },
    threadSub: { fontSize: 12, color: colors.textMuted, marginTop: 2 },
  });
