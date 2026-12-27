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
  RevisionScheduleItem,
  StudyPlanResponse,
  ThreadSummary,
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
  const { isTablet, maxContentWidth } = useResponsiveLayout();
  const styles = useMemo(
    () => createStyles(colors, isTablet, maxContentWidth),
    [colors, isTablet, maxContentWidth],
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
        mobileApi.listThreads(accessToken, 4, 0),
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
  const planCompletedCount = activePlan?.items.filter((item) => item.completed).length ?? 0;
  const planTotalCount = activePlan?.items.length ?? 0;
  const planPct = planTotalCount ? Math.round((planCompletedCount / planTotalCount) * 100) : 0;

  const dueRevisionItems = revisionItems.filter((item) => item.is_due);
  const weakTopics = (quizProgress?.topic_performance ?? []).slice(0, 4);

  const quotaBuckets = [
    { label: "Messages", bucket: rateLimits?.messages },
    { label: "Quizzes", bucket: rateLimits?.quizzes },
    { label: "Notes", bucket: rateLimits?.notes },
    { label: "Plans", bucket: rateLimits?.planners },
  ].filter((q) => q.bucket && q.bucket.limit > 0);

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.content}
      showsVerticalScrollIndicator={false}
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
      {/* Top Header */}
      <View style={styles.headerRow}>
        <View style={styles.headerText}>
          <Text style={styles.eyebrow}>YOUR LEARNING SPACE</Text>
          <Text style={styles.greeting} numberOfLines={1}>
            Hi, {name}
          </Text>
          <Text style={styles.meta} numberOfLines={1}>
            {profile?.curriculum || "General"}
            {profile?.grade_level ? ` · ${profile.grade_level}` : ""}
          </Text>
        </View>
        <View style={styles.headerRight}>
          <Pressable
            accessibilityRole="button"
            onPress={() => onOpenMoreTab("billing")}
            style={styles.planBadge}
          >
            <Text style={styles.planBadgeText}>
              {wallet ? (wallet.active_plan || "free").toUpperCase() : "FREE"}
            </Text>
          </Pressable>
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
        </View>
      </View>

      {failedWidgets.length > 0 && (
        <View style={styles.errorCard}>
          <Text style={styles.errorText}>
            Some data could not refresh ({failedWidgets.join(", ")}).
          </Text>
          <Pressable
            onPress={() => {
              setRefreshing(true);
              void loadDashboard();
            }}
            disabled={refreshing}
          >
            <Text style={styles.errorRetry}>{refreshing ? "Retrying…" : "Retry"}</Text>
          </Pressable>
        </View>
      )}

      {/* Primary AI Tutor Hero */}
      <Pressable onPress={() => onOpenTutor()} style={styles.heroCard}>
        <View style={styles.heroBadge}>
          <Ionicons name="sparkles" size={13} color={colors.white} />
          <Text style={styles.heroBadgeText}>AI Curriculum Tutor</Text>
        </View>
        <Text style={styles.heroTitle}>What are we studying today?</Text>
        <Text style={styles.heroSub}>
          Ask questions, attach photos or notes, and get step-by-step guidance.
        </Text>
        <View style={styles.heroCta}>
          <Text style={styles.heroCtaText}>Start a session</Text>
          <Ionicons name="arrow-forward" size={16} color={colors.primary} />
        </View>
      </Pressable>

      {/* Compact 3-Metric Strip */}
      <View style={styles.statsGrid}>
        <Pressable onPress={() => onOpenStudyTab("planner")} style={styles.statCard}>
          <Text style={styles.statValue}>{dueCount ?? "—"}</Text>
          <Text style={styles.statLabel}>Due Topics</Text>
        </Pressable>
        <Pressable onPress={() => onOpenStudyTab("quizzes")} style={styles.statCard}>
          <Text style={styles.statValue}>
            {quizProgress?.average_score != null
              ? `${Math.round(quizProgress.average_score)}%`
              : "—"}
          </Text>
          <Text style={styles.statLabel}>Quiz Avg</Text>
        </Pressable>
        <Pressable onPress={() => onOpenStudyTab("notes")} style={styles.statCard}>
          <Text style={styles.statValue}>{notesCount ?? "—"}</Text>
          <Text style={styles.statLabel}>Notes</Text>
        </Pressable>
      </View>

      {/* Study Tools Row */}
      <View style={styles.toolsSection}>
        <Text style={styles.sectionTitle}>Study Tools</Text>
        <View style={styles.toolsGrid}>
          <Pressable onPress={() => onOpenStudyTab("quizzes")} style={styles.toolTile}>
            <View style={[styles.toolIconWrap, { backgroundColor: colors.primarySoft }]}>
              <Ionicons name="help-buoy-outline" size={20} color={colors.primary} />
            </View>
            <Text style={styles.toolTitle} numberOfLines={1}>
              Quizzes
            </Text>
            <Text style={styles.toolSub} numberOfLines={1}>
              Test mastery
            </Text>
          </Pressable>

          <Pressable onPress={() => onOpenStudyTab("notes")} style={styles.toolTile}>
            <View style={[styles.toolIconWrap, { backgroundColor: colors.successSoft }]}>
              <Ionicons name="document-text-outline" size={20} color={colors.success} />
            </View>
            <Text style={styles.toolTitle} numberOfLines={1}>
              Notes
            </Text>
            <Text style={styles.toolSub} numberOfLines={1}>
              Upload files
            </Text>
          </Pressable>

          <Pressable onPress={() => onOpenStudyTab("planner")} style={styles.toolTile}>
            <View style={[styles.toolIconWrap, { backgroundColor: colors.warningSoft }]}>
              <Ionicons name="calendar-outline" size={20} color={colors.warning} />
            </View>
            <Text style={styles.toolTitle} numberOfLines={1}>
              Planner
            </Text>
            <Text style={styles.toolSub} numberOfLines={1}>
              Daily plan
            </Text>
          </Pressable>

          <Pressable onPress={() => onOpenStudyTab("library")} style={styles.toolTile}>
            <View style={[styles.toolIconWrap, { backgroundColor: colors.surfaceMuted }]}>
              <Ionicons name="library-outline" size={20} color={colors.textSecondary} />
            </View>
            <Text style={styles.toolTitle} numberOfLines={1}>
              Library
            </Text>
            <Text style={styles.toolSub} numberOfLines={1}>
              Past papers
            </Text>
          </Pressable>
        </View>
      </View>

      {/* Today & Study Plan (Combined Clean Card) */}
      <View style={styles.card}>
        <View style={styles.sectionHeader}>
          <Text style={styles.sectionTitle}>Today's Study</Text>
          <Pressable onPress={() => onOpenStudyTab("planner")} hitSlop={8}>
            <Text style={styles.linkText}>Open planner</Text>
          </Pressable>
        </View>

        {activePlan ? (
          <View style={styles.planSummaryBox}>
            <View style={styles.rowBetween}>
              <Text style={styles.planGoal} numberOfLines={1}>
                {activePlan.goal}
              </Text>
              <Text style={styles.planPctText}>{planPct}%</Text>
            </View>
            <View style={styles.progressTrack}>
              <View
                style={[
                  styles.progressFill,
                  { width: `${planPct}%`, backgroundColor: colors.success },
                ]}
              />
            </View>
            <Text style={styles.mutedSmall}>
              {planCompletedCount}/{planTotalCount} tasks complete
              {activePlan.exam_date ? ` · Exam ${activePlan.exam_date}` : ""}
            </Text>
          </View>
        ) : null}

        {todayTasks.length > 0 ? (
          <View style={styles.listStack}>
            {todayTasks.slice(0, 4).map((item) => (
              <Pressable
                key={item.id}
                onPress={() => onOpenStudyTab("planner")}
                style={styles.horizontalRow}
              >
                <Ionicons
                  name={item.completed ? "checkmark-circle" : "ellipse-outline"}
                  size={18}
                  color={item.completed ? colors.success : colors.primary}
                />
                <View style={styles.rowMain}>
                  <Text
                    style={[styles.rowTitle, item.completed && styles.rowTitleDone]}
                    numberOfLines={1}
                  >
                    {item.subject}: {item.topic}
                  </Text>
                  <Text style={styles.mutedSmall}>{item.duration_minutes} min</Text>
                </View>
                <View
                  style={[
                    styles.statusPill,
                    { backgroundColor: item.completed ? colors.successSoft : colors.primarySoft },
                  ]}
                >
                  <Text
                    style={[
                      styles.statusPillText,
                      { color: item.completed ? colors.success : colors.primary },
                    ]}
                  >
                    {item.completed ? "Done" : "To do"}
                  </Text>
                </View>
              </Pressable>
            ))}
          </View>
        ) : (
          <Text style={styles.mutedSmall}>
            No sessions scheduled for today. Open Planner to generate a schedule.
          </Text>
        )}
      </View>

      {/* Revision & Topic Mastery */}
      <View style={styles.card}>
        <View style={styles.sectionHeader}>
          <Text style={styles.sectionTitle}>Revision & Mastery</Text>
          <Pressable onPress={() => onOpenStudyTab("quizzes")} hitSlop={8}>
            <Text style={styles.linkText}>Practise</Text>
          </Pressable>
        </View>

        {dueRevisionItems.length > 0 ? (
          <View style={styles.listStack}>
            {dueRevisionItems.slice(0, 3).map((item) => (
              <Pressable
                key={item.id}
                onPress={() => onOpenStudyTab("quizzes")}
                style={styles.horizontalRow}
              >
                <View style={styles.rowMain}>
                  <Text style={styles.rowTitle} numberOfLines={1}>
                    {item.topic}
                  </Text>
                  <Text style={styles.mutedSmall}>
                    {item.last_accuracy}% accuracy · {item.interval_days}d interval
                  </Text>
                </View>
                <View style={[styles.statusPill, { backgroundColor: colors.warningSoft }]}>
                  <Text style={[styles.statusPillText, { color: colors.warning }]}>Due</Text>
                </View>
              </Pressable>
            ))}
          </View>
        ) : weakTopics.length === 0 ? (
          <Text style={styles.mutedSmall}>
            Complete a practice quiz to track topic mastery and spaced revision.
          </Text>
        ) : null}

        {weakTopics.length > 0 ? (
          <View style={styles.masteryList}>
            {weakTopics.map((tp) => {
              const pct = Math.max(0, Math.min(100, Math.round(tp.accuracy)));
              return (
                <View key={tp.topic} style={styles.masteryItem}>
                  <View style={styles.rowBetween}>
                    <Text style={styles.masteryTopic} numberOfLines={1}>
                      {tp.topic}
                    </Text>
                    <Text style={styles.masteryPct}>{pct}%</Text>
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
        ) : null}
      </View>

      {/* Daily Usage (Compact 2x2 Grid) */}
      {quotaBuckets.length > 0 ? (
        <View style={styles.card}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Daily Usage</Text>
            <Pressable onPress={() => onOpenMoreTab("billing")} hitSlop={8}>
              <Text style={styles.linkText}>Manage plan</Text>
            </Pressable>
          </View>
          <View style={styles.quotaGrid}>
            {quotaBuckets.map(({ label, bucket }) => {
              if (!bucket) return null;
              const pct = Math.min(100, Math.round((bucket.used / bucket.limit) * 100));
              return (
                <View key={label} style={styles.quotaCell}>
                  <View style={styles.rowBetween}>
                    <Text style={styles.quotaLabel} numberOfLines={1}>
                      {label}
                    </Text>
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
        </View>
      ) : null}

      {/* Recent Conversations */}
      <View style={styles.card}>
        <View style={styles.sectionHeader}>
          <Text style={styles.sectionTitle}>Recent Sessions</Text>
          <Pressable onPress={() => onOpenTutor()} hitSlop={8}>
            <Text style={styles.linkText}>All sessions</Text>
          </Pressable>
        </View>
        {failedWidgets.includes("recent conversations") ? (
          <Text style={styles.mutedSmall}>Recent conversations are temporarily unavailable.</Text>
        ) : threads.length === 0 ? (
          <Text style={styles.mutedSmall}>
            No study conversations yet. Tap Start a session above to begin.
          </Text>
        ) : (
          <View style={styles.listStack}>
            {threads.slice(0, 3).map((t) => (
              <Pressable key={t.id} onPress={() => onOpenTutor(t.id)} style={styles.threadRow}>
                <View style={styles.threadIconWrap}>
                  <Ionicons name="chatbubble-ellipses-outline" size={16} color={colors.primary} />
                </View>
                <View style={styles.rowMain}>
                  <Text style={styles.rowTitle} numberOfLines={1}>
                    {t.title || "New Study Session"}
                  </Text>
                  {t.subject ? (
                    <Text style={styles.mutedSmall} numberOfLines={1}>
                      {t.subject}
                    </Text>
                  ) : null}
                </View>
                <Ionicons name="chevron-forward" size={16} color={colors.textMuted} />
              </Pressable>
            ))}
          </View>
        )}
      </View>
    </ScrollView>
  );
}

const createStyles = (colors: ThemeColors, isTablet: boolean, maxContentWidth: number) =>
  StyleSheet.create({
    container: { flex: 1, backgroundColor: colors.bg },
    content: {
      paddingHorizontal: isTablet ? 24 : 16,
      paddingTop: 12,
      paddingBottom: 28,
      gap: 14,
      width: "100%",
      maxWidth: maxContentWidth,
      alignSelf: "center",
    },
    center: { flex: 1, justifyContent: "center", alignItems: "center" },
    errorCard: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "space-between",
      gap: 10,
      backgroundColor: colors.warningSoft,
      borderWidth: 1,
      borderColor: colors.warning,
      borderRadius: 12,
      paddingHorizontal: 12,
      paddingVertical: 10,
    },
    errorText: { flex: 1, color: colors.text, fontSize: 12, lineHeight: 17 },
    errorRetry: { color: colors.primary, fontWeight: "700", fontSize: 12 },
    headerRow: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
      gap: 10,
    },
    headerText: { flex: 1, minWidth: 0 },
    eyebrow: {
      fontSize: 10.5,
      fontWeight: "800",
      letterSpacing: 0.7,
      color: colors.primary,
    },
    greeting: {
      fontSize: 22,
      lineHeight: 28,
      fontWeight: "800",
      letterSpacing: -0.4,
      color: colors.text,
      marginTop: 1,
    },
    meta: { fontSize: 12, color: colors.textMuted, marginTop: 1 },
    headerRight: { flexDirection: "row", alignItems: "center", gap: 8, flexShrink: 0 },
    planBadge: {
      backgroundColor: colors.primarySoft,
      borderWidth: 1,
      borderColor: "rgba(212, 117, 74, 0.3)",
      paddingHorizontal: 11,
      paddingVertical: 6,
      borderRadius: 999,
    },
    planBadgeText: { fontSize: 11, fontWeight: "800", color: colors.primary },
    notificationBtn: {
      width: 40,
      height: 40,
      alignItems: "center",
      justifyContent: "center",
      borderRadius: 20,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      position: "relative",
    },
    notificationBadge: {
      position: "absolute",
      top: -3,
      right: -3,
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
    heroCard: {
      backgroundColor: colors.primary,
      borderRadius: 20,
      padding: 18,
      gap: 8,
    },
    heroBadge: {
      flexDirection: "row",
      alignItems: "center",
      alignSelf: "flex-start",
      gap: 5,
      backgroundColor: "rgba(255,255,255,0.18)",
      paddingHorizontal: 10,
      paddingVertical: 4,
      borderRadius: 999,
    },
    heroBadgeText: {
      fontSize: 11,
      fontWeight: "700",
      color: colors.white,
    },
    heroTitle: {
      fontSize: 20,
      lineHeight: 26,
      fontWeight: "800",
      color: colors.white,
      marginTop: 2,
    },
    heroSub: {
      fontSize: 13,
      lineHeight: 19,
      color: colors.primaryMutedText,
    },
    heroCta: {
      flexDirection: "row",
      alignItems: "center",
      alignSelf: "flex-start",
      gap: 6,
      backgroundColor: colors.white,
      paddingHorizontal: 14,
      paddingVertical: 8,
      borderRadius: 12,
      marginTop: 4,
    },
    heroCtaText: {
      fontSize: 13,
      fontWeight: "700",
      color: colors.primary,
    },
    statsGrid: { flexDirection: "row", gap: 10 },
    statCard: {
      flex: 1,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 15,
      paddingVertical: 12,
      paddingHorizontal: 8,
      alignItems: "center",
      gap: 2,
    },
    statValue: { fontSize: 20, fontWeight: "800", color: colors.text },
    statLabel: { fontSize: 11, fontWeight: "600", color: colors.textMuted },
    toolsSection: { gap: 10 },
    toolsGrid: {
      flexDirection: "row",
      flexWrap: "wrap",
      gap: 10,
    },
    toolTile: {
      width: isTablet ? "23.5%" : "48.3%",
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 16,
      padding: 13,
      gap: 4,
    },
    toolIconWrap: {
      width: 36,
      height: 36,
      borderRadius: 10,
      alignItems: "center",
      justifyContent: "center",
      marginBottom: 4,
    },
    toolTitle: { fontSize: 14, fontWeight: "700", color: colors.text },
    toolSub: { fontSize: 11.5, color: colors.textMuted },
    card: {
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 18,
      padding: 15,
      gap: 12,
    },
    sectionHeader: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
      gap: 8,
    },
    sectionTitle: { fontSize: 15.5, fontWeight: "700", color: colors.text },
    linkText: { fontSize: 12.5, fontWeight: "600", color: colors.primary },
    planSummaryBox: {
      backgroundColor: colors.surfaceMuted,
      borderRadius: 12,
      padding: 11,
      gap: 6,
    },
    planGoal: { flex: 1, fontSize: 13.5, fontWeight: "700", color: colors.text },
    planPctText: { fontSize: 12.5, fontWeight: "700", color: colors.success },
    listStack: { gap: 8 },
    horizontalRow: {
      flexDirection: "row",
      alignItems: "center",
      gap: 10,
      backgroundColor: colors.surfaceMuted,
      borderRadius: 12,
      paddingHorizontal: 11,
      paddingVertical: 10,
    },
    threadRow: {
      flexDirection: "row",
      alignItems: "center",
      gap: 10,
      backgroundColor: colors.surfaceMuted,
      borderRadius: 12,
      paddingHorizontal: 11,
      paddingVertical: 10,
    },
    threadIconWrap: {
      width: 30,
      height: 30,
      borderRadius: 8,
      backgroundColor: colors.primarySoft,
      alignItems: "center",
      justifyContent: "center",
      flexShrink: 0,
    },
    rowMain: { flex: 1, minWidth: 0, gap: 2 },
    rowTitle: { fontSize: 13.5, fontWeight: "600", color: colors.text },
    rowTitleDone: { textDecorationLine: "line-through", color: colors.textMuted },
    mutedSmall: { fontSize: 11.5, color: colors.textMuted },
    statusPill: {
      paddingHorizontal: 8,
      paddingVertical: 3,
      borderRadius: 999,
      flexShrink: 0,
    },
    statusPillText: { fontSize: 11, fontWeight: "700" },
    rowBetween: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
      gap: 8,
    },
    masteryList: { gap: 10 },
    masteryItem: { gap: 5 },
    masteryTopic: { flex: 1, fontSize: 13, fontWeight: "600", color: colors.text },
    masteryPct: { fontSize: 12, fontWeight: "700", color: colors.textSecondary },
    progressTrack: {
      height: 6,
      backgroundColor: colors.surfaceMuted,
      borderRadius: 999,
      overflow: "hidden",
    },
    progressFill: { height: 6, borderRadius: 999 },
    quotaGrid: {
      flexDirection: "row",
      flexWrap: "wrap",
      gap: 10,
    },
    quotaCell: {
      width: "48%",
      backgroundColor: colors.surfaceMuted,
      borderRadius: 12,
      padding: 10,
      gap: 6,
    },
    quotaLabel: { flex: 1, fontSize: 12, fontWeight: "600", color: colors.textSecondary },
    quotaValue: { fontSize: 12, fontWeight: "700", color: colors.text },
  });
