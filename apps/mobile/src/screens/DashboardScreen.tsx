import React, { useCallback, useEffect, useState } from "react";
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
  WalletBalanceResponse,
} from "../api/client";
import { COLORS } from "../theme/colors";

interface DashboardScreenProps {
  accessToken: string;
  profile: MeProfile | null;
  onOpenTutor: (threadId?: string) => void;
  onOpenStudyTab: (subTab: "notes" | "quizzes" | "planner" | "library") => void;
  onOpenMoreTab: (subPage: "billing" | "notifications" | "teacher") => void;
}

export function DashboardScreen({
  accessToken,
  profile,
  onOpenTutor,
  onOpenStudyTab,
  onOpenMoreTab,
}: DashboardScreenProps) {
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [wallet, setWallet] = useState<WalletBalanceResponse | null>(null);
  const [rateLimits, setRateLimits] = useState<RateLimitStatusResponse | null>(null);
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [dueCount, setDueCount] = useState(0);
  const [quizProgress, setQuizProgress] = useState<QuizProgressResponse | null>(null);
  const [notesCount, setNotesCount] = useState(0);

  const loadDashboard = useCallback(async () => {
    try {
      const [w, rl, t, rev, qp, n] = await Promise.allSettled([
        mobileApi.getWallet(accessToken),
        mobileApi.getRateLimits(accessToken),
        mobileApi.listThreads(accessToken, 5),
        mobileApi.getRevisionSchedule(accessToken),
        mobileApi.getQuizProgress(accessToken),
        mobileApi.listNotes(accessToken),
      ]);
      if (w.status === "fulfilled") setWallet(w.value);
      if (rl.status === "fulfilled") setRateLimits(rl.value);
      if (t.status === "fulfilled") setThreads(t.value.items || []);
      if (rev.status === "fulfilled") setDueCount(rev.value.due_count || 0);
      if (qp.status === "fulfilled") setQuizProgress(qp.value);
      if (n.status === "fulfilled") {
        setNotesCount(n.value.total ?? (n.value.items || []).length);
      }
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
        <ActivityIndicator size="large" color={COLORS.primary} />
      </View>
    );
  }

  const name = profile?.display_name || profile?.email?.split("@")[0] || "Student";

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
        <Pressable onPress={() => onOpenMoreTab("billing")} style={styles.planBadge}>
          <Text style={styles.planBadgeText}>{(wallet?.active_plan || "free").toUpperCase()}</Text>
        </Pressable>
      </View>

      <View style={styles.statsGrid}>
        <View style={styles.statCard}>
          <Text style={styles.statValue}>{dueCount}</Text>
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
          <Text style={styles.statValue}>{notesCount}</Text>
          <Text style={styles.statLabel}>Study Notes</Text>
        </View>
      </View>

      <Text style={styles.sectionTitle}>Quick Actions</Text>
      <View style={styles.actionsGrid}>
        <Pressable onPress={() => onOpenTutor()} style={[styles.actionCard, styles.actionPrimary]}>
          <Ionicons name="sparkles" size={20} color={COLORS.white} />
          <Text style={styles.actionPrimaryTitle}>Ask AI Tutor</Text>
          <Text style={styles.actionPrimarySub}>Step-by-step help</Text>
        </Pressable>

        <Pressable onPress={() => onOpenStudyTab("quizzes")} style={styles.actionCard}>
          <Ionicons name="help-buoy" size={20} color={COLORS.primary} />
          <Text style={styles.actionTitle}>Practice Quiz</Text>
          <Text style={styles.actionSub}>Test mastery</Text>
        </Pressable>

        <Pressable onPress={() => onOpenStudyTab("notes")} style={styles.actionCard}>
          <Ionicons name="document-text" size={20} color={COLORS.success} />
          <Text style={styles.actionTitle}>Study Notes</Text>
          <Text style={styles.actionSub}>Upload PDF / photo</Text>
        </Pressable>

        <Pressable onPress={() => onOpenStudyTab("planner")} style={styles.actionCard}>
          <Ionicons name="calendar" size={20} color={COLORS.warning} />
          <Text style={styles.actionTitle}>Study Planner</Text>
          <Text style={styles.actionSub}>Daily revision</Text>
        </Pressable>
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
                        backgroundColor: tp.needs_review ? COLORS.warning : COLORS.success,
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
                        backgroundColor: pct >= 90 ? COLORS.danger : COLORS.primary,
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

      {threads.length === 0 ? (
        <View style={styles.emptyCard}>
          <Text style={styles.emptyText}>
            No study conversations yet. Tap Ask AI Tutor to begin.
          </Text>
        </View>
      ) : (
        <View style={styles.list}>
          {threads.map((t) => (
            <Pressable key={t.id} onPress={() => onOpenTutor(t.id)} style={styles.threadCard}>
              <Ionicons name="chatbubble-ellipses-outline" size={18} color={COLORS.primary} />
              <View style={styles.threadInfo}>
                <Text style={styles.threadTitle} numberOfLines={1}>
                  {t.title || "New Study Session"}
                </Text>
                {t.subject ? <Text style={styles.threadSub}>{t.subject}</Text> : null}
              </View>
              <Ionicons name="chevron-forward" size={16} color={COLORS.textMuted} />
            </Pressable>
          ))}
        </View>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bg },
  content: { padding: 16, paddingBottom: 28, gap: 14 },
  center: { flex: 1, justifyContent: "center", alignItems: "center" },
  flex1: { flex: 1 },
  headerRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  headerText: { flex: 1, marginRight: 12 },
  greeting: { fontSize: 21, fontWeight: "800", color: COLORS.text },
  meta: { fontSize: 12, color: COLORS.textMuted, marginTop: 2 },
  planBadge: {
    backgroundColor: COLORS.primarySoft,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 999,
  },
  planBadgeText: { fontSize: 11, fontWeight: "800", color: COLORS.primary },
  statsGrid: { flexDirection: "row", gap: 10 },
  statCard: {
    flex: 1,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 14,
    padding: 12,
    alignItems: "center",
  },
  statValue: { fontSize: 20, fontWeight: "800", color: COLORS.text },
  statLabel: { fontSize: 11, color: COLORS.textMuted, marginTop: 2 },
  teacherBanner: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    backgroundColor: COLORS.primarySoft,
    borderWidth: 1,
    borderColor: COLORS.primary,
    borderRadius: 14,
    padding: 12,
  },
  teacherTitle: { fontSize: 14, fontWeight: "700", color: COLORS.primaryDark },
  teacherSub: { fontSize: 11, color: COLORS.textSecondary },
  sectionHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginTop: 4,
  },
  sectionTitle: { fontSize: 15, fontWeight: "700", color: COLORS.text },
  linkText: { fontSize: 12, fontWeight: "600", color: COLORS.primary },
  actionsGrid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  actionCard: {
    width: "48.5%",
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 16,
    padding: 14,
    gap: 4,
  },
  actionPrimary: {
    backgroundColor: COLORS.primary,
    borderColor: COLORS.primary,
  },
  actionPrimaryTitle: {
    fontSize: 14,
    fontWeight: "700",
    color: COLORS.white,
    marginTop: 4,
  },
  actionPrimarySub: { fontSize: 11, color: COLORS.primaryMutedText },
  actionTitle: {
    fontSize: 14,
    fontWeight: "700",
    color: COLORS.text,
    marginTop: 4,
  },
  actionSub: { fontSize: 11, color: COLORS.textMuted },
  card: {
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 14,
    padding: 14,
    gap: 10,
  },
  topicRow: { gap: 4 },
  topicHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: 8,
  },
  topicName: { flex: 1, fontSize: 12, fontWeight: "600", color: COLORS.text },
  topicMeta: { flexDirection: "row", alignItems: "center", gap: 6 },
  reviewPill: {
    fontSize: 10,
    fontWeight: "700",
    color: COLORS.warning,
    backgroundColor: COLORS.warningSoft,
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 999,
  },
  topicPct: { fontSize: 12, fontWeight: "700", color: COLORS.textSecondary },
  quotaLabel: { fontSize: 12, color: COLORS.textSecondary },
  quotaValue: { fontSize: 12, fontWeight: "700", color: COLORS.text },
  progressTrack: {
    height: 6,
    backgroundColor: COLORS.surfaceMuted,
    borderRadius: 999,
    overflow: "hidden",
  },
  progressFill: { height: 6, borderRadius: 999 },
  emptyCard: {
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 14,
    padding: 16,
  },
  emptyText: { fontSize: 13, color: COLORS.textMuted, textAlign: "center" },
  list: { gap: 8 },
  threadCard: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 14,
    padding: 12,
  },
  threadInfo: { flex: 1 },
  threadTitle: { fontSize: 13, fontWeight: "600", color: COLORS.text },
  threadSub: { fontSize: 11, color: COLORS.textMuted, marginTop: 2 },
});
