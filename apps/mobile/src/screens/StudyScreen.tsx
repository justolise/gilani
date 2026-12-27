import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  BackHandler,
  Modal,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import * as DocumentPicker from "expo-document-picker";
import * as WebBrowser from "expo-web-browser";
import { KeyboardAvoidingView } from "react-native-keyboard-controller";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import {
  LearningResourceItem,
  mobileApi,
  NoteItem,
  QuizAnswerFeedback,
  QuizProgressResponse,
  QuizResponse,
  RateLimitStatusResponse,
  RevisionScheduleItem,
  StudyPlanResponse,
} from "../api/client";
import { RichMessageText } from "../components/RichMessageText";
import { SkeletonCard } from "../components/SkeletonLoader";
import { useToast } from "../context/ToastContext";
import { getFriendlyErrorMessage } from "../lib/errors";
import { useResponsiveLayout } from "../lib/responsive";
import { NOTES_PICKER_MIME_TYPES, resolveUploadMimeType } from "../lib/uploads";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

export type StudySubTab = "notes" | "quizzes" | "planner" | "library";

interface StudyScreenProps {
  accessToken: string;
  initialSubTab?: StudySubTab;
  isActive?: boolean;
  onAskTutor: (prompt: string) => void;
}

const LIBRARY_CURRICULA = ["All", "KNEC KCSE", "CBC", "IGCSE", "University", "KASNEB"];

function createQuizAttemptId(): string {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (character) => {
    const random = Math.floor(Math.random() * 16);
    const value = character === "x" ? random : (random & 0x3) | 0x8;
    return value.toString(16);
  });
}

function formatQuizScore(scorePercent: number, total: number): string {
  const safePercent = Math.max(0, Math.min(100, Math.round(scorePercent)));
  if (total > 0) {
    const correct = Math.round((safePercent / 100) * total);
    return `${correct}/${total} (${safePercent}%)`;
  }
  return `${safePercent}%`;
}

export function StudyScreen({
  accessToken,
  initialSubTab = "notes",
  isActive = true,
  onAskTutor,
}: StudyScreenProps) {
  const { colors } = useTheme();
  const toast = useToast();
  const { isTablet, maxContentWidth } = useResponsiveLayout();
  const styles = useMemo(
    () => createStyles(colors, isTablet, maxContentWidth),
    [colors, isTablet, maxContentWidth],
  );

  const [subTab, setSubTab] = useState<StudySubTab>(initialSubTab);

  // Notes state
  const [notes, setNotes] = useState<NoteItem[]>([]);
  const [noteQuery, setNoteQuery] = useState("");
  const [debouncedNoteQuery, setDebouncedNoteQuery] = useState("");
  const [noteFilter, setNoteFilter] = useState<"all" | "ready" | "processing" | "failed">("all");
  const [notesTotal, setNotesTotal] = useState(0);
  const [notesError, setNotesError] = useState<string | null>(null);
  const [selectedNote, setSelectedNote] = useState<NoteItem | null>(null);
  const [notesLoading, setNotesLoading] = useState(false);
  const noteRequestIdRef = useRef(0);
  const [uploadingNote, setUploadingNote] = useState(false);
  const [retryingNoteId, setRetryingNoteId] = useState<string | null>(null);
  const [noteUploadProgress, setNoteUploadProgress] = useState(0);
  const [rateLimits, setRateLimits] = useState<RateLimitStatusResponse | null>(null);
  const [rateLimitStatusUnavailable, setRateLimitStatusUnavailable] = useState(false);

  // Quizzes state
  const [quizzes, setQuizzes] = useState<QuizResponse[]>([]);
  const [quizProgress, setQuizProgress] = useState<QuizProgressResponse | null>(null);
  const [quizQuota, setQuizQuota] = useState<{
    used: number;
    max: number;
    maxQuestions: number;
  } | null>(null);
  const quizLimitReached =
    rateLimits?.quizzes.remaining === 0 || Boolean(quizQuota && quizQuota.used >= quizQuota.max);
  const [quizTopic, setQuizTopic] = useState("");
  const [quizDifficulty, setQuizDifficulty] = useState("medium");
  const [quizCount, setQuizCount] = useState(5);
  const [generatingQuiz, setGeneratingQuiz] = useState(false);
  const [submittingQuiz, setSubmittingQuiz] = useState(false);
  const [activeQuiz, setActiveQuiz] = useState<QuizResponse | null>(null);
  const [quizAttemptId, setQuizAttemptId] = useState(createQuizAttemptId);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [feedback, setFeedback] = useState<Record<string, QuizAnswerFeedback>>({});
  const [checkingAnswers, setCheckingAnswers] = useState<Record<string, boolean>>({});
  const checkingAnswersRef = useRef(new Set<string>());
  const [sectionError, setSectionError] = useState<string | null>(null);
  const [sectionLoading, setSectionLoading] = useState(false);
  const [quizResult, setQuizResult] = useState<{
    score: number;
    total: number;
    answers: Record<string, unknown>;
    attempt_number: number;
    max_attempts: number;
  } | null>(null);

  // Planner state
  const [plans, setPlans] = useState<StudyPlanResponse[]>([]);
  const [revisions, setRevisions] = useState<RevisionScheduleItem[]>([]);
  const [planGoal, setPlanGoal] = useState("");
  const [planSubjects, setPlanSubjects] = useState("");
  const [examDate, setExamDate] = useState("");
  const [dailyHours, setDailyHours] = useState(2);
  const [plannerFilter, setPlannerFilter] = useState<
    "all" | "today" | "upcoming" | "overdue" | "completed"
  >("all");
  const [generatingPlan, setGeneratingPlan] = useState(false);
  const [updatingPlanItems, setUpdatingPlanItems] = useState<Record<string, boolean>>({});
  const updatingPlanItemsRef = useRef(new Set<string>());

  // Library state
  const [resources, setResources] = useState<LearningResourceItem[]>([]);
  const [resourceQuery, setResourceQuery] = useState("");
  const [debouncedResourceQuery, setDebouncedResourceQuery] = useState("");
  const [resourceCurriculum, setResourceCurriculum] = useState("All");

  useEffect(() => {
    setSubTab(initialSubTab);
  }, [initialSubTab]);

  const refreshRateLimits = useCallback(async () => {
    try {
      setRateLimits(await mobileApi.getRateLimits(accessToken));
      setRateLimitStatusUnavailable(false);
    } catch {
      setRateLimitStatusUnavailable(true);
    }
  }, [accessToken]);

  useEffect(() => {
    if (isActive) {
      void refreshRateLimits();
    }
  }, [isActive, refreshRateLimits, subTab]);

  useEffect(() => {
    if (!isActive) return;
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      if (selectedNote) {
        setSelectedNote(null);
        return true;
      }
      if (subTab === "quizzes" && activeQuiz) {
        setActiveQuiz(null);
        return true;
      }
      return false;
    });
    return () => sub.remove();
  }, [isActive, selectedNote, subTab, activeQuiz]);

  const loadNotes = useCallback(
    async (offset = 0, append = false) => {
      const requestId = ++noteRequestIdRef.current;
      setNotesLoading(true);
      setNotesError(null);
      setSectionError(null);
      try {
        const res = await mobileApi.listNotes(
          accessToken,
          debouncedNoteQuery,
          50,
          offset,
          noteFilter === "all" ? undefined : noteFilter,
        );
        if (requestId === noteRequestIdRef.current) {
          setNotes((prev) => {
            if (!append) return res.items || [];
            const seen = new Set(prev.map((note) => note.id));
            return [...prev, ...(res.items || []).filter((note) => !seen.has(note.id))];
          });
          setNotesTotal(res.total ?? (res.items || []).length);
        }
      } catch (err) {
        if (requestId === noteRequestIdRef.current) {
          setNotesError(getFriendlyErrorMessage(err, "Could not load your study notes."));
        }
      } finally {
        if (requestId === noteRequestIdRef.current) setNotesLoading(false);
      }
    },
    [accessToken, debouncedNoteQuery, noteFilter],
  );

  const loadQuizzes = useCallback(async () => {
    setSectionLoading(true);
    setSectionError(null);
    try {
      const [listRes, optRes, progRes] = await Promise.allSettled([
        mobileApi.listQuizzes(accessToken),
        mobileApi.getQuizOptions(accessToken),
        mobileApi.getQuizProgress(accessToken),
      ]);
      if (listRes.status === "fulfilled") setQuizzes(listRes.value.quizzes || []);
      if (optRes.status === "fulfilled") {
        if (optRes.value.usage_available === false) {
          setRateLimitStatusUnavailable(true);
        } else {
          setQuizQuota({
            used: optRes.value.quizzes_used_today,
            max: optRes.value.quizzes_max_today,
            maxQuestions: optRes.value.max_questions,
          });
        }
      }
      if (progRes.status === "fulfilled") setQuizProgress(progRes.value);
      const failed = [listRes, optRes, progRes].find((result) => result.status === "rejected");
      if (failed?.status === "rejected") {
        setSectionError(
          getFriendlyErrorMessage(failed.reason, "Some quiz information could not load."),
        );
      }
    } finally {
      setSectionLoading(false);
    }
  }, [accessToken]);

  const loadPlanner = useCallback(async () => {
    setSectionLoading(true);
    setSectionError(null);
    try {
      const [p, r] = await Promise.allSettled([
        mobileApi.listStudyPlans(accessToken),
        mobileApi.getRevisionSchedule(accessToken),
      ]);
      if (p.status === "fulfilled") setPlans(p.value.plans || []);
      if (r.status === "fulfilled") setRevisions(r.value.items || []);
      const failed = [p, r].find((result) => result.status === "rejected");
      if (failed?.status === "rejected") {
        setSectionError(
          getFriendlyErrorMessage(failed.reason, "Some planner information could not load."),
        );
      }
    } finally {
      setSectionLoading(false);
    }
  }, [accessToken]);

  const loadResources = useCallback(
    async (query?: string, curriculum?: string) => {
      setSectionLoading(true);
      setSectionError(null);
      try {
        const res = await mobileApi.listResources(accessToken, query, curriculum);
        setResources(res.items || []);
      } catch (err) {
        setSectionError(getFriendlyErrorMessage(err, "Could not load learning resources."));
      } finally {
        setSectionLoading(false);
      }
    },
    [accessToken],
  );

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedNoteQuery(noteQuery.trim()), 350);
    return () => clearTimeout(timer);
  }, [noteQuery]);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedResourceQuery(resourceQuery.trim()), 350);
    return () => clearTimeout(timer);
  }, [resourceQuery]);

  useEffect(() => {
    if (subTab === "notes") void loadNotes();
    else if (subTab === "quizzes") void loadQuizzes();
    else if (subTab === "planner") void loadPlanner();
    else if (subTab === "library") {
      void loadResources(debouncedResourceQuery, resourceCurriculum);
    }
  }, [
    subTab,
    loadNotes,
    loadQuizzes,
    loadPlanner,
    loadResources,
    debouncedResourceQuery,
    resourceCurriculum,
  ]);

  useEffect(() => {
    if (!isActive || subTab !== "notes") return;
    const hasPending = notes.some((n) => n.status === "processing" || n.status === "pending");
    if (!hasPending) return;
    let cancelled = false;
    const timer = setInterval(() => {
      mobileApi
        .listNotes(
          accessToken,
          debouncedNoteQuery,
          50,
          0,
          noteFilter === "all" ? undefined : noteFilter,
        )
        .then((res) => {
          if (cancelled) return;
          const refreshed = new Map((res.items || []).map((note) => [note.id, note] as const));
          setNotes((prev) => prev.map((note) => refreshed.get(note.id) || note));
          setNotesTotal(res.total ?? (res.items || []).length);
          setNotesError(null);
        })
        .catch((err) => {
          if (!cancelled) setNotesError(getFriendlyErrorMessage(err));
        });
    }, 5000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [isActive, subTab, notes, accessToken, debouncedNoteQuery, noteFilter]);

  useEffect(() => {
    if (
      !isActive ||
      subTab !== "notes" ||
      !selectedNote ||
      (selectedNote.status !== "processing" && selectedNote.status !== "pending")
    ) {
      return;
    }

    let cancelled = false;
    const refreshSelectedNote = async () => {
      try {
        const updated = await mobileApi.getNote(accessToken, selectedNote.id);
        if (!cancelled) setSelectedNote(updated);
      } catch {
        // Keep the last known note state; the next refresh can recover.
      }
    };
    const timer = setInterval(() => void refreshSelectedNote(), 5000);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [accessToken, isActive, selectedNote, subTab]);

  const handleUploadNote = async () => {
    if (rateLimits?.notes.remaining === 0) {
      setSectionError("Daily note upload limit reached. Try again after midnight EAT.");
      return;
    }
    const picked = await DocumentPicker.getDocumentAsync({
      type: NOTES_PICKER_MIME_TYPES,
      copyToCacheDirectory: true,
    });
    if (picked.canceled || !picked.assets?.[0]) return;
    const asset = picked.assets[0];
    const name = asset.name || `note-${Date.now()}.pdf`;
    setUploadingNote(true);
    setNoteUploadProgress(0);
    try {
      await mobileApi.uploadNote(
        accessToken,
        {
          uri: asset.uri,
          name,
          type: resolveUploadMimeType(name, asset.mimeType),
        },
        undefined,
        setNoteUploadProgress,
      );
      await loadNotes();
      await refreshRateLimits();
      toast.success("Note uploaded and queued for indexing.");
    } catch (err) {
      void refreshRateLimits();
      Alert.alert("Upload failed", getFriendlyErrorMessage(err, "Could not upload note."));
    } finally {
      setUploadingNote(false);
      setNoteUploadProgress(0);
    }
  };

  const handleRetryNote = async (noteId: string) => {
    if (retryingNoteId) return;
    if (rateLimits?.notes.remaining === 0) {
      setNotesError("Daily note processing limit reached. Try again after midnight EAT.");
      return;
    }
    setRetryingNoteId(noteId);
    try {
      const updated = await mobileApi.retryNote(accessToken, noteId);
      if (selectedNote?.id === noteId) setSelectedNote(updated);
      await Promise.all([loadNotes(), refreshRateLimits()]);
      toast.success("Note re-queued for processing.");
    } catch (err) {
      void refreshRateLimits();
      Alert.alert("Could not retry note", getFriendlyErrorMessage(err));
    } finally {
      setRetryingNoteId(null);
    }
  };

  const handleGenerateQuiz = async () => {
    if (!quizTopic.trim() || generatingQuiz) return;
    if (quizLimitReached) {
      setSectionError("Daily quiz limit reached. Try again after midnight EAT.");
      return;
    }
    setGeneratingQuiz(true);
    try {
      const q = await mobileApi.generateQuiz(accessToken, {
        topic: quizTopic.trim(),
        difficulty: quizDifficulty,
        question_count: quizCount,
      });
      setQuizTopic("");
      setActiveQuiz(q);
      setQuizAttemptId(createQuizAttemptId());
      setAnswers({});
      setFeedback({});
      setQuizResult(null);
      await loadQuizzes();
      await refreshRateLimits();
      toast.success("Practice quiz ready!");
    } catch (err) {
      void refreshRateLimits();
      Alert.alert("Quiz Error", getFriendlyErrorMessage(err));
    } finally {
      setGeneratingQuiz(false);
    }
  };

  const handleSelectOption = async (quizId: string, questionId: string, optionIdx: number) => {
    if (
      submittingQuiz ||
      quizResult ||
      feedback[questionId] ||
      checkingAnswersRef.current.has(questionId)
    )
      return;
    checkingAnswersRef.current.add(questionId);
    setCheckingAnswers((previous) => ({ ...previous, [questionId]: true }));
    try {
      const fb = await mobileApi.checkQuizAnswer(accessToken, quizId, {
        attempt_id: quizAttemptId,
        question_id: questionId,
        selected_index: optionIdx,
      });
      setAnswers((previous) => ({ ...previous, [questionId]: optionIdx }));
      setFeedback((previous) => ({ ...previous, [questionId]: fb }));
    } catch (err) {
      Alert.alert(
        "Answer not recorded",
        getFriendlyErrorMessage(err, "Please try that answer again."),
      );
    } finally {
      checkingAnswersRef.current.delete(questionId);
      setCheckingAnswers((previous) => {
        const next = { ...previous };
        delete next[questionId];
        return next;
      });
    }
  };

  const handleSubmitQuiz = async () => {
    if (
      !activeQuiz ||
      submittingQuiz ||
      activeQuiz.questions.length === 0 ||
      activeQuiz.questions.some((question) => feedback[question.id] === undefined)
    )
      return;
    setSubmittingQuiz(true);
    try {
      const submission = activeQuiz.questions.map((question) => ({
        question_id: question.id,
        selected_index: answers[question.id],
        topic: question.topic || activeQuiz.topic,
      }));
      const res = await mobileApi.submitQuizAttempt(
        accessToken,
        activeQuiz.id,
        quizAttemptId,
        submission,
      );
      setQuizResult(res);
      void loadQuizzes();
      toast.success(`Quiz submitted: ${formatQuizScore(res.score, res.total)}`);
    } catch (err) {
      Alert.alert("Submit failed", getFriendlyErrorMessage(err));
    } finally {
      setSubmittingQuiz(false);
    }
  };

  const handleGeneratePlan = async () => {
    if (!planGoal.trim()) return;
    if (rateLimits?.planners.remaining === 0) {
      setSectionError("Daily study plan limit reached. Try again after midnight EAT.");
      return;
    }
    setGeneratingPlan(true);
    try {
      const subjects = planSubjects
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      await mobileApi.generateStudyPlan(accessToken, {
        goal: planGoal.trim(),
        exam_date: examDate.trim() || null,
        subjects: subjects.length > 0 ? subjects : undefined,
        daily_hours: dailyHours,
      });
      setPlanGoal("");
      setPlanSubjects("");
      setExamDate("");
      await loadPlanner();
      await refreshRateLimits();
      toast.success("Study plan created!");
    } catch (err) {
      void refreshRateLimits();
      Alert.alert("Planner Error", getFriendlyErrorMessage(err));
    } finally {
      setGeneratingPlan(false);
    }
  };

  const handleTogglePlanItem = async (itemId: string, completed: boolean) => {
    if (updatingPlanItemsRef.current.has(itemId)) return;
    updatingPlanItemsRef.current.add(itemId);
    setUpdatingPlanItems((previous) => ({ ...previous, [itemId]: true }));
    try {
      await mobileApi.toggleStudyPlanItem(accessToken, itemId, !completed);
      await loadPlanner();
      toast.success(!completed ? "Session marked complete!" : "Session reopened.");
    } catch (err) {
      Alert.alert("Could not update study plan", getFriendlyErrorMessage(err));
    } finally {
      updatingPlanItemsRef.current.delete(itemId);
      setUpdatingPlanItems((previous) => {
        const next = { ...previous };
        delete next[itemId];
        return next;
      });
    }
  };

  const handleDeletePlan = async (planId: string) => {
    Alert.alert("Delete study plan?", "This will remove the plan and its tasks.", [
      { text: "Cancel", style: "cancel" },
      {
        text: "Delete",
        style: "destructive",
        onPress: async () => {
          try {
            await mobileApi.deleteStudyPlan(accessToken, planId);
            await loadPlanner();
            toast.success("Study plan deleted.");
          } catch (err) {
            Alert.alert("Could not delete study plan", getFriendlyErrorMessage(err));
          }
        },
      },
    ]);
  };

  const handleDeleteQuiz = async (quizId: string) => {
    try {
      await mobileApi.deleteQuiz(accessToken, quizId);
      await loadQuizzes();
      toast.success("Quiz deleted.");
    } catch (err) {
      Alert.alert("Could not delete quiz", getFriendlyErrorMessage(err));
    }
  };

  const confirmDeleteQuiz = (quizId: string) => {
    Alert.alert("Delete quiz?", "This saved quiz set will be removed.", [
      { text: "Cancel", style: "cancel" },
      { text: "Delete", style: "destructive", onPress: () => void handleDeleteQuiz(quizId) },
    ]);
  };

  const filteredNotes = notes;
  const quizCorrectCount =
    quizResult && typeof quizResult.answers.correct_count === "number"
      ? quizResult.answers.correct_count
      : quizResult
        ? Math.round((quizResult.score / 100) * quizResult.total)
        : 0;
  const quizWeakTopics =
    quizResult && Array.isArray(quizResult.answers.weak_topics)
      ? quizResult.answers.weak_topics.filter((topic): topic is string => typeof topic === "string")
      : [];

  const retryCurrentSection = () => {
    if (subTab === "notes") void loadNotes();
    else if (subTab === "quizzes") void loadQuizzes();
    else if (subTab === "planner") void loadPlanner();
    else if (subTab === "library") void loadResources(debouncedResourceQuery, resourceCurriculum);
  };

  const loadMoreNotes = () => {
    if (!notesLoading && notes.length < notesTotal) void loadNotes(notes.length, true);
  };

  return (
    <View style={styles.root}>
      <View style={styles.tabStrip}>
        {(
          [
            ["notes", "Notes"],
            ["quizzes", "Quizzes"],
            ["planner", "Planner"],
            ["library", "Library"],
          ] as Array<[StudySubTab, string]>
        ).map(([key, label]) => (
          <Pressable
            key={key}
            onPress={() => setSubTab(key)}
            style={[styles.subTab, subTab === key && styles.subTabActive]}
          >
            <Text style={[styles.subTabText, subTab === key && styles.subTabTextActive]}>
              {label}
            </Text>
          </Pressable>
        ))}
      </View>

      {sectionError ? (
        <View style={styles.errorBanner}>
          <Text style={styles.errorText}>{sectionError}</Text>
          <Pressable onPress={retryCurrentSection}>
            <Text style={styles.actionLink}>Retry</Text>
          </Pressable>
        </View>
      ) : null}
      {rateLimitStatusUnavailable ? (
        <View style={styles.errorBanner}>
          <Text style={styles.errorText}>
            Daily usage status is unavailable. The server will verify your allowance when you
            submit.
          </Text>
        </View>
      ) : null}

      <KeyboardAvoidingView behavior="padding" style={{ flex: 1 }}>
        <ScrollView
          contentContainerStyle={styles.content}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode={Platform.OS === "ios" ? "interactive" : "on-drag"}
          automaticallyAdjustKeyboardInsets
          refreshControl={
            <RefreshControl
              refreshing={subTab === "notes" ? notesLoading : sectionLoading}
              onRefresh={() => {
                if (subTab === "notes") void loadNotes();
                else if (subTab === "quizzes") void loadQuizzes();
                else if (subTab === "planner") void loadPlanner();
                else void loadResources(resourceQuery, resourceCurriculum);
              }}
            />
          }
        >
          {sectionLoading && subTab !== "notes" ? (
            <View style={{ gap: 10, marginTop: 6 }}>
              <SkeletonCard lines={2} />
              <SkeletonCard lines={3} />
            </View>
          ) : null}
          {subTab === "notes" && (
            <>
              <Pressable
                onPress={handleUploadNote}
                disabled={uploadingNote || rateLimits?.notes.remaining === 0}
                style={[
                  styles.primaryBtn,
                  (uploadingNote || rateLimits?.notes.remaining === 0) && styles.primaryBtnDisabled,
                ]}
              >
                {uploadingNote ? (
                  <View style={{ alignItems: "center" }}>
                    <ActivityIndicator color={colors.white} />
                    <Text style={styles.primaryBtnText}>{noteUploadProgress}% uploaded</Text>
                  </View>
                ) : (
                  <>
                    <Ionicons name="cloud-upload" size={18} color={colors.white} />
                    <Text style={styles.primaryBtnText}>
                      {rateLimits?.notes.remaining === 0
                        ? "Daily note upload limit reached"
                        : "Upload Study Note (PDF / DOCX / Image)"}
                    </Text>
                  </>
                )}
              </Pressable>
              {uploadingNote ? (
                <View
                  style={styles.progressTrack}
                  accessibilityRole="progressbar"
                  accessibilityLabel="Study note upload progress"
                  accessibilityValue={{ min: 0, max: 100, now: noteUploadProgress }}
                >
                  <View style={[styles.progressFill, { width: `${noteUploadProgress}%` }]} />
                </View>
              ) : null}
              {rateLimits ? (
                <Text style={styles.cardSub}>
                  Daily note uploads: {rateLimits.notes.used} / {rateLimits.notes.limit} used (
                  {rateLimits.notes.remaining} remaining)
                </Text>
              ) : null}

              <TextInput
                value={noteQuery}
                onChangeText={setNoteQuery}
                placeholder="Search study notes by title or summary..."
                placeholderTextColor={colors.textMuted}
                style={styles.input}
              />

              <View style={styles.row}>
                {(["all", "ready", "processing", "failed"] as const).map((f) => (
                  <Pressable
                    key={f}
                    onPress={() => setNoteFilter(f)}
                    accessibilityRole="button"
                    accessibilityState={{ selected: noteFilter === f }}
                    style={[styles.chip, noteFilter === f && styles.chipActive]}
                  >
                    <Text style={styles.chipText}>{f}</Text>
                  </Pressable>
                ))}
              </View>

              {notesError ? (
                <View style={styles.errorBanner}>
                  <Text style={styles.errorText}>{notesError}</Text>
                  <Pressable onPress={() => void loadNotes()}>
                    <Text style={styles.actionLink}>Retry</Text>
                  </Pressable>
                </View>
              ) : null}

              {notesLoading && filteredNotes.length === 0 ? (
                <ActivityIndicator color={colors.primary} style={{ marginTop: 20 }} />
              ) : filteredNotes.length === 0 ? (
                <Text style={styles.emptyText}>
                  {notesError
                    ? "Your study notes could not be loaded."
                    : notesLoading
                      ? "Loading notes…"
                      : "No study notes found."}
                </Text>
              ) : (
                filteredNotes.map((n) => (
                  <View key={n.id} style={styles.card}>
                    <Pressable
                      onPress={() => {
                        setSelectedNote(n);
                        mobileApi
                          .getNote(accessToken, n.id)
                          .then((full) => setSelectedNote(full))
                          .catch((err) => {
                            setSelectedNote(null);
                            Alert.alert("Could not open note", getFriendlyErrorMessage(err));
                          });
                      }}
                      accessibilityRole="button"
                      accessibilityLabel={`Open study note ${n.title}`}
                      accessibilityHint="Opens the indexed summary and note actions."
                      style={{ gap: 6 }}
                    >
                      <View style={styles.cardTop}>
                        <Text style={styles.cardTitle} numberOfLines={2}>
                          {n.title}
                        </Text>
                        <Text style={styles.badge}>{n.status}</Text>
                      </View>
                      {n.summary ? (
                        <View style={{ maxHeight: 84, overflow: "hidden" }}>
                          <RichMessageText content={n.summary} contentKind="notes" />
                        </View>
                      ) : null}
                      <Text style={{ fontSize: 12, fontWeight: "600", color: colors.primary }}>
                        Tap to read full note →
                      </Text>
                    </Pressable>
                    <View style={styles.cardActions}>
                      <Pressable
                        onPress={() =>
                          onAskTutor(`Summarize and quiz me on my study note: "${n.title}"`)
                        }
                        accessibilityRole="button"
                        accessibilityLabel={`Ask Tutor about ${n.title}`}
                        style={{ minHeight: 44, justifyContent: "center" }}
                      >
                        <Text style={styles.actionLink}>Ask Tutor</Text>
                      </Pressable>
                      {n.status === "failed" && (
                        <Pressable
                          onPress={() => void handleRetryNote(n.id)}
                          disabled={retryingNoteId === n.id || rateLimits?.notes.remaining === 0}
                          accessibilityRole="button"
                          accessibilityLabel={`Retry processing ${n.title}`}
                          style={{ minHeight: 44, justifyContent: "center" }}
                        >
                          <Text style={styles.actionLink}>
                            {retryingNoteId === n.id ? "Retrying…" : "Retry"}
                          </Text>
                        </Pressable>
                      )}
                      <Pressable
                        onPress={() =>
                          Alert.alert(
                            "Delete study note?",
                            `"${n.title}" will be removed from your saved study library.`,
                            [
                              { text: "Cancel", style: "cancel" },
                              {
                                text: "Delete",
                                style: "destructive",
                                onPress: () =>
                                  mobileApi
                                    .deleteNote(accessToken, n.id)
                                    .then(async () => {
                                      await loadNotes();
                                      toast.success("Note deleted.");
                                    })
                                    .catch((err) =>
                                      Alert.alert("Delete failed", getFriendlyErrorMessage(err)),
                                    ),
                              },
                            ],
                          )
                        }
                        accessibilityRole="button"
                        accessibilityLabel={`Delete study note ${n.title}`}
                        style={{ minHeight: 44, justifyContent: "center" }}
                      >
                        <Text style={[styles.actionLink, { color: colors.danger }]}>Delete</Text>
                      </Pressable>
                    </View>
                  </View>
                ))
              )}
              {notes.length > 0 && notes.length < notesTotal ? (
                <Pressable
                  onPress={loadMoreNotes}
                  disabled={notesLoading}
                  style={styles.secondaryBtn}
                >
                  <Text style={styles.actionLink}>
                    {notesLoading
                      ? "Loading more…"
                      : `Load more notes (${notes.length} of ${notesTotal})`}
                  </Text>
                </Pressable>
              ) : notesTotal > 0 ? (
                <Text style={styles.cardSub}>Showing all {notesTotal} notes.</Text>
              ) : null}
            </>
          )}

          {subTab === "quizzes" && (
            <>
              {activeQuiz ? (
                <View style={styles.card}>
                  <View style={styles.cardTop}>
                    <View style={{ flex: 1 }}>
                      <RichMessageText content={`**${activeQuiz.topic}**`} contentKind="quiz" />
                    </View>
                    <Pressable onPress={() => setActiveQuiz(null)}>
                      <Text style={styles.actionLink}>All Quizzes</Text>
                    </Pressable>
                  </View>
                  <View
                    style={{ gap: 8, marginVertical: 12 }}
                    accessibilityRole="progressbar"
                    accessibilityLabel="Quiz question progress"
                    accessibilityValue={{
                      min: 0,
                      max: activeQuiz.questions.length,
                      now: Object.keys(feedback).length,
                    }}
                  >
                    <View style={styles.cardTop}>
                      <Text style={styles.cardSub}>Question progress</Text>
                      <Text style={styles.cardSub}>
                        {Object.keys(feedback).length} of {activeQuiz.questions.length} answered
                      </Text>
                    </View>
                    <View style={styles.progressTrack}>
                      <View
                        style={[
                          styles.progressFill,
                          {
                            width: `${(Object.keys(feedback).length / Math.max(1, activeQuiz.questions.length)) * 100}%`,
                            backgroundColor: colors.primary,
                          },
                        ]}
                      />
                    </View>
                  </View>
                  {quizResult ? (
                    <View style={styles.resultBanner}>
                      <Text style={styles.resultText}>
                        Score: {formatQuizScore(quizResult.score, quizResult.total)}
                      </Text>
                      <Text style={styles.cardSub}>
                        {quizCorrectCount} correct · {quizResult.total - quizCorrectCount} to review
                      </Text>
                      {quizWeakTopics.length > 0 ? (
                        <View style={{ gap: 6, marginTop: 8 }}>
                          <Text style={styles.feedbackLabel}>Topics to revisit</Text>
                          <Text style={styles.cardSub}>{quizWeakTopics.join(" · ")}</Text>
                        </View>
                      ) : null}
                      <Text style={styles.cardSub}>
                        Attempt {quizResult.attempt_number} of {quizResult.max_attempts}
                      </Text>
                      {quizResult.attempt_number < quizResult.max_attempts ? (
                        <Pressable
                          onPress={() => {
                            setQuizAttemptId(createQuizAttemptId());
                            setAnswers({});
                            setFeedback({});
                            setQuizResult(null);
                            setCheckingAnswers({});
                          }}
                          style={styles.primaryBtn}
                        >
                          <Text style={styles.primaryBtnText}>Retake Quiz</Text>
                        </Pressable>
                      ) : (
                        <Text style={styles.cardSub}>
                          You have used all 5 attempts for this quiz.
                        </Text>
                      )}
                    </View>
                  ) : null}
                  {activeQuiz.questions.map((q, idx) => {
                    const fb = feedback[q.id];
                    return (
                      <View key={q.id} style={styles.questionBox}>
                        <Text style={styles.feedbackLabel}>
                          Question {idx + 1} of {activeQuiz.questions.length}
                          {q.topic ? ` · ${q.topic}` : ""}
                        </Text>
                        <RichMessageText
                          content={`**${idx + 1}.** ${q.question}`}
                          contentKind="quiz"
                        />
                        {q.options.map((opt, optIdx) => {
                          const selected = answers[q.id] === optIdx;
                          return (
                            <Pressable
                              key={optIdx}
                              onPress={() => handleSelectOption(activeQuiz.id, q.id, optIdx)}
                              disabled={
                                submittingQuiz ||
                                !!quizResult ||
                                !!feedback[q.id] ||
                                !!checkingAnswers[q.id]
                              }
                              accessibilityRole="radio"
                              accessibilityLabel={`Question ${idx + 1}, option ${optIdx + 1}: ${opt}`}
                              accessibilityState={{
                                selected,
                                disabled:
                                  submittingQuiz ||
                                  !!quizResult ||
                                  !!feedback[q.id] ||
                                  !!checkingAnswers[q.id],
                              }}
                              style={[styles.optionBtn, selected && styles.optionBtnSelected]}
                            >
                              <RichMessageText content={opt} contentKind="quiz" />
                            </Pressable>
                          );
                        })}
                        {checkingAnswers[q.id] ? (
                          <View style={styles.quizFeedback} accessibilityRole="progressbar">
                            <ActivityIndicator size="small" color={colors.primary} />
                            <Text style={styles.feedbackLabel}>Checking answer…</Text>
                          </View>
                        ) : fb ? (
                          <View style={styles.quizFeedback}>
                            <Text
                              style={[
                                styles.feedbackHeading,
                                { color: fb.correct ? colors.success : colors.warning },
                              ]}
                            >
                              {fb.correct ? "Correct answer" : "Not quite — review the answer"}
                            </Text>
                            <RichMessageText content={fb.correct_answer} contentKind="quiz" />
                            {fb.explanation ? (
                              <View style={styles.quizExplanation}>
                                <Text style={styles.feedbackLabel}>Why this is the answer</Text>
                                <RichMessageText content={fb.explanation} contentKind="quiz" />
                              </View>
                            ) : null}
                            {!fb.correct && (
                              <Pressable
                                onPress={() =>
                                  onAskTutor(
                                    `Explain this quiz question step-by-step: ${q.question}`,
                                  )
                                }
                              >
                                <Text style={styles.actionLink}>Explain with AI Tutor →</Text>
                              </Pressable>
                            )}
                          </View>
                        ) : null}
                      </View>
                    );
                  })}
                  <Pressable
                    onPress={handleSubmitQuiz}
                    disabled={
                      submittingQuiz ||
                      !!quizResult ||
                      activeQuiz.questions.length === 0 ||
                      activeQuiz.questions.some((question) => feedback[question.id] === undefined)
                    }
                    style={styles.primaryBtn}
                  >
                    <Text style={styles.primaryBtnText}>
                      {submittingQuiz
                        ? "Submitting…"
                        : quizResult
                          ? "Quiz Submitted"
                          : "Submit Quiz Attempt"}
                    </Text>
                  </Pressable>
                </View>
              ) : (
                <>
                  <View style={styles.card}>
                    <View style={styles.cardTop}>
                      <Text style={styles.cardTitle}>Generate Practice Quiz</Text>
                      {quizQuota ? (
                        <Text style={styles.badge}>
                          {quizQuota.used}/{quizQuota.max} today
                        </Text>
                      ) : null}
                    </View>
                    <TextInput
                      value={quizTopic}
                      onChangeText={setQuizTopic}
                      placeholder="Topic (e.g. Quadratic Equations, Electrolysis)"
                      placeholderTextColor={colors.textMuted}
                      style={styles.input}
                    />
                    <View style={styles.row}>
                      {["easy", "medium", "hard", "mixed"].map((d) => (
                        <Pressable
                          key={d}
                          onPress={() => setQuizDifficulty(d)}
                          style={[styles.chip, quizDifficulty === d && styles.chipActive]}
                        >
                          <Text style={styles.chipText}>{d}</Text>
                        </Pressable>
                      ))}
                    </View>
                    <View style={styles.row}>
                      {[3, 5, 10, 15]
                        .filter((cnt) => !quizQuota || cnt <= quizQuota.maxQuestions)
                        .map((cnt) => (
                          <Pressable
                            key={cnt}
                            onPress={() => setQuizCount(cnt)}
                            style={[styles.chip, quizCount === cnt && styles.chipActive]}
                          >
                            <Text style={styles.chipText}>{cnt} Qs</Text>
                          </Pressable>
                        ))}
                    </View>
                    <Pressable
                      onPress={handleGenerateQuiz}
                      disabled={generatingQuiz || quizLimitReached}
                      style={[
                        styles.primaryBtn,
                        (generatingQuiz || quizLimitReached) && styles.primaryBtnDisabled,
                      ]}
                    >
                      <Text style={styles.primaryBtnText}>
                        {generatingQuiz
                          ? "Generating…"
                          : quizLimitReached
                            ? "Daily quiz limit reached"
                            : `Create ${quizCount}-Question Quiz`}
                      </Text>
                    </Pressable>
                    {rateLimits ? (
                      <Text style={styles.cardSub}>
                        Daily quizzes: {rateLimits.quizzes.used} / {rateLimits.quizzes.limit} used (
                        {rateLimits.quizzes.remaining} remaining)
                      </Text>
                    ) : null}
                  </View>

                  {quizProgress && quizProgress.attempts_count > 0 && (
                    <View style={styles.card}>
                      <Text style={styles.cardTitle}>Your Quiz Performance</Text>
                      <Text style={styles.cardSub}>
                        Attempts: {quizProgress.attempts_count} · Average:
                        {quizProgress.average_score != null
                          ? `${Math.round(quizProgress.average_score)}%`
                          : "—"}
                      </Text>
                      {quizProgress.recent_attempts.slice(0, 3).map((att, i) => (
                        <Text key={`${att.quiz_id}-${i}`} style={styles.cardSub}>
                          • {att.topic}: {formatQuizScore(att.score, att.total)}
                        </Text>
                      ))}
                    </View>
                  )}

                  {quizzes.map((q) => (
                    <Pressable
                      key={q.id}
                      onPress={() => {
                        setActiveQuiz(q);
                        setQuizAttemptId(createQuizAttemptId());
                        setAnswers({});
                        setFeedback({});
                        setQuizResult(null);
                      }}
                      style={styles.card}
                    >
                      <View style={styles.cardTop}>
                        <Text style={styles.cardTitle}>{q.topic}</Text>
                        <Text style={styles.badge}>{q.difficulty}</Text>
                      </View>
                      <View style={styles.cardTop}>
                        <Text style={styles.cardSub}>
                          {q.questions.length} questions · Tap to practice
                        </Text>
                        <Pressable
                          onPress={() => confirmDeleteQuiz(q.id)}
                          accessibilityRole="button"
                          accessibilityLabel={`Delete quiz ${q.topic}`}
                          hitSlop={10}
                          style={{
                            minWidth: 44,
                            minHeight: 44,
                            alignItems: "center",
                            justifyContent: "center",
                          }}
                        >
                          <Ionicons name="trash-outline" size={17} color={colors.danger} />
                        </Pressable>
                      </View>
                    </Pressable>
                  ))}
                  {!sectionLoading && quizzes.length === 0 ? (
                    <Text style={styles.emptyText}>
                      No quizzes yet. Choose a topic above to create your first practice set.
                    </Text>
                  ) : null}
                </>
              )}
            </>
          )}

          {subTab === "planner" && (
            <>
              <View style={styles.card}>
                <Text style={styles.cardTitle}>Create AI Study Plan</Text>
                <TextInput
                  value={planGoal}
                  onChangeText={setPlanGoal}
                  placeholder="e.g. Master KCSE Organic Chemistry in 2 weeks"
                  placeholderTextColor={colors.textMuted}
                  style={styles.input}
                />
                <TextInput
                  value={planSubjects}
                  onChangeText={setPlanSubjects}
                  placeholder="Subjects comma-separated (optional)"
                  placeholderTextColor={colors.textMuted}
                  style={styles.input}
                />
                <TextInput
                  value={examDate}
                  onChangeText={setExamDate}
                  placeholder="Exam date YYYY-MM-DD (optional)"
                  placeholderTextColor={colors.textMuted}
                  style={styles.input}
                />
                <View style={styles.row}>
                  {[0.5, 1, 1.5, 2, 3, 4, 6, 8, 12].map((h) => (
                    <Pressable
                      key={h}
                      onPress={() => setDailyHours(h)}
                      style={[styles.chip, dailyHours === h && styles.chipActive]}
                    >
                      <Text style={styles.chipText}>{h}h / day</Text>
                    </Pressable>
                  ))}
                </View>
                <Pressable
                  onPress={handleGeneratePlan}
                  disabled={generatingPlan || rateLimits?.planners.remaining === 0}
                  style={[
                    styles.primaryBtn,
                    (generatingPlan || rateLimits?.planners.remaining === 0) &&
                      styles.primaryBtnDisabled,
                  ]}
                >
                  <Text style={styles.primaryBtnText}>
                    {generatingPlan
                      ? "Building Plan…"
                      : rateLimits?.planners.remaining === 0
                        ? "Daily study plan limit reached"
                        : "Generate Study Plan"}
                  </Text>
                </Pressable>
                {rateLimits ? (
                  <Text style={styles.cardSub}>
                    Daily study plans: {rateLimits.planners.used} / {rateLimits.planners.limit} used
                    ({rateLimits.planners.remaining} remaining)
                  </Text>
                ) : null}
              </View>

              {revisions.filter((r) => r.is_due).length > 0 && (
                <View style={styles.card}>
                  <Text style={styles.cardTitle}>Due for Spaced Repetition</Text>
                  {revisions
                    .filter((r) => r.is_due)
                    .map((r) => (
                      <Pressable
                        key={r.id}
                        onPress={() => onAskTutor(`Help me revise ${r.topic} with key questions.`)}
                      >
                        <Text style={styles.actionLink}>
                          • {r.topic} ({r.interval_days}d interval) — Revise →
                        </Text>
                      </Pressable>
                    ))}
                </View>
              )}

              {(() => {
                const now = new Date();
                const todayKey = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
                const allItems = plans.flatMap((plan) => plan.items);
                const doneCount = allItems.filter((item) => item.completed).length;
                const todayCount = allItems.filter(
                  (item) => item.scheduled_date === todayKey && !item.completed,
                ).length;
                const overdueCount = allItems.filter(
                  (item) => item.scheduled_date < todayKey && !item.completed,
                ).length;
                return (
                  <>
                    <View style={styles.card}>
                      <Text style={styles.cardTitle}>Your study progress</Text>
                      <View style={styles.row}>
                        <View style={{ flex: 1 }}>
                          <Text style={styles.cardTitle}>{allItems.length}</Text>
                          <Text style={styles.cardSub}>Sessions</Text>
                        </View>
                        <View style={{ flex: 1 }}>
                          <Text style={styles.cardTitle}>{doneCount}</Text>
                          <Text style={styles.cardSub}>Completed</Text>
                        </View>
                        <View style={{ flex: 1 }}>
                          <Text style={styles.cardTitle}>{todayCount}</Text>
                          <Text style={styles.cardSub}>Due today</Text>
                        </View>
                        <View style={{ flex: 1 }}>
                          <Text style={styles.cardTitle}>{overdueCount}</Text>
                          <Text style={styles.cardSub}>Overdue</Text>
                        </View>
                      </View>
                    </View>
                    <View style={styles.row}>
                      {(
                        [
                          ["all", "All"],
                          ["today", "Today"],
                          ["upcoming", "Upcoming"],
                          ["overdue", "Overdue"],
                          ["completed", "Done"],
                        ] as const
                      ).map(([value, label]) => (
                        <Pressable
                          key={value}
                          onPress={() => setPlannerFilter(value)}
                          accessibilityRole="button"
                          accessibilityState={{ selected: plannerFilter === value }}
                          style={[
                            styles.chip,
                            { minHeight: 44, justifyContent: "center" },
                            plannerFilter === value && styles.chipActive,
                          ]}
                        >
                          <Text style={styles.chipText}>{label}</Text>
                        </Pressable>
                      ))}
                    </View>
                  </>
                );
              })()}
              {plans.map((p) => {
                const done = p.items.filter((x) => x.completed).length;
                const pct = p.items.length > 0 ? Math.round((done / p.items.length) * 100) : 0;
                const now = new Date();
                const todayKey = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
                const visibleItems = p.items.filter((item) => {
                  if (plannerFilter === "today") {
                    return item.scheduled_date === todayKey && !item.completed;
                  }
                  if (plannerFilter === "upcoming") {
                    return item.scheduled_date > todayKey && !item.completed;
                  }
                  if (plannerFilter === "overdue") {
                    return item.scheduled_date < todayKey && !item.completed;
                  }
                  if (plannerFilter === "completed") return item.completed;
                  return true;
                });
                return (
                  <View key={p.id} style={styles.card}>
                    <View style={styles.cardTop}>
                      <View style={{ flex: 1 }}>
                        <RichMessageText content={`**${p.goal}**`} contentKind="planner" />
                      </View>
                      <Pressable
                        onPress={() => void handleDeletePlan(p.id)}
                        accessibilityRole="button"
                        accessibilityLabel={`Delete study plan ${p.goal}`}
                        style={{
                          minWidth: 44,
                          minHeight: 44,
                          alignItems: "center",
                          justifyContent: "center",
                        }}
                      >
                        <Ionicons name="trash-outline" size={17} color={colors.danger} />
                      </Pressable>
                    </View>
                    <Text style={styles.cardSub}>
                      {done}/{p.items.length} tasks complete ({pct}%)
                      {p.exam_date ? ` · Exam: ${p.exam_date}` : ""}
                    </Text>
                    <View style={styles.progressTrack}>
                      <View
                        style={[
                          styles.progressFill,
                          { width: `${pct}%`, backgroundColor: colors.success },
                        ]}
                      />
                    </View>
                    {visibleItems.length ? (
                      visibleItems.map((item) => (
                        <Pressable
                          key={item.id}
                          onPress={() => void handleTogglePlanItem(item.id, item.completed)}
                          disabled={!!updatingPlanItems[item.id]}
                          accessibilityRole="checkbox"
                          accessibilityLabel={`${item.subject}: ${item.topic}`}
                          accessibilityState={{
                            checked: item.completed,
                            disabled: !!updatingPlanItems[item.id],
                          }}
                          style={styles.planItemRow}
                        >
                          <Ionicons
                            name={item.completed ? "checkbox" : "square-outline"}
                            size={18}
                            color={item.completed ? colors.success : colors.textMuted}
                          />
                          <View style={{ flex: 1, opacity: item.completed ? 0.65 : 1 }}>
                            <RichMessageText
                              content={`**${item.subject}:** ${item.topic} _(${item.duration_minutes}m)_`}
                              contentKind="planner"
                            />
                          </View>
                        </Pressable>
                      ))
                    ) : (
                      <Text style={styles.emptyText}>
                        No
                        {plannerFilter === "all" ? "" : plannerFilter + " "}
                        sessions in this plan.
                      </Text>
                    )}
                  </View>
                );
              })}
              {!sectionLoading && plans.length === 0 && revisions.length === 0 ? (
                <Text style={styles.emptyText}>
                  No study plans yet. Create a plan above to get started.
                </Text>
              ) : null}
            </>
          )}

          {subTab === "library" && (
            <>
              <View style={styles.searchRow}>
                <TextInput
                  value={resourceQuery}
                  onChangeText={setResourceQuery}
                  placeholder="Search curriculum library..."
                  placeholderTextColor={colors.textMuted}
                  style={[styles.input, { flex: 1 }]}
                />
                <Pressable
                  onPress={() => setDebouncedResourceQuery(resourceQuery.trim())}
                  style={styles.searchBtn}
                >
                  <Ionicons name="search" size={18} color={colors.white} />
                </Pressable>
              </View>
              <View style={styles.row}>
                {LIBRARY_CURRICULA.map((c) => (
                  <Pressable
                    key={c}
                    onPress={() => setResourceCurriculum(c)}
                    style={[styles.chip, resourceCurriculum === c && styles.chipActive]}
                  >
                    <Text style={styles.chipText}>{c}</Text>
                  </Pressable>
                ))}
              </View>
              {resources.length === 0 && !sectionLoading ? (
                <Text style={styles.emptyText}>No curriculum resources found.</Text>
              ) : resources.length > 0 ? (
                resources.map((r) => (
                  <Pressable
                    key={r.id}
                    onPress={async () => {
                      try {
                        const dl = await mobileApi.getResourceDownloadUrl(accessToken, r.id);
                        if (dl.download_url && /^https?:\/\//i.test(dl.download_url)) {
                          await WebBrowser.openBrowserAsync(dl.download_url);
                        }
                      } catch (err) {
                        Alert.alert(
                          "Unavailable",
                          getFriendlyErrorMessage(err, "Could not open resource."),
                        );
                      }
                    }}
                    style={styles.card}
                  >
                    <Text style={styles.cardTitle}>{r.title}</Text>
                    <Text style={styles.cardSub}>
                      {[r.curriculum, r.subject, r.level].filter(Boolean).join(" · ")}
                    </Text>
                  </Pressable>
                ))
              ) : null}
            </>
          )}
        </ScrollView>
      </KeyboardAvoidingView>

      {/* Note Details Full-Screen View */}
      <Modal
        visible={Boolean(selectedNote) && isActive}
        animationType="slide"
        onRequestClose={() => setSelectedNote(null)}
      >
        <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }} edges={["top", "bottom"]}>
          <View
            style={{
              flexDirection: "row",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 12,
              paddingHorizontal: 16,
              paddingVertical: 12,
              borderBottomWidth: 1,
              borderBottomColor: colors.border,
              backgroundColor: colors.surface,
            }}
          >
            <View style={{ flex: 1, gap: 4 }}>
              <Text style={styles.cardTitle} numberOfLines={2}>
                {selectedNote?.title}
              </Text>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                <Text style={styles.badge}>{selectedNote?.status}</Text>
                {selectedNote?.created_at ? (
                  <Text style={styles.cardSub}>
                    Uploaded {new Date(selectedNote.created_at).toLocaleDateString()}
                  </Text>
                ) : null}
              </View>
            </View>
            <Pressable
              onPress={() => setSelectedNote(null)}
              accessibilityRole="button"
              accessibilityLabel="Close note"
              style={{
                minWidth: 44,
                minHeight: 44,
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <Ionicons name="close" size={24} color={colors.text} />
            </Pressable>
          </View>

          <ScrollView
            style={{ flex: 1 }}
            contentContainerStyle={{ padding: 16, paddingBottom: 28, gap: 12 }}
          >
            {selectedNote?.status === "failed" ? (
              <View style={styles.errorBanner}>
                <Text style={styles.errorText}>
                  This document could not be processed. Retry to queue it for indexing again.
                </Text>
                <Pressable
                  onPress={() => void handleRetryNote(selectedNote.id)}
                  disabled={retryingNoteId === selectedNote.id || rateLimits?.notes.remaining === 0}
                  accessibilityRole="button"
                  accessibilityLabel={`Retry processing ${selectedNote.title}`}
                  style={{ minHeight: 44, justifyContent: "center" }}
                >
                  <Text style={styles.actionLink}>
                    {retryingNoteId === selectedNote.id ? "Retrying…" : "Retry processing"}
                  </Text>
                </Pressable>
              </View>
            ) : selectedNote?.status === "processing" || selectedNote?.status === "pending" ? (
              <Text style={styles.cardSub}>
                Your document is being processed. This view will update when the summary is ready.
              </Text>
            ) : null}

            <RichMessageText
              content={
                selectedNote?.content || selectedNote?.summary || "No summary generated yet."
              }
              contentKind="notes"
            />
          </ScrollView>

          <View
            style={{
              flexDirection: "row",
              justifyContent: "flex-end",
              alignItems: "center",
              gap: 12,
              paddingHorizontal: 16,
              paddingVertical: 12,
              borderTopWidth: 1,
              borderTopColor: colors.border,
              backgroundColor: colors.surface,
            }}
          >
            <Pressable
              onPress={() => setSelectedNote(null)}
              accessibilityRole="button"
              style={{ minHeight: 44, justifyContent: "center", paddingHorizontal: 8 }}
            >
              <Text style={styles.actionLink}>Close</Text>
            </Pressable>
            <Pressable
              onPress={() => {
                const t = selectedNote?.title || "";
                setSelectedNote(null);
                setTimeout(() => {
                  onAskTutor(`Explain key concepts from my note: "${t}"`);
                }, 120);
              }}
              style={styles.primaryBtn}
              accessibilityRole="button"
              accessibilityLabel={`Ask AI Tutor about ${selectedNote?.title || "this note"}`}
            >
              <Text style={styles.primaryBtnText}>Ask AI Tutor</Text>
            </Pressable>
          </View>
        </SafeAreaView>
      </Modal>
    </View>
  );
}

const createStyles = (colors: ThemeColors, isTablet: boolean, maxContentWidth: number) =>
  StyleSheet.create({
    root: { flex: 1, backgroundColor: colors.bg },
    tabStrip: {
      flexDirection: "row",
      backgroundColor: colors.surface,
      borderBottomWidth: 1,
      borderBottomColor: colors.border,
      paddingHorizontal: 10,
      paddingVertical: 8,
      gap: 6,
    },
    subTab: {
      flex: 1,
      paddingVertical: 8,
      alignItems: "center",
      borderRadius: 10,
    },
    subTabActive: { backgroundColor: colors.primarySoft },
    subTabText: { fontSize: 13, fontWeight: "700", color: colors.textMuted },
    subTabTextActive: { color: colors.primary },
    content: {
      padding: isTablet ? 20 : 14,
      gap: 12,
      paddingBottom: 32,
      width: "100%",
      maxWidth: maxContentWidth,
      alignSelf: "center",
    },
    primaryBtn: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "center",
      gap: 8,
      backgroundColor: colors.primary,
      borderRadius: 12,
      paddingVertical: 12,
      paddingHorizontal: 14,
    },
    primaryBtnDisabled: { opacity: 0.45 },
    primaryBtnText: { color: colors.white, fontSize: 14, fontWeight: "700" },
    card: {
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 14,
      padding: 14,
      gap: 8,
    },
    cardTop: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
      gap: 8,
    },
    cardTitle: { fontSize: 15, fontWeight: "700", color: colors.text, flex: 1 },
    cardSub: { fontSize: 13, color: colors.textSecondary },
    badge: {
      alignSelf: "flex-start",
      fontSize: 11,
      fontWeight: "700",
      color: colors.primary,
      backgroundColor: colors.primarySoft,
      paddingHorizontal: 8,
      paddingVertical: 3,
      borderRadius: 999,
    },
    cardActions: { flexDirection: "row", gap: 16, marginTop: 4 },
    actionLink: { fontSize: 13, fontWeight: "700", color: colors.primary },
    errorBanner: {
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.warning,
      borderRadius: 12,
      padding: 12,
      gap: 8,
    },
    errorText: { color: colors.text, fontSize: 12, lineHeight: 18 },
    secondaryBtn: {
      alignItems: "center",
      paddingVertical: 10,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 10,
    },
    emptyText: {
      textAlign: "center",
      fontSize: 13,
      color: colors.textMuted,
      marginTop: 24,
    },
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
    row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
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
    questionBox: {
      gap: 6,
      paddingVertical: 8,
      borderTopWidth: 1,
      borderTopColor: colors.border,
    },
    questionText: { fontSize: 14, fontWeight: "700", color: colors.text },
    optionBtn: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      borderRadius: 10,
      padding: 11,
    },
    optionBtnSelected: {
      borderColor: colors.primary,
      backgroundColor: colors.primarySoft,
    },
    optionText: { fontSize: 14, color: colors.text },
    quizFeedback: {
      gap: 8,
      marginTop: 4,
      padding: 10,
      borderRadius: 10,
      backgroundColor: colors.surfaceMuted,
    },
    feedbackHeading: { fontSize: 13, fontWeight: "700" },
    feedbackLabel: { fontSize: 12, fontWeight: "700", color: colors.textSecondary },
    quizExplanation: { gap: 4 },
    resultBanner: {
      backgroundColor: colors.successSoft,
      padding: 10,
      borderRadius: 10,
    },
    resultText: { fontSize: 15, fontWeight: "800", color: colors.success },
    progressTrack: {
      height: 6,
      backgroundColor: colors.surfaceMuted,
      borderRadius: 999,
      overflow: "hidden",
    },
    progressFill: { height: 6, borderRadius: 999 },
    planItemRow: {
      flexDirection: "row",
      alignItems: "center",
      gap: 8,
      paddingVertical: 4,
    },
    planItemText: { fontSize: 14, color: colors.text, flex: 1 },
    planItemDone: {
      textDecorationLine: "line-through",
      color: colors.textMuted,
    },
    searchRow: { flexDirection: "row", gap: 8 },
    searchBtn: {
      backgroundColor: colors.primary,
      borderRadius: 10,
      paddingHorizontal: 14,
      justifyContent: "center",
      alignItems: "center",
    },
    overlay: {
      flex: 1,
      backgroundColor: "rgba(15,17,23,0.6)",
      justifyContent: "center",
      padding: 20,
    },
    dialog: {
      backgroundColor: colors.surface,
      borderRadius: 16,
      padding: 18,
      gap: 10,
      borderWidth: 1,
      borderColor: colors.border,
    },
    dialogActions: {
      flexDirection: "row",
      justifyContent: "flex-end",
      alignItems: "center",
      gap: 12,
      marginTop: 6,
    },
  });
