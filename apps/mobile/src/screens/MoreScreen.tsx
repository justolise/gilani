import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  BackHandler,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  View,
} from "react-native";
import * as Updates from "expo-updates";
import { ENV } from "../config/env";
import * as WebBrowser from "expo-web-browser";
import { KeyboardAvoidingView } from "react-native-keyboard-controller";
import { Ionicons } from "@expo/vector-icons";
import {
  AIMonthlySpendStatus,
  AIUsageHistoryItem,
  EscalationItem,
  MeProfile,
  mobileApi,
  NotificationItem,
  PlanDetailsResponse,
  RateLimitStatusResponse,
  ThreadSummary,
  WalletBalanceResponse,
} from "../api/client";
import { RichMessageText } from "../components/RichMessageText";
import { TeacherApplicationScreen } from "./TeacherApplicationScreen";
import { TeacherStudentAssignmentsScreen } from "./TeacherStudentAssignmentsScreen";
import { StudentSchoolMembershipScreen } from "./StudentSchoolMembershipScreen";
import { SITE_LINKS } from "../config/siteLinks";
import { useToast } from "../context/ToastContext";
import { getFriendlyErrorMessage } from "../lib/errors";
import {
  cancelDailyRevisionReminder,
  hasDailyRevisionReminderScheduled,
  scheduleDailyRevisionReminder,
} from "../lib/notifications";
import { ThemeColors } from "../theme/colors";
import { ThemeMode, useTheme } from "../theme/ThemeContext";

export type MoreSection =
  | "menu"
  | "billing"
  | "notifications"
  | "settings"
  | "studentEscalations"
  | "studentTeachers"
  | "studentSchool"
  | "teacher"
  | "teacherAssignments"
  | "teacherApplication"
  | "support";

function formatNotificationDate(value?: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString();
}

interface MoreScreenProps {
  accessToken: string;
  profile: MeProfile | null;
  isActive?: boolean;
  initialSection?: MoreSection;
  onProfileUpdated: (profile: MeProfile) => void;
  onUnreadCountChange?: (count: number) => void;
  onSignOut: () => void;
}

export function MoreScreen({
  accessToken,
  profile,
  isActive = true,
  initialSection = "menu",
  onProfileUpdated,
  onUnreadCountChange,
  onSignOut,
}: MoreScreenProps) {
  const [checkingUpdate, setCheckingUpdate] = useState(false);

  const handleCheckForUpdates = async () => {
    if (__DEV__ || !Updates.isEnabled) {
      Alert.alert(
        "App Updates",
        `OTA updates are only active in installed preview/production builds.\nChannel: ${Updates.channel || "none"}\nRuntime: ${Updates.runtimeVersion || "unknown"}`,
      );
      return;
    }
    setCheckingUpdate(true);
    try {
      const check = await Updates.checkForUpdateAsync();
      if (!check.isAvailable) {
        Alert.alert(
          "Up to date",
          `You are on the latest update.\nChannel: ${Updates.channel || "default"}\nRuntime: ${Updates.runtimeVersion || "unknown"}`,
        );
        return;
      }
      await Updates.fetchUpdateAsync();
      Alert.alert("Update downloaded", "Restarting GilaniAI to apply the latest update…", [
        { text: "Restart now", onPress: () => void Updates.reloadAsync() },
      ]);
    } catch (err) {
      Alert.alert(
        "Update check failed",
        getFriendlyErrorMessage(err, "Could not check for updates."),
      );
    } finally {
      setCheckingUpdate(false);
    }
  };

  const { colors, mode, setMode } = useTheme();
  const toast = useToast();
  const styles = useMemo(() => createStyles(colors), [colors]);

  const [section, setSection] = useState<MoreSection>(initialSection);

  // Billing
  const [wallet, setWallet] = useState<WalletBalanceResponse | null>(null);
  const [plans, setPlans] = useState<PlanDetailsResponse[]>([]);
  const [paymentHistory, setPaymentHistory] = useState<
    Array<{
      id: string;
      status: string;
      amount_kes: number;
      currency: string;
      plan_key?: string | null;
      topup_credits: number;
      provider_receipt?: string | null;
      created_at: string;
    }>
  >([]);
  const [aiUsageHistory, setAiUsageHistory] = useState<AIUsageHistoryItem[]>([]);
  const [aiMonthlySpend, setAiMonthlySpend] = useState<AIMonthlySpendStatus | null>(null);
  const [mpesaPhone, setMpesaPhone] = useState("");
  const [mpesaPlan, setMpesaPlan] = useState<"pro" | "topup">("pro");
  const [topupAmount, setTopupAmount] = useState("100");
  const [paying, setPaying] = useState(false);
  const [paymentPending, setPaymentPending] = useState(false);
  const [paymentMessage, setPaymentMessage] = useState<string | null>(null);
  const paymentPollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const paymentIdempotencyRef = useRef<{ fingerprint: string; key: string } | null>(null);

  // Student escalations
  const [studentThreads, setStudentThreads] = useState<ThreadSummary[]>([]);
  const [studentEscalations, setStudentEscalations] = useState<
    Array<{
      id: string;
      conversation_id: string;
      reason?: string | null;
      status: string;
      reviewer_display_name?: string | null;
      created_at?: string | null;
    }>
  >([]);
  const [selectedStudentThreadId, setSelectedStudentThreadId] = useState<string>("");
  const [studentTeacherEmail, setStudentTeacherEmail] = useState("");
  const [studentReason, setStudentReason] = useState("");
  const [submittingEscalation, setSubmittingEscalation] = useState(false);
  const [submittedEscalationMsg, setSubmittedEscalationMsg] = useState<string | null>(null);

  // Notifications
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [notificationUnreadCount, setNotificationUnreadCount] = useState(0);
  const [notificationsLoading, setNotificationsLoading] = useState(false);
  const [notificationsError, setNotificationsError] = useState<string | null>(null);
  const [notificationFilter, setNotificationFilter] = useState<"all" | "unread">("all");
  const [revisionRemindersEnabled, setRevisionRemindersEnabled] = useState(true);
  const [savingRevisionReminders, setSavingRevisionReminders] = useState(false);
  const [deviceReminderEnabled, setDeviceReminderEnabled] = useState(false);
  const [savingDeviceReminder, setSavingDeviceReminder] = useState(false);

  // Settings / Profile
  const [displayName, setDisplayName] = useState(profile?.display_name || "");
  const [curriculum, setCurriculum] = useState(profile?.curriculum || "");
  const [gradeLevel, setGradeLevel] = useState(profile?.grade_level || "");
  const [rateLimits, setRateLimits] = useState<RateLimitStatusResponse | null>(null);
  const [customPreferences, setCustomPreferences] = useState<Record<string, unknown>>({});
  const [tutorTone, setTutorTone] = useState("encouraging");
  const [tutorStyle, setTutorStyle] = useState("step_by_step");
  const [tutorDepth, setTutorDepth] = useState("balanced");
  const [latexAutoRender, setLatexAutoRender] = useState(true);
  const [codeExecutionEnabled, setCodeExecutionEnabled] = useState(true);
  const [savingSettings, setSavingSettings] = useState(false);

  // Teacher dashboard & escalations
  const [escalations, setEscalations] = useState<EscalationItem[]>([]);
  const [escalationFilter, setEscalationFilter] = useState<
    "all" | "pending" | "in_review" | "resolved"
  >("all");
  const [resolutionNotes, setResolutionNotes] = useState<Record<string, string>>({});
  const [threadPreview, setThreadPreview] = useState<Array<{
    role: string;
    content: string;
  }> | null>(null);

  // Account deletion OTP
  const [deleteOtpOpen, setDeleteOtpOpen] = useState(false);
  const [deleteOtp, setDeleteOtp] = useState("");
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [deletionStatusToken, setDeletionStatusToken] = useState<string | null>(null);
  const [deletionStatus, setDeletionStatus] = useState<{
    status: string;
    stage: string | null;
    attempts: number;
    completed_at?: string | null;
    last_error_category?: string | null;
  } | null>(null);
  const [checkingDeletionStatus, setCheckingDeletionStatus] = useState(false);

  // Support
  const [contactEmail, setContactEmail] = useState(profile?.email || "");
  const [contactSubject, setContactSubject] = useState("");
  const [contactMessage, setContactMessage] = useState("");
  const [sendingSupport, setSendingSupport] = useState(false);

  const isTeacherOrAdmin = profile?.roles?.includes("teacher") || profile?.roles?.includes("admin");
  const visibleNotifications = useMemo(
    () =>
      notificationFilter === "unread" ? notifications.filter((item) => !item.read) : notifications,
    [notificationFilter, notifications],
  );

  useEffect(() => {
    setSection(initialSection);
  }, [initialSection]);

  const loadBilling = useCallback(async () => {
    const [w, p, usage, budget, history] = await Promise.allSettled([
      mobileApi.getWallet(accessToken),
      mobileApi.listPlans(accessToken),
      mobileApi.getAIUsageHistory(accessToken, 50),
      mobileApi.getAIMonthlySpendStatus(accessToken),
      mobileApi.listMyPayments(accessToken, 20, 0),
    ]);
    if (w.status === "fulfilled") setWallet(w.value);
    if (p.status === "fulfilled") setPlans(Array.isArray(p.value) ? p.value : []);
    if (usage.status === "fulfilled") setAiUsageHistory(usage.value);
    if (budget.status === "fulfilled") setAiMonthlySpend(budget.value);
    if (history.status === "fulfilled") setPaymentHistory(history.value.items || []);
  }, [accessToken]);

  const loadNotifications = useCallback(async () => {
    setNotificationsLoading(true);
    setNotificationsError(null);
    try {
      const res = await mobileApi.listNotifications(accessToken);
      setNotifications(res.items || []);
      setNotificationUnreadCount(res.unread_count ?? 0);
      onUnreadCountChange?.(res.unread_count ?? 0);
      setDeviceReminderEnabled(await hasDailyRevisionReminderScheduled());
    } catch (err) {
      setNotificationsError(getFriendlyErrorMessage(err, "Could not load notifications."));
    } finally {
      setNotificationsLoading(false);
    }
  }, [accessToken, onUnreadCountChange]);

  const loadSettings = useCallback(async () => {
    const [settingsRes, limitsRes] = await Promise.allSettled([
      mobileApi.getSettings(accessToken),
      isTeacherOrAdmin ? Promise.resolve(null) : mobileApi.getRateLimits(accessToken),
    ]);
    if (settingsRes.status === "fulfilled") {
      const res = settingsRes.value;
      if (res.pedagogy?.tutor_tone) setTutorTone(res.pedagogy.tutor_tone);
      if (res.pedagogy?.tutor_style) setTutorStyle(res.pedagogy.tutor_style);
      if (res.pedagogy?.tutor_depth) setTutorDepth(res.pedagogy.tutor_depth);
      if (typeof res.pedagogy?.latex_auto_render === "boolean") {
        setLatexAutoRender(res.pedagogy.latex_auto_render);
      }
      if (typeof res.pedagogy?.code_execution_enabled === "boolean") {
        setCodeExecutionEnabled(res.pedagogy.code_execution_enabled);
      }
      const preferences = res.custom_preferences ?? {};
      setCustomPreferences(preferences);
      setRevisionRemindersEnabled(preferences.revisionReminders !== false);
    }
    if (limitsRes.status === "fulfilled" && limitsRes.value) {
      setRateLimits(limitsRes.value);
    }
  }, [accessToken, isTeacherOrAdmin]);

  const loadTeacherQueue = useCallback(async () => {
    const res = await mobileApi.listTeacherEscalations(accessToken, escalationFilter);
    setEscalations(Array.isArray(res) ? res : []);
  }, [accessToken, escalationFilter]);

  useEffect(() => {
    if (section === "billing") loadBilling().catch(() => {});
    else if (section === "notifications") {
      loadNotifications().catch(() => {});
      if (!isTeacherOrAdmin) loadSettings().catch(() => {});
    } else if (section === "settings") loadSettings().catch(() => {});
    else if (section === "teacher") loadTeacherQueue().catch(() => {});
    else if (section === "studentEscalations") {
      Promise.allSettled([
        mobileApi.listThreads(accessToken, 20, 0),
        mobileApi.listStudentEscalations(accessToken, 50, 0),
      ])
        .then(([threadsRes, escRes]) => {
          if (threadsRes.status === "fulfilled") {
            const items = threadsRes.value.threads || [];
            setStudentThreads(items);
            if (items.length > 0 && !selectedStudentThreadId) {
              setSelectedStudentThreadId(items[0].id);
            }
          }
          if (escRes.status === "fulfilled") {
            setStudentEscalations(escRes.value.items || []);
          }
        })
        .catch(() => {});
    }
  }, [
    section,
    accessToken,
    selectedStudentThreadId,
    loadBilling,
    loadNotifications,
    loadSettings,
    loadTeacherQueue,
    isTeacherOrAdmin,
  ]);

  useEffect(() => {
    return () => {
      if (paymentPollRef.current) clearInterval(paymentPollRef.current);
    };
  }, []);

  useEffect(() => {
    if (!isActive) return;
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      if (threadPreview) {
        setThreadPreview(null);
        return true;
      }
      if (section !== "menu") {
        setSection("menu");
        return true;
      }
      return false;
    });
    return () => sub.remove();
  }, [isActive, section, threadPreview]);

  const handleMpesaPay = async () => {
    if (!mpesaPhone.trim()) {
      Alert.alert("Phone required", "Enter your Safaricom M-Pesa phone number.");
      return;
    }
    if (paymentPollRef.current) {
      clearInterval(paymentPollRef.current);
      paymentPollRef.current = null;
    }
    setPaying(true);
    setPaymentMessage(null);
    try {
      const amount = mpesaPlan === "topup" ? Number(topupAmount) || 100 : undefined;
      const fingerprint = [mpesaPhone.trim(), mpesaPlan, amount ?? ""].join("|");
      const previousAttempt = paymentIdempotencyRef.current;
      const idempotencyKey =
        previousAttempt?.fingerprint === fingerprint
          ? previousAttempt.key
          : `mob-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
      paymentIdempotencyRef.current = { fingerprint, key: idempotencyKey };

      const res = await mobileApi.initiateMpesaPayment(accessToken, {
        phone: mpesaPhone.trim(),
        plan: mpesaPlan,
        amount,
        idempotency_key: idempotencyKey,
      });
      setPaymentPending(true);
      setPaymentMessage(res.customer_message || "Check your phone for the M-Pesa PIN prompt.");
      let attempts = 0;
      let pollInFlight = false;
      paymentPollRef.current = setInterval(() => {
        if (pollInFlight) return;
        attempts += 1;
        pollInFlight = true;
        mobileApi
          .getPaymentStatus(accessToken, res.payment_id)
          .then((st) => {
            setPaymentMessage(`Payment status: ${st.status}`);
            if (["completed", "failed", "cancelled"].includes(st.status)) {
              if (paymentPollRef.current) {
                clearInterval(paymentPollRef.current);
                paymentPollRef.current = null;
              }
              paymentIdempotencyRef.current = null;
              setPaymentPending(false);
              void loadBilling();
            } else if (attempts >= 75) {
              if (paymentPollRef.current) {
                clearInterval(paymentPollRef.current);
                paymentPollRef.current = null;
              }
              setPaymentMessage(
                "Payment is still processing. Tap Check Payment Status to safely resume checking.",
              );
            }
          })
          .catch(() => {
            setPaymentMessage("Unable to check payment status. Retrying…");
            if (attempts >= 75 && paymentPollRef.current) {
              clearInterval(paymentPollRef.current);
              paymentPollRef.current = null;
            }
          })
          .finally(() => {
            pollInFlight = false;
          });
      }, 4000);
    } catch (err) {
      Alert.alert("M-Pesa Error", getFriendlyErrorMessage(err));
    } finally {
      setPaying(false);
    }
  };

  const handleRevisionRemindersChange = async (enabled: boolean) => {
    const previous = revisionRemindersEnabled;
    setRevisionRemindersEnabled(enabled);
    setSavingRevisionReminders(true);
    try {
      const currentSettings = await mobileApi.getSettings(accessToken);
      const nextPreferences = {
        ...(currentSettings.custom_preferences ?? customPreferences),
        revisionReminders: enabled,
      };
      const updated = await mobileApi.updateSettings(accessToken, {
        custom_preferences: nextPreferences,
      });
      const savedPreferences = updated.custom_preferences ?? nextPreferences;
      setCustomPreferences(savedPreferences);
      setRevisionRemindersEnabled(savedPreferences.revisionReminders !== false);
      toast.success(enabled ? "Revision reminders enabled." : "Revision reminders disabled.");
    } catch (err) {
      setRevisionRemindersEnabled(previous);
      Alert.alert(
        "Could not update reminders",
        getFriendlyErrorMessage(err, "Your reminder preference was not changed."),
      );
    } finally {
      setSavingRevisionReminders(false);
    }
  };

  const handleDeviceReminderChange = async (enabled: boolean) => {
    setSavingDeviceReminder(true);
    try {
      const updated = enabled
        ? await scheduleDailyRevisionReminder(19, 0)
        : await cancelDailyRevisionReminder();
      if (updated) setDeviceReminderEnabled(enabled);
      if (!updated) {
        Alert.alert(
          enabled ? "Permission needed" : "Could not update reminder",
          enabled
            ? "Allow notifications in device settings to schedule the daily reminder."
            : "The device reminder could not be changed. Please try again.",
        );
      } else {
        toast.success(
          enabled ? "Daily 7:00 PM reminder enabled." : "Daily device reminder disabled.",
        );
      }
    } finally {
      setSavingDeviceReminder(false);
    }
  };

  const markNotificationRead = async (id: string) => {
    try {
      await mobileApi.markNotificationsRead(accessToken, [id]);
      await loadNotifications();
    } catch (err) {
      Alert.alert("Could not update notification", getFriendlyErrorMessage(err));
    }
  };

  const handleSaveSettings = async () => {
    const finalCurriculum = curriculum.trim();
    const finalGradeLevel = gradeLevel.trim();
    setSavingSettings(true);
    try {
      const updated = await mobileApi.updateMe(accessToken, {
        display_name: displayName.trim() || undefined,
        ...(isTeacherOrAdmin
          ? {}
          : {
              curriculum: finalCurriculum || undefined,
              grade_level: finalGradeLevel || undefined,
            }),
      });
      if (!isTeacherOrAdmin) {
        await mobileApi.updateSettings(accessToken, {
          pedagogy: {
            tutor_tone: tutorTone,
            tutor_style: tutorStyle,
            tutor_depth: tutorDepth,
            latex_auto_render: latexAutoRender,
            code_execution_enabled: codeExecutionEnabled,
          },
        });
      }
      onProfileUpdated(updated);
      toast.success(
        isTeacherOrAdmin ? "Teacher profile updated." : "Profile and tutor preferences saved.",
      );
    } catch (err) {
      Alert.alert("Error", getFriendlyErrorMessage(err));
    } finally {
      setSavingSettings(false);
    }
  };

  const handleExportData = async () => {
    try {
      const result = await mobileApi.createAccountExportArchiveLink(accessToken);
      const apiBaseUrl = ENV.apiBaseUrl.replace(/\/+$/, "");
      await WebBrowser.openBrowserAsync(`${apiBaseUrl}${result.download_path}`);
    } catch (err) {
      Alert.alert("Export failed", getFriendlyErrorMessage(err));
    }
  };

  const handleSendSupport = async () => {
    if (!contactSubject.trim() || !contactMessage.trim()) return;
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(contactEmail.trim())) {
      Alert.alert("Email required", "Enter a valid email address so Support can reply.");
      return;
    }
    setSendingSupport(true);
    try {
      await mobileApi.submitContactMessage({
        name: profile?.display_name || "Mobile User",
        email: contactEmail.trim(),
        subject: contactSubject.trim(),
        message: contactMessage.trim(),
      });
      setContactSubject("");
      setContactMessage("");
      toast.success("Support message sent. We will reply by email.");
    } catch (err) {
      Alert.alert("Error", getFriendlyErrorMessage(err));
    } finally {
      setSendingSupport(false);
    }
  };

  if (section === "teacherApplication") {
    return (
      <View style={styles.root}>
        <Pressable onPress={() => setSection("menu")} style={styles.backBar}>
          <Ionicons name="arrow-back" size={18} color={colors.primary} />
          <Text style={styles.backText}>Back to More</Text>
        </Pressable>
        <TeacherApplicationScreen accessToken={accessToken} />
      </View>
    );
  }

  if (section === "teacherAssignments" || section === "studentTeachers") {
    return (
      <TeacherStudentAssignmentsScreen
        accessToken={accessToken}
        mode={section === "teacherAssignments" ? "teacher" : "student"}
        onBack={() => setSection("menu")}
      />
    );
  }

  if (section === "studentSchool") {
    return (
      <StudentSchoolMembershipScreen accessToken={accessToken} onBack={() => setSection("menu")} />
    );
  }

  if (section !== "menu") {
    const pendingCount = escalations.filter((e) => e.status === "pending").length;
    const inReviewCount = escalations.filter((e) => e.status === "in_review").length;
    const resolvedCount = escalations.filter((e) => e.status === "resolved").length;

    return (
      <View style={styles.root}>
        <Pressable onPress={() => setSection("menu")} style={styles.backBar}>
          <Ionicons name="arrow-back" size={18} color={colors.primary} />
          <Text style={styles.backText}>Back to More</Text>
        </Pressable>

        <KeyboardAvoidingView behavior="padding" style={{ flex: 1 }}>
          <ScrollView
            contentContainerStyle={styles.content}
            keyboardShouldPersistTaps="handled"
            automaticallyAdjustKeyboardInsets
          >
            {section === "billing" && !isTeacherOrAdmin && (
              <>
                <View style={styles.card}>
                  <Text style={styles.cardTitle}>Wallet & Plan</Text>
                  <Text style={styles.bigValue}>
                    {(wallet?.active_plan || "free").toUpperCase()}
                  </Text>
                  <Text style={styles.cardSub}>
                    Token Balance: {wallet?.balance_tokens ?? 0} tokens
                  </Text>
                </View>

                <View style={styles.card}>
                  <Text style={styles.cardTitle}>Monthly AI credit spending</Text>
                  <Text style={styles.cardSub}>
                    {aiMonthlySpend
                      ? `${aiMonthlySpend.spent_credits.toLocaleString()} credits used this month`
                      : "Monthly spending information is unavailable."}
                  </Text>
                  {aiMonthlySpend?.monthly_credit_spend_cap != null ? (
                    <>
                      <Text style={styles.cardSub}>
                        Cap: {aiMonthlySpend.monthly_credit_spend_cap.toLocaleString()} credits
                      </Text>
                      <Text style={styles.cardSub}>
                        Remaining: {(aiMonthlySpend.remaining_credits ?? 0).toLocaleString()}{" "}
                        credits
                      </Text>
                    </>
                  ) : (
                    <Text style={styles.cardSub}>
                      No monthly spending cap is configured for this plan.
                    </Text>
                  )}
                  <Text style={styles.cardSub}>
                    Included monthly allowance:{" "}
                    {aiMonthlySpend?.monthly_included_credits.toLocaleString() ?? "—"} credits
                  </Text>
                </View>

                <View style={styles.card}>
                  <Text style={styles.cardTitle}>Pay with M-Pesa STK Push</Text>
                  <View style={styles.row}>
                    {(["pro", "topup"] as const).map((p) => (
                      <Pressable
                        key={p}
                        onPress={() => setMpesaPlan(p)}
                        disabled={paymentPending}
                        style={[styles.chip, mpesaPlan === p && styles.chipActive]}
                      >
                        <Text style={styles.chipText}>
                          {p === "pro" ? "Pro Plan" : "Token Top-Up"}
                        </Text>
                      </Pressable>
                    ))}
                  </View>
                  {mpesaPlan === "topup" && (
                    <TextInput
                      value={topupAmount}
                      editable={!paymentPending}
                      onChangeText={setTopupAmount}
                      keyboardType="number-pad"
                      placeholder="Amount in KES (min 50)"
                      placeholderTextColor={colors.textMuted}
                      style={styles.input}
                    />
                  )}
                  <TextInput
                    value={mpesaPhone}
                    editable={!paymentPending}
                    onChangeText={setMpesaPhone}
                    keyboardType="phone-pad"
                    placeholder="254712345678"
                    placeholderTextColor={colors.textMuted}
                    style={styles.input}
                  />
                  {paymentMessage ? <Text style={styles.infoBanner}>{paymentMessage}</Text> : null}
                  <Pressable onPress={handleMpesaPay} disabled={paying} style={styles.primaryBtn}>
                    {paying ? (
                      <ActivityIndicator color={colors.white} />
                    ) : (
                      <Text style={styles.primaryBtnText}>
                        {paymentPending ? "Check Payment Status" : "Send M-Pesa Prompt"}
                      </Text>
                    )}
                  </Pressable>
                </View>

                {plans.map((pl) => (
                  <View key={pl.id} style={styles.card}>
                    <Text style={styles.cardTitle}>
                      {pl.label} — KES {pl.price_kes}
                    </Text>
                    <Text style={styles.cardSub}>{pl.description}</Text>
                  </View>
                ))}
                <View style={styles.card}>
                  <View style={styles.switchRow}>
                    <Text style={styles.cardTitle}>Payment History & Receipts</Text>
                    <Pressable onPress={() => loadBilling()} accessibilityRole="button">
                      <Text style={styles.outlineBtnText}>Refresh</Text>
                    </Pressable>
                  </View>
                  {paymentHistory.length === 0 ? (
                    <Text style={styles.cardSub}>No payment transactions yet.</Text>
                  ) : (
                    paymentHistory.map((item, index) => (
                      <View
                        key={item.id}
                        style={{
                          paddingVertical: 10,
                          borderTopWidth: index === 0 ? 0 : StyleSheet.hairlineWidth,
                          borderTopColor: colors.border,
                        }}
                      >
                        <Text style={styles.cardTitle}>
                          {item.currency} {item.amount_kes.toLocaleString()} ·{" "}
                          {(item.plan_key || "topup").toUpperCase()}
                        </Text>
                        <Text style={styles.cardSub}>
                          Status: {item.status}
                          {item.topup_credits > 0
                            ? ` · +${item.topup_credits.toLocaleString()} credits`
                            : ""}
                          {item.provider_receipt ? ` · Receipt: ${item.provider_receipt}` : ""}
                        </Text>
                        <Text style={styles.cardSub}>
                          {new Date(item.created_at).toLocaleString()}
                        </Text>
                      </View>
                    ))
                  )}
                </View>

                <View style={styles.card}>
                  <View style={styles.switchRow}>
                    <Text style={styles.cardTitle}>Recent AI usage & charges</Text>
                    <Pressable onPress={() => loadBilling()} accessibilityRole="button">
                      <Text style={styles.outlineBtnText}>Refresh</Text>
                    </Pressable>
                  </View>
                  {aiUsageHistory.length === 0 ? (
                    <Text style={styles.cardSub}>No billable AI usage recorded yet.</Text>
                  ) : (
                    aiUsageHistory.map((item, index) => (
                      <View
                        key={`${item.operation_id}-${index}`}
                        style={{
                          paddingVertical: 10,
                          borderTopWidth: index === 0 ? 0 : StyleSheet.hairlineWidth,
                          borderTopColor: colors.border,
                        }}
                      >
                        <Text style={styles.cardSub}>
                          {{
                            chat: "Chats",
                            rag_query_embedding: "Embeddings",
                            quiz_rag_embedding: "Embeddings",
                            global_resource_embedding: "Embeddings",
                            note_embedding: "Notes",
                            study_plan_generation: "Planner",
                            quiz_generation: "Quizzes",
                            thread_title: "Title",
                            audio_transcription: "Audio",
                          }[item.task_type] ?? item.task_type.replaceAll("_", " ")}{" "}
                          · {item.status}
                        </Text>
                        <Text style={styles.cardTitle}>{item.display_name || "—"}</Text>
                        <Text style={styles.cardSub}>
                          {item.total_tokens.toLocaleString()} tokens
                          {item.quoted_customer_charge_credits != null
                            ? ` · ${item.quoted_customer_charge_credits.toLocaleString()} credits`
                            : " · no learner charge recorded"}
                        </Text>
                        <Text style={styles.cardSub}>
                          {new Date(item.created_at).toLocaleString()}
                          {item.usage_source !== "provider"
                            ? ` · usage: ${item.usage_source.replaceAll("_", " ")}`
                            : ""}
                        </Text>
                      </View>
                    ))
                  )}
                </View>
                <Pressable
                  onPress={() => WebBrowser.openBrowserAsync(SITE_LINKS.pricing)}
                  style={styles.outlineBtn}
                >
                  <Text style={styles.outlineBtnText}>
                    Compare Full Plan Details on gilaniai.site
                  </Text>
                </Pressable>
              </>
            )}

            {section === "notifications" && (
              <>
                {!isTeacherOrAdmin && (
                  <>
                    <View style={styles.card}>
                      <View style={styles.switchRow}>
                        <View style={{ flex: 1, gap: 4 }}>
                          <Text style={styles.cardTitle}>In-app revision reminders</Text>
                          <Text style={styles.cardSub}>
                            Receive reminders when a spaced-revision topic is due.
                          </Text>
                        </View>
                        <Switch
                          value={revisionRemindersEnabled}
                          onValueChange={handleRevisionRemindersChange}
                          disabled={savingRevisionReminders}
                          trackColor={{ true: colors.primary }}
                        />
                      </View>
                      <View style={styles.switchRow}>
                        <View style={{ flex: 1, gap: 4 }}>
                          <Text style={styles.cardTitle}>Daily 7:00 PM device reminder</Text>
                          <Text style={styles.cardSub}>
                            A local reminder scheduled on this phone.
                          </Text>
                        </View>
                        <Switch
                          value={deviceReminderEnabled}
                          onValueChange={handleDeviceReminderChange}
                          disabled={savingDeviceReminder}
                          trackColor={{ true: colors.primary }}
                        />
                      </View>
                    </View>
                  </>
                )}
                <View
                  style={styles.row}
                  accessibilityRole="toolbar"
                  accessibilityLabel="Notification filters"
                >
                  {(["all", "unread"] as const).map((filter) => (
                    <Pressable
                      key={filter}
                      onPress={() => setNotificationFilter(filter)}
                      accessibilityRole="button"
                      accessibilityState={{ selected: notificationFilter === filter }}
                      style={[
                        styles.chip,
                        notificationFilter === filter && styles.chipActive,
                        { minHeight: 44, justifyContent: "center" },
                      ]}
                    >
                      <Text style={styles.chipText}>
                        {filter === "all"
                          ? `All (${notifications.length})`
                          : `Unread (${notificationUnreadCount})`}
                      </Text>
                    </Pressable>
                  ))}
                </View>
                <View style={styles.rowBetween}>
                  {notificationUnreadCount > 0 ? (
                    <Pressable
                      accessibilityRole="button"
                      accessibilityLabel={`Mark all ${notificationUnreadCount} notifications as read`}
                      style={{ minHeight: 44, justifyContent: "center" }}
                      onPress={async () => {
                        try {
                          await mobileApi.markNotificationsRead(accessToken);
                          await loadNotifications();
                        } catch (err) {
                          Alert.alert(
                            "Could not update notifications",
                            getFriendlyErrorMessage(err),
                          );
                        }
                      }}
                    >
                      <Text style={styles.linkText}>Mark all read ({notificationUnreadCount})</Text>
                    </Pressable>
                  ) : (
                    <Text style={styles.cardSub}>All caught up</Text>
                  )}
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel="Clear all notifications"
                    style={{ minHeight: 44, justifyContent: "center" }}
                    onPress={() => {
                      Alert.alert("Clear notifications?", "This removes all your notifications.", [
                        { text: "Cancel", style: "cancel" },
                        {
                          text: "Clear all",
                          style: "destructive",
                          onPress: () => {
                            void mobileApi
                              .clearNotifications(accessToken)
                              .then(loadNotifications)
                              .catch((err) =>
                                Alert.alert(
                                  "Could not clear notifications",
                                  getFriendlyErrorMessage(err),
                                ),
                              );
                          },
                        },
                      ]);
                    }}
                  >
                    <Text style={[styles.linkText, { color: colors.danger }]}>Clear all</Text>
                  </Pressable>
                </View>
                {notificationsError ? (
                  <View style={styles.infoBanner}>
                    <Text style={{ color: colors.danger }}>{notificationsError}</Text>
                    <Pressable
                      onPress={() => void loadNotifications()}
                      accessibilityRole="button"
                      accessibilityLabel="Retry loading notifications"
                      style={{ minHeight: 44, justifyContent: "center" }}
                    >
                      <Text style={styles.linkText}>Try again</Text>
                    </Pressable>
                  </View>
                ) : notificationsLoading && notifications.length === 0 ? (
                  <ActivityIndicator color={colors.primary} />
                ) : visibleNotifications.length === 0 ? (
                  <Text style={styles.emptyText}>
                    {notificationFilter === "unread"
                      ? "You have no unread notifications."
                      : "No notifications yet."}
                  </Text>
                ) : (
                  visibleNotifications.map((n) => (
                    <View
                      key={n.id}
                      style={[
                        styles.card,
                        !n.read && {
                          borderColor: colors.primary,
                          backgroundColor: colors.primarySoft,
                        },
                      ]}
                    >
                      <View style={styles.rowBetween}>
                        <View
                          style={{
                            flex: 1,
                            flexDirection: "row",
                            alignItems: "center",
                            gap: 8,
                          }}
                        >
                          {!n.read ? (
                            <View
                              style={{
                                width: 8,
                                height: 8,
                                borderRadius: 4,
                                backgroundColor: colors.primary,
                              }}
                            />
                          ) : null}
                          <Text style={styles.cardTitle}>{n.title}</Text>
                        </View>
                        <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
                          {!n.read ? (
                            <Pressable
                              onPress={() => void markNotificationRead(n.id)}
                              accessibilityRole="button"
                              accessibilityLabel={`Mark ${n.title} as read`}
                              style={{
                                minWidth: 44,
                                minHeight: 44,
                                alignItems: "center",
                                justifyContent: "center",
                              }}
                            >
                              <Text style={styles.linkText}>Mark read</Text>
                            </Pressable>
                          ) : null}
                          <Pressable
                            accessibilityRole="button"
                            accessibilityLabel={`Delete notification ${n.title}`}
                            style={{
                              minWidth: 44,
                              minHeight: 44,
                              alignItems: "center",
                              justifyContent: "center",
                            }}
                            onPress={() => {
                              void mobileApi
                                .deleteNotification(accessToken, n.id)
                                .then(loadNotifications)
                                .catch((err) =>
                                  Alert.alert(
                                    "Could not delete notification",
                                    getFriendlyErrorMessage(err),
                                  ),
                                );
                            }}
                          >
                            <Ionicons name="trash-outline" size={15} color={colors.danger} />
                          </Pressable>
                        </View>
                      </View>
                      <Text style={styles.cardSub}>{n.message}</Text>
                      {n.created_at ? (
                        <Text style={styles.subLabel}>{formatNotificationDate(n.created_at)}</Text>
                      ) : null}
                    </View>
                  ))
                )}
              </>
            )}

            {section === "settings" && (
              <>
                <View style={styles.card}>
                  <Text style={styles.cardTitle}>App Updates</Text>
                  <Text style={styles.cardSub}>
                    Channel: {Updates.channel || "local"} · Runtime:{" "}
                    {Updates.runtimeVersion || "dev"}
                  </Text>
                  <Pressable
                    onPress={handleCheckForUpdates}
                    disabled={checkingUpdate}
                    style={[styles.outlineBtn, checkingUpdate && { opacity: 0.6 }]}
                  >
                    <Text style={styles.outlineBtnText}>
                      {checkingUpdate ? "Checking…" : "Check for Updates"}
                    </Text>
                  </Pressable>
                </View>

                <View style={styles.card}>
                  <Text style={styles.cardTitle}>Appearance</Text>
                  <Text style={styles.cardSub}>Defaults to your phone&apos;s system theme.</Text>
                  <View style={styles.row}>
                    {(["system", "light", "dark"] as ThemeMode[]).map((opt) => (
                      <Pressable
                        key={opt}
                        onPress={() => {
                          setMode(opt);
                          toast.success(`Theme set to ${opt}.`);
                        }}
                        style={[styles.chip, mode === opt && styles.chipActive]}
                      >
                        <Text style={styles.chipText}>
                          {opt.charAt(0).toUpperCase() + opt.slice(1)}
                        </Text>
                      </Pressable>
                    ))}
                  </View>
                </View>

                <View style={styles.card}>
                  <Text style={styles.cardTitle}>Account Information</Text>
                  <Text style={styles.cardSub}>Email: {profile?.email || "Not available"}</Text>
                  <Text style={styles.cardSub}>
                    Role: {profile?.roles?.join(", ") || "student"}
                  </Text>
                </View>

                {!isTeacherOrAdmin && rateLimits ? (
                  <View style={styles.card}>
                    <View style={styles.rowBetween}>
                      <Text style={styles.cardTitle}>AI Usage & Daily Limits</Text>
                      <Text style={styles.cardSub}>Resets midnight EAT</Text>
                    </View>
                    {(
                      [
                        ["Tutor Messages", rateLimits.messages],
                        ["Quiz Generations", rateLimits.quizzes],
                        ["Note Uploads", rateLimits.notes],
                        ["Study Plans", rateLimits.planners],
                      ] as const
                    ).map(([label, bucket]) => {
                      const pct =
                        bucket.limit > 0
                          ? Math.min(100, Math.round((bucket.used / bucket.limit) * 100))
                          : 0;
                      const exhausted = bucket.remaining === 0;
                      return (
                        <View key={label} style={{ gap: 4 }}>
                          <View style={styles.rowBetween}>
                            <Text style={styles.subLabel}>{label}</Text>
                            <Text
                              style={[
                                styles.cardSub,
                                {
                                  fontWeight: "700",
                                  color: exhausted ? colors.danger : colors.text,
                                },
                              ]}
                            >
                              {bucket.used} / {bucket.limit} used ({bucket.remaining} left)
                            </Text>
                          </View>
                          <View
                            style={{
                              height: 6,
                              borderRadius: 999,
                              backgroundColor: colors.surfaceMuted,
                              overflow: "hidden",
                            }}
                          >
                            <View
                              style={{
                                width: `${pct}%`,
                                height: "100%",
                                borderRadius: 999,
                                backgroundColor: exhausted ? colors.danger : colors.primary,
                              }}
                            />
                          </View>
                        </View>
                      );
                    })}
                    {(rateLimits.messages.remaining === 0 ||
                      rateLimits.quizzes.remaining === 0 ||
                      rateLimits.notes.remaining === 0 ||
                      rateLimits.planners.remaining === 0) && (
                      <Pressable
                        onPress={() => setSection("billing")}
                        style={[styles.outlineBtn, { marginTop: 4 }]}
                      >
                        <Text style={styles.outlineBtnText}>Upgrade Plan for Higher Limits</Text>
                      </Pressable>
                    )}
                  </View>
                ) : null}

                <View style={styles.card}>
                  <Text style={styles.cardTitle}>
                    {isTeacherOrAdmin ? "Teacher Profile" : "Profile & Tutor Preferences"}
                  </Text>
                  <TextInput
                    value={displayName}
                    onChangeText={setDisplayName}
                    accessibilityLabel="Display name"
                    maxLength={120}
                    placeholder="Display name"
                    placeholderTextColor={colors.textMuted}
                    style={styles.input}
                  />
                  {!isTeacherOrAdmin && (
                    <>
                      <Text style={styles.subLabel}>Curriculum, Exam Board, or Programme</Text>
                      <TextInput
                        value={curriculum}
                        onChangeText={setCurriculum}
                        accessibilityLabel="Curriculum, exam board or programme"
                        placeholder="e.g. KCSE, CBC, IGCSE, BSc Computer Science..."
                        placeholderTextColor={colors.textMuted}
                        maxLength={120}
                        style={styles.input}
                      />
                      <Text style={styles.subLabel}>Class, Year, Level, or Module</Text>
                      <TextInput
                        value={gradeLevel}
                        onChangeText={setGradeLevel}
                        accessibilityLabel="Class, year, level or module"
                        placeholder="e.g. Form 4, Grade 8, Year 2, Module 3..."
                        placeholderTextColor={colors.textMuted}
                        maxLength={120}
                        style={styles.input}
                      />
                      <Text style={styles.subLabel}>Tutor Tone</Text>
                      <View style={styles.row}>
                        {["encouraging", "concise", "socratic"].map((tone) => (
                          <Pressable
                            key={tone}
                            accessibilityRole="button"
                            accessibilityState={{ selected: tutorTone === tone }}
                            onPress={() => setTutorTone(tone)}
                            style={[
                              styles.chip,
                              tutorTone === tone && styles.chipActive,
                              { minHeight: 44, justifyContent: "center" },
                            ]}
                          >
                            <Text style={styles.chipText}>{tone}</Text>
                          </Pressable>
                        ))}
                      </View>
                      <Text style={styles.subLabel}>Explanation Style</Text>
                      <View style={styles.row}>
                        {["step_by_step", "exam_focused", "conceptual"].map((st) => (
                          <Pressable
                            key={st}
                            accessibilityRole="button"
                            accessibilityState={{ selected: tutorStyle === st }}
                            onPress={() => setTutorStyle(st)}
                            style={[
                              styles.chip,
                              tutorStyle === st && styles.chipActive,
                              { minHeight: 44, justifyContent: "center" },
                            ]}
                          >
                            <Text style={styles.chipText}>{st.replace(/_/g, " ")}</Text>
                          </Pressable>
                        ))}
                      </View>
                      <Text style={styles.subLabel}>Depth</Text>
                      <View style={styles.row}>
                        {["brief", "balanced", "deep"].map((dp) => (
                          <Pressable
                            key={dp}
                            accessibilityRole="button"
                            accessibilityState={{ selected: tutorDepth === dp }}
                            onPress={() => setTutorDepth(dp)}
                            style={[
                              styles.chip,
                              tutorDepth === dp && styles.chipActive,
                              { minHeight: 44, justifyContent: "center" },
                            ]}
                          >
                            <Text style={styles.chipText}>{dp}</Text>
                          </Pressable>
                        ))}
                      </View>
                      <View style={styles.switchRow}>
                        <Text style={styles.cardSub}>Render Math & Chemistry</Text>
                        <Switch
                          value={latexAutoRender}
                          onValueChange={setLatexAutoRender}
                          trackColor={{ true: colors.primary }}
                        />
                      </View>
                      <View style={styles.switchRow}>
                        <Text style={styles.cardSub}>Code & SymPy Verification</Text>
                        <Switch
                          value={codeExecutionEnabled}
                          onValueChange={setCodeExecutionEnabled}
                          trackColor={{ true: colors.primary }}
                        />
                      </View>
                    </>
                  )}
                  <Pressable
                    onPress={handleSaveSettings}
                    disabled={savingSettings}
                    style={styles.primaryBtn}
                  >
                    <Text style={styles.primaryBtnText}>
                      {savingSettings
                        ? "Saving…"
                        : isTeacherOrAdmin
                          ? "Save Profile"
                          : "Save Preferences"}
                    </Text>
                  </Pressable>
                </View>

                <View style={styles.card}>
                  <Text style={styles.cardTitle}>Data & Privacy</Text>
                  <Pressable onPress={handleExportData} style={styles.outlineBtn}>
                    <Text style={styles.outlineBtnText}>Export My Data</Text>
                  </Pressable>
                  {!isTeacherOrAdmin && (
                    <Pressable
                      onPress={() =>
                        Alert.alert("Clear Chat History", "Delete all AI study conversations?", [
                          { text: "Cancel", style: "cancel" },
                          {
                            text: "Clear",
                            style: "destructive",
                            onPress: () => mobileApi.clearChatHistory(accessToken),
                          },
                        ])
                      }
                      style={styles.dangerBtn}
                    >
                      <Text style={styles.dangerBtnText}>Clear Chat History</Text>
                    </Pressable>
                  )}
                  <Pressable
                    onPress={() =>
                      Alert.alert(
                        "Delete Account",
                        "Deactivate your account and delete personal learning data? Financial and security records may be retained where required.",
                        [
                          { text: "Cancel", style: "cancel" },
                          {
                            text: "Request Deletion",
                            style: "destructive",
                            onPress: async () => {
                              try {
                                await mobileApi.requestAccountDeletion(accessToken);
                                setDeleteOtp("");
                                setDeleteOtpOpen(true);
                                toast.info(
                                  "Enter the 6-digit code sent to your registered email address.",
                                );
                              } catch (err) {
                                Alert.alert("Error", getFriendlyErrorMessage(err));
                              }
                            },
                          },
                        ],
                      )
                    }
                    style={styles.dangerBtn}
                  >
                    <Text style={styles.dangerBtnText}>Request Account Deletion</Text>
                  </Pressable>
                </View>
              </>
            )}

            {section === "teacher" && isTeacherOrAdmin && (
              <>
                <View style={styles.statsRow}>
                  <View style={styles.miniStat}>
                    <Text style={styles.bigValue}>{pendingCount}</Text>
                    <Text style={styles.cardSub}>Pending</Text>
                  </View>
                  <View style={styles.miniStat}>
                    <Text style={styles.bigValue}>{inReviewCount}</Text>
                    <Text style={styles.cardSub}>In Review</Text>
                  </View>
                  <View style={styles.miniStat}>
                    <Text style={styles.bigValue}>{resolvedCount}</Text>
                    <Text style={styles.cardSub}>Resolved</Text>
                  </View>
                </View>

                <View style={styles.row}>
                  {(["all", "pending", "in_review", "resolved"] as const).map((f) => (
                    <Pressable
                      key={f}
                      onPress={() => setEscalationFilter(f)}
                      style={[styles.chip, escalationFilter === f && styles.chipActive]}
                    >
                      <Text style={styles.chipText}>{f.replace(/_/g, " ")}</Text>
                    </Pressable>
                  ))}
                </View>

                {escalations.length === 0 ? (
                  <Text style={styles.emptyText}>No student escalations in this queue.</Text>
                ) : (
                  escalations.map((esc) => (
                    <View key={esc.id} style={styles.card}>
                      <View style={styles.rowBetween}>
                        <View style={{ flex: 1 }}>
                          <Text style={styles.cardTitle}>
                            {esc.student_display_name || "Student"} ·{" "}
                            {esc.status.replace(/_/g, " ")}
                          </Text>
                        </View>
                        <Pressable
                          onPress={async () => {
                            try {
                              if (esc.status === "pending") {
                                await mobileApi.reviewTeacherEscalation(accessToken, esc.id, {
                                  status: "in_review",
                                });
                                await loadTeacherQueue();
                              }
                              const msgs = await mobileApi.listTeacherEscalationMessages(
                                accessToken,
                                esc.id,
                                100,
                                0,
                              );
                              setThreadPreview(
                                (msgs.messages || []).map((m) => ({
                                  role: String(m.role || "assistant"),
                                  content: String(m.content || ""),
                                })),
                              );
                            } catch (err) {
                              Alert.alert("Error", getFriendlyErrorMessage(err));
                            }
                          }}
                        >
                          <Text style={styles.linkText}>
                            {esc.status === "pending" ? "Claim & Inspect" : "Inspect Chat"}
                          </Text>
                        </Pressable>
                      </View>
                      {esc.reason ? <Text style={styles.cardSub}>{esc.reason}</Text> : null}
                      {esc.status === "in_review" ? (
                        <TextInput
                          value={resolutionNotes[esc.id] || ""}
                          onChangeText={(txt) =>
                            setResolutionNotes((p) => ({ ...p, [esc.id]: txt }))
                          }
                          placeholder="Write teacher guidance..."
                          placeholderTextColor={colors.textMuted}
                          style={styles.input}
                        />
                      ) : null}
                      <View style={styles.row}>
                        {esc.status === "pending" ? (
                          <Pressable
                            onPress={() =>
                              mobileApi
                                .reviewTeacherEscalation(accessToken, esc.id, {
                                  status: "in_review",
                                })
                                .then(async () => {
                                  await loadTeacherQueue();
                                  toast.success("Escalation claimed.");
                                })
                                .catch((e) => Alert.alert("Error", getFriendlyErrorMessage(e)))
                            }
                            style={[styles.outlineBtn, { flex: 1 }]}
                          >
                            <Text style={styles.outlineBtnText}>Claim</Text>
                          </Pressable>
                        ) : null}
                        {esc.status === "in_review" ? (
                          <>
                            <Pressable
                              disabled={!(resolutionNotes[esc.id] || "").trim()}
                              onPress={() =>
                                mobileApi
                                  .reviewTeacherEscalation(accessToken, esc.id, {
                                    status: "resolved",
                                    resolution_note: (resolutionNotes[esc.id] || "").trim(),
                                  })
                                  .then(async () => {
                                    await loadTeacherQueue();
                                    toast.success("Escalation resolved.");
                                  })
                                  .catch((e) => Alert.alert("Error", getFriendlyErrorMessage(e)))
                              }
                              style={[styles.primaryBtn, { flex: 1 }]}
                            >
                              <Text style={styles.primaryBtnText}>Resolve</Text>
                            </Pressable>
                            <Pressable
                              onPress={() =>
                                mobileApi
                                  .reviewTeacherEscalation(accessToken, esc.id, {
                                    status: "closed",
                                  })
                                  .then(async () => {
                                    await loadTeacherQueue();
                                    toast.success("Escalation closed.");
                                  })
                                  .catch((e) => Alert.alert("Error", getFriendlyErrorMessage(e)))
                              }
                              style={styles.outlineBtn}
                            >
                              <Text style={styles.outlineBtnText}>Close</Text>
                            </Pressable>
                          </>
                        ) : null}
                      </View>
                    </View>
                  ))
                )}
              </>
            )}

            {section === "studentEscalations" && !isTeacherOrAdmin && (
              <>
                <View style={styles.card}>
                  <Text style={styles.cardTitle}>Request Teacher Review</Text>
                  <Text style={styles.cardSub}>
                    Select a study conversation and send it to a verified teacher for guidance.
                  </Text>
                  {submittedEscalationMsg ? (
                    <Text style={styles.infoBanner}>{submittedEscalationMsg}</Text>
                  ) : null}
                  <Text style={styles.subLabel}>Study Conversation</Text>
                  <View style={styles.row}>
                    {studentThreads.slice(0, 6).map((t) => (
                      <Pressable
                        key={t.id}
                        onPress={() => setSelectedStudentThreadId(t.id)}
                        style={[styles.chip, selectedStudentThreadId === t.id && styles.chipActive]}
                      >
                        <Text style={styles.chipText} numberOfLines={1}>
                          {t.title || "Study Session"}
                        </Text>
                      </Pressable>
                    ))}
                  </View>
                  <TextInput
                    value={studentTeacherEmail}
                    onChangeText={setStudentTeacherEmail}
                    placeholder="Teacher email (optional)"
                    placeholderTextColor={colors.textMuted}
                    autoCapitalize="none"
                    style={styles.input}
                  />
                  <TextInput
                    value={studentReason}
                    onChangeText={setStudentReason}
                    placeholder="Where did you get stuck?"
                    placeholderTextColor={colors.textMuted}
                    multiline
                    style={[styles.input, { minHeight: 80 }]}
                  />
                  <Pressable
                    onPress={async () => {
                      if (!selectedStudentThreadId) return;
                      setSubmittingEscalation(true);
                      setSubmittedEscalationMsg(null);
                      try {
                        let reviewerId: string | undefined;
                        if (studentTeacherEmail.trim()) {
                          const teacher = await mobileApi.lookupTeacher(
                            accessToken,
                            studentTeacherEmail.trim(),
                          );
                          reviewerId = teacher.id;
                        }
                        await mobileApi.escalateThread(accessToken, selectedStudentThreadId, {
                          reviewer_id: reviewerId,
                          reason: studentReason.trim() || undefined,
                        });
                        setStudentReason("");
                        setStudentTeacherEmail("");
                        setSubmittedEscalationMsg(
                          "Your conversation has been sent to the teacher queue.",
                        );
                        toast.success("Sent for teacher review.");
                      } catch (err) {
                        Alert.alert("Error", getFriendlyErrorMessage(err));
                      } finally {
                        setSubmittingEscalation(false);
                      }
                    }}
                    disabled={submittingEscalation || !selectedStudentThreadId}
                    style={styles.primaryBtn}
                  >
                    <Text style={styles.primaryBtnText}>
                      {submittingEscalation ? "Submitting…" : "Submit for Teacher Review"}
                    </Text>
                  </Pressable>
                </View>
                <View style={styles.card}>
                  <Text style={styles.cardTitle}>Your Review Requests</Text>
                  {studentEscalations.length === 0 ? (
                    <Text style={styles.cardSub}>No review requests submitted yet.</Text>
                  ) : (
                    studentEscalations.map((esc, index) => (
                      <View
                        key={esc.id}
                        style={{
                          paddingVertical: 10,
                          borderTopWidth: index === 0 ? 0 : StyleSheet.hairlineWidth,
                          borderTopColor: colors.border,
                        }}
                      >
                        <Text style={styles.cardTitle}>
                          Status: {esc.status.replaceAll("_", " ")}
                          {esc.reviewer_display_name ? ` · ${esc.reviewer_display_name}` : ""}
                        </Text>
                        <Text style={styles.cardSub}>
                          {esc.reason || "Requested teacher verification"}
                        </Text>
                        {esc.created_at ? (
                          <Text style={styles.subLabel}>
                            {new Date(esc.created_at).toLocaleDateString()}
                          </Text>
                        ) : null}
                      </View>
                    ))
                  )}
                </View>
              </>
            )}

            {section === "support" && (
              <View style={styles.card}>
                <Text style={styles.cardTitle}>Contact GilaniAI Support</Text>
                <TextInput
                  value={contactEmail}
                  onChangeText={setContactEmail}
                  placeholder="Email for reply"
                  placeholderTextColor={colors.textMuted}
                  keyboardType="email-address"
                  autoCapitalize="none"
                  autoComplete="email"
                  style={styles.input}
                />
                <TextInput
                  value={contactSubject}
                  onChangeText={setContactSubject}
                  placeholder="Subject"
                  placeholderTextColor={colors.textMuted}
                  style={styles.input}
                />
                <TextInput
                  value={contactMessage}
                  onChangeText={setContactMessage}
                  placeholder="How can we help?"
                  placeholderTextColor={colors.textMuted}
                  multiline
                  style={[styles.input, { minHeight: 90 }]}
                />
                <Pressable
                  onPress={handleSendSupport}
                  disabled={sendingSupport}
                  style={styles.primaryBtn}
                >
                  <Text style={styles.primaryBtnText}>
                    {sendingSupport ? "Sending…" : "Send Message"}
                  </Text>
                </Pressable>
                <Pressable
                  onPress={() => WebBrowser.openBrowserAsync(SITE_LINKS.faq)}
                  style={styles.outlineBtn}
                >
                  <Text style={styles.outlineBtnText}>Browse FAQ & Help Center</Text>
                </Pressable>
              </View>
            )}
          </ScrollView>
        </KeyboardAvoidingView>

        <Modal
          visible={deleteOtpOpen}
          transparent
          animationType="fade"
          onRequestClose={() => setDeleteOtpOpen(false)}
        >
          <View style={styles.modalOverlay}>
            <View style={styles.modalCard}>
              <Text style={styles.cardTitle}>Confirm Account Deletion</Text>
              <Text style={styles.cardSub}>
                Enter the 6-digit code sent to your email. Your account will be disabled
                immediately, then secure data removal will finish in the background. You will be
                signed out after confirmation.
              </Text>
              <TextInput
                value={deleteOtp}
                onChangeText={setDeleteOtp}
                placeholder="6-digit OTP"
                placeholderTextColor={colors.textMuted}
                keyboardType="number-pad"
                maxLength={8}
                style={styles.input}
              />
              <View style={styles.row}>
                <Pressable
                  onPress={() => setDeleteOtpOpen(false)}
                  style={[styles.outlineBtn, { flex: 1 }]}
                >
                  <Text style={styles.outlineBtnText}>Cancel</Text>
                </Pressable>
                <Pressable
                  disabled={confirmingDelete || !deleteOtp.trim()}
                  onPress={async () => {
                    setConfirmingDelete(true);
                    try {
                      const result = await mobileApi.confirmAccountDeletion(
                        accessToken,
                        deleteOtp.trim(),
                      );
                      setDeleteOtpOpen(false);
                      if (result.status_token) {
                        setDeletionStatusToken(result.status_token);
                        setDeletionStatus({
                          status: "pending",
                          stage: "queued",
                          attempts: 0,
                        });
                        toast.success("Deletion confirmed. You can track secure removal below.");
                      } else {
                        toast.success("Account deletion completed.");
                        onSignOut();
                      }
                    } catch (err) {
                      Alert.alert("Deletion failed", getFriendlyErrorMessage(err));
                    } finally {
                      setConfirmingDelete(false);
                    }
                  }}
                  style={[styles.dangerBtn, { flex: 1 }]}
                >
                  <Text style={styles.dangerBtnText}>
                    {confirmingDelete ? "Confirming…" : "Confirm Deletion"}
                  </Text>
                </Pressable>
              </View>
            </View>
          </View>
        </Modal>

        <Modal
          visible={Boolean(deletionStatusToken)}
          transparent
          animationType="fade"
          onRequestClose={() => {
            setDeletionStatusToken(null);
            onSignOut();
          }}
        >
          <View style={styles.modalOverlay}>
            <View style={styles.modalCard}>
              <Text style={styles.cardTitle}>Account deletion progress</Text>
              <Text style={styles.cardSub}>
                Your account is disabled. Secure removal continues in the background.
              </Text>
              <Text style={styles.cardSub}>You can sign out while it retries.</Text>
              {deletionStatus ? (
                <>
                  <Text style={styles.cardTitle}>
                    {deletionStatus.status === "processed" ? "Completed" : "In progress"}
                  </Text>
                  <Text style={styles.cardSub}>
                    Stage: {deletionStatus.stage || "Queued"} · Attempts: {deletionStatus.attempts}
                  </Text>
                  {deletionStatus.last_error_category ? (
                    <Text style={styles.cardSub}>
                      Last retry category: {deletionStatus.last_error_category}
                    </Text>
                  ) : null}
                </>
              ) : null}
              <View style={styles.row}>
                <Pressable
                  onPress={async () => {
                    if (!deletionStatusToken) return;
                    setCheckingDeletionStatus(true);
                    try {
                      const status = await mobileApi.getAccountDeletionStatus(deletionStatusToken);
                      setDeletionStatus(status);
                    } catch (err) {
                      Alert.alert("Status unavailable", getFriendlyErrorMessage(err));
                    } finally {
                      setCheckingDeletionStatus(false);
                    }
                  }}
                  disabled={checkingDeletionStatus}
                  style={[styles.outlineBtn, { flex: 1 }]}
                >
                  <Text style={styles.outlineBtnText}>
                    {checkingDeletionStatus ? "Checking…" : "Refresh status"}
                  </Text>
                </Pressable>
                <Pressable
                  onPress={() => {
                    setDeletionStatusToken(null);
                    onSignOut();
                  }}
                  style={[styles.dangerBtn, { flex: 1 }]}
                >
                  <Text style={styles.dangerBtnText}>Sign out</Text>
                </Pressable>
              </View>
              {deletionStatus?.status === "processed" ? (
                <Text style={styles.cardSub}>The deletion job has completed successfully.</Text>
              ) : null}
            </View>
          </View>
        </Modal>

        <Modal
          visible={Boolean(threadPreview)}
          animationType="slide"
          onRequestClose={() => setThreadPreview(null)}
        >
          <View style={styles.modalWrap}>
            <View style={styles.rowBetween}>
              <Text style={styles.cardTitle}>Conversation Transcript</Text>
              <Pressable onPress={() => setThreadPreview(null)}>
                <Ionicons name="close" size={24} color={colors.text} />
              </Pressable>
            </View>
            <ScrollView contentContainerStyle={{ gap: 10, paddingVertical: 12 }}>
              {(threadPreview || []).map((m, idx) => (
                <View key={idx} style={styles.card}>
                  <Text style={styles.subLabel}>{m.role.toUpperCase()}</Text>
                  <RichMessageText content={m.content} />
                </View>
              ))}
            </ScrollView>
          </View>
        </Modal>
      </View>
    );
  }

  return (
    <ScrollView style={styles.root} contentContainerStyle={styles.content}>
      <View style={styles.profileCard} accessibilityRole="summary">
        <Text style={styles.subLabel}>YOUR ACCOUNT</Text>
        <Text style={styles.profileName}>
          {profile?.display_name || (isTeacherOrAdmin ? "GilaniAI Teacher" : "GilaniAI Learner")}
        </Text>
        <Text style={styles.profileEmail}>{profile?.email || ""}</Text>
        <Text style={styles.subLabel}>
          {profile?.roles?.map((role) => role.replace(/_/g, " ")).join(" · ") || "Learner account"}
        </Text>
      </View>

      {[
        ...(!isTeacherOrAdmin
          ? [
              { key: "billing", icon: "card-outline", label: "Billing & M-Pesa" },
              {
                key: "studentEscalations",
                icon: "school-outline",
                label: "Ask a Teacher",
              },
              {
                key: "studentTeachers",
                icon: "people-outline",
                label: "My Teachers",
              },
              {
                key: "studentSchool",
                icon: "school-outline",
                label: "My School",
              },
              {
                key: "teacherApplication",
                icon: "school",
                label: "Become a Teacher",
              },
            ]
          : []),
        {
          key: "notifications",
          icon: "notifications-outline",
          label: "Notifications",
        },
        {
          key: "settings",
          icon: "settings-outline",
          label: "Profile & Settings",
        },
        ...(isTeacherOrAdmin
          ? [
              ...(profile?.roles?.includes("teacher")
                ? [
                    {
                      key: "teacherApplication",
                      icon: "school",
                      label: "Teacher Affiliation",
                    },
                    {
                      key: "teacherAssignments",
                      icon: "people-outline",
                      label: "My Learners",
                    },
                  ]
                : []),
              {
                key: "teacher",
                icon: "school-outline",
                label: "Teacher Dashboard & Queue",
              },
            ]
          : []),
        {
          key: "support",
          icon: "help-circle-outline",
          label: "Contact Support",
        },
      ].map((item) => (
        <Pressable
          key={item.key}
          onPress={() => setSection(item.key as MoreSection)}
          accessibilityRole="button"
          accessibilityLabel={item.label}
          style={[styles.menuItem, { minHeight: 52 }]}
        >
          <Ionicons
            name={item.icon as keyof typeof Ionicons.glyphMap}
            size={20}
            color={colors.primary}
          />
          <Text style={styles.menuLabel}>{item.label}</Text>
          <Ionicons name="chevron-forward" size={16} color={colors.textMuted} />
        </Pressable>
      ))}

      <Text style={styles.groupTitle}>GilaniAI Website</Text>
      {[
        { label: "GilaniAI Home", url: SITE_LINKS.home },
        { label: "Pricing & Plans", url: SITE_LINKS.pricing },
        { label: "FAQ & Help Center", url: SITE_LINKS.faq },
        { label: "Terms of Service", url: SITE_LINKS.terms },
        { label: "Privacy Policy", url: SITE_LINKS.privacy },
      ].map((link) => (
        <Pressable
          key={link.url}
          onPress={() => WebBrowser.openBrowserAsync(link.url)}
          accessibilityRole="link"
          accessibilityLabel={link.label}
          style={[styles.menuItem, { minHeight: 52 }]}
        >
          <Ionicons name="globe-outline" size={18} color={colors.textSecondary} />
          <Text style={styles.menuLabel}>{link.label}</Text>
          <Ionicons name="open-outline" size={15} color={colors.textMuted} />
        </Pressable>
      ))}

      <Pressable onPress={onSignOut} style={styles.signOutBtn}>
        <Text style={styles.signOutText}>Sign Out</Text>
      </Pressable>
    </ScrollView>
  );
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    root: { flex: 1, backgroundColor: colors.bg },
    content: { padding: 16, gap: 10, paddingBottom: 32 },
    backBar: {
      flexDirection: "row",
      alignItems: "center",
      gap: 8,
      paddingHorizontal: 16,
      paddingVertical: 12,
      backgroundColor: colors.surface,
      borderBottomWidth: 1,
      borderBottomColor: colors.border,
    },
    backText: { fontSize: 14, fontWeight: "700", color: colors.primary },
    profileCard: {
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 16,
      padding: 16,
      marginBottom: 4,
    },
    profileName: { fontSize: 17, fontWeight: "800", color: colors.text },
    profileEmail: { fontSize: 12, color: colors.textMuted, marginTop: 2 },
    menuItem: {
      flexDirection: "row",
      alignItems: "center",
      gap: 12,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 14,
      padding: 14,
    },
    menuLabel: { flex: 1, fontSize: 14, fontWeight: "600", color: colors.text },
    groupTitle: {
      fontSize: 12,
      fontWeight: "700",
      color: colors.textMuted,
      marginTop: 10,
      marginBottom: 2,
    },
    signOutBtn: {
      marginTop: 12,
      backgroundColor: colors.dangerSoft,
      borderRadius: 12,
      paddingVertical: 14,
      alignItems: "center",
    },
    signOutText: { fontSize: 14, fontWeight: "700", color: colors.danger },
    card: {
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 14,
      padding: 14,
      gap: 10,
    },
    cardTitle: { fontSize: 14, fontWeight: "700", color: colors.text },
    cardSub: { fontSize: 13, color: colors.textSecondary },
    subLabel: { fontSize: 11, fontWeight: "700", color: colors.textMuted },
    bigValue: { fontSize: 22, fontWeight: "800", color: colors.primary },
    statsRow: { flexDirection: "row", gap: 10 },
    miniStat: {
      flex: 1,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 12,
      padding: 10,
      alignItems: "center",
    },
    row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
    rowBetween: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
    },
    switchRow: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
    },
    linkText: { fontSize: 13, fontWeight: "700", color: colors.primary },
    chip: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      backgroundColor: colors.surface,
      borderRadius: 999,
      paddingHorizontal: 12,
      paddingVertical: 6,
    },
    chipActive: {
      backgroundColor: colors.primarySoft,
      borderColor: colors.primary,
    },
    chipText: { fontSize: 12, fontWeight: "600", color: colors.text },
    input: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      backgroundColor: colors.bg,
      borderRadius: 10,
      paddingHorizontal: 12,
      paddingVertical: 10,
      fontSize: 14,
      color: colors.text,
    },
    primaryBtn: {
      backgroundColor: colors.primary,
      borderRadius: 12,
      paddingVertical: 12,
      alignItems: "center",
    },
    primaryBtnText: { color: colors.white, fontSize: 14, fontWeight: "700" },
    outlineBtn: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      borderRadius: 12,
      paddingVertical: 12,
      alignItems: "center",
    },
    outlineBtnText: { fontSize: 13, fontWeight: "700", color: colors.text },
    dangerBtn: {
      backgroundColor: colors.dangerSoft,
      borderRadius: 12,
      paddingVertical: 12,
      alignItems: "center",
    },
    dangerBtnText: { color: colors.danger, fontSize: 13, fontWeight: "700" },
    infoBanner: {
      backgroundColor: colors.primarySoft,
      color: colors.primaryDark,
      fontSize: 13,
      padding: 10,
      borderRadius: 10,
    },
    emptyText: {
      textAlign: "center",
      fontSize: 13,
      color: colors.textMuted,
      marginTop: 24,
    },
    modalWrap: {
      flex: 1,
      backgroundColor: colors.bg,
      padding: 16,
      paddingTop: 48,
    },
    modalOverlay: {
      flex: 1,
      backgroundColor: "rgba(0,0,0,0.5)",
      justifyContent: "center",
      padding: 20,
    },
    modalCard: {
      backgroundColor: colors.surface,
      borderRadius: 16,
      padding: 18,
      gap: 12,
      borderWidth: 1,
      borderColor: colors.border,
    },
  });
