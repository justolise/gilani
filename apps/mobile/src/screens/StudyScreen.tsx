import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  BackHandler,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import * as DocumentPicker from "expo-document-picker";
import * as WebBrowser from "expo-web-browser";
import { Ionicons } from "@expo/vector-icons";
import {
  LearningResourceItem,
  mobileApi,
  NoteItem,
  QuizAnswerFeedback,
  QuizResponse,
  RevisionScheduleItem,
  StudyPlanResponse,
} from "../api/client";
import { getFriendlyErrorMessage } from "../lib/errors";
import { COLORS } from "../theme/colors";

export type StudySubTab = "notes" | "quizzes" | "planner" | "library";

interface StudyScreenProps {
  accessToken: string;
  initialSubTab?: StudySubTab;
  onAskTutor: (prompt: string) => void;
}

export function StudyScreen({
  accessToken,
  initialSubTab = "notes",
  onAskTutor,
}: StudyScreenProps) {
  const [subTab, setSubTab] = useState<StudySubTab>(initialSubTab);

  // Notes state
  const [notes, setNotes] = useState<NoteItem[]>([]);
  const [noteFilter, setNoteFilter] = useState<"all" | "ready" | "processing" | "failed">("all");
  const [selectedNote, setSelectedNote] = useState<NoteItem | null>(null);
  const [notesLoading, setNotesLoading] = useState(false);
  const [uploadingNote, setUploadingNote] = useState(false);

  // Quizzes state
  const [quizzes, setQuizzes] = useState<QuizResponse[]>([]);
  const [quizQuota, setQuizQuota] = useState<{
    used: number;
    max: number;
    maxQuestions: number;
  } | null>(null);
  const [quizTopic, setQuizTopic] = useState("");
  const [quizDifficulty, setQuizDifficulty] = useState("medium");
  const [quizCount, setQuizCount] = useState(5);
  const [generatingQuiz, setGeneratingQuiz] = useState(false);
  const [activeQuiz, setActiveQuiz] = useState<QuizResponse | null>(null);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [feedback, setFeedback] = useState<Record<string, QuizAnswerFeedback>>({});
  const [quizResult, setQuizResult] = useState<{ score: number; total: number } | null>(null);

  // Planner state
  const [plans, setPlans] = useState<StudyPlanResponse[]>([]);
  const [revisions, setRevisions] = useState<RevisionScheduleItem[]>([]);
  const [planGoal, setPlanGoal] = useState("");
  const [planSubjects, setPlanSubjects] = useState("");
  const [dailyHours, setDailyHours] = useState(2);
  const [generatingPlan, setGeneratingPlan] = useState(false);

  // Library state
  const [resources, setResources] = useState<LearningResourceItem[]>([]);
  const [resourceQuery, setResourceQuery] = useState("");

  useEffect(() => {
    setSubTab(initialSubTab);
  }, [initialSubTab]);

  useEffect(() => {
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
  }, [selectedNote, subTab, activeQuiz]);

  const loadNotes = useCallback(async () => {
    setNotesLoading(true);
    try {
      const res = await mobileApi.listNotes(accessToken);
      setNotes(res.items || []);
    } finally {
      setNotesLoading(false);
    }
  }, [accessToken]);

  const loadQuizzes = useCallback(async () => {
    const [listRes, optRes] = await Promise.allSettled([
      mobileApi.listQuizzes(accessToken),
      mobileApi.getQuizOptions(accessToken),
    ]);
    if (listRes.status === "fulfilled") setQuizzes(listRes.value.quizzes || []);
    if (optRes.status === "fulfilled") {
      setQuizQuota({
        used: optRes.value.quizzes_used_today,
        max: optRes.value.quizzes_max_today,
        maxQuestions: optRes.value.max_questions,
      });
    }
  }, [accessToken]);

  const loadPlanner = useCallback(async () => {
    const [p, r] = await Promise.allSettled([
      mobileApi.listStudyPlans(accessToken),
      mobileApi.getRevisionSchedule(accessToken),
    ]);
    if (p.status === "fulfilled") setPlans(p.value.plans || []);
    if (r.status === "fulfilled") setRevisions(r.value.items || []);
  }, [accessToken]);

  const loadResources = useCallback(
    async (query?: string) => {
      const res = await mobileApi.listResources(accessToken, query);
      setResources(res.items || []);
    },
    [accessToken],
  );

  useEffect(() => {
    if (subTab === "notes") loadNotes().catch(() => {});
    else if (subTab === "quizzes") loadQuizzes().catch(() => {});
    else if (subTab === "planner") loadPlanner().catch(() => {});
    else if (subTab === "library") loadResources(resourceQuery).catch(() => {});
  }, [subTab, loadNotes, loadQuizzes, loadPlanner, loadResources, resourceQuery]);

  useEffect(() => {
    if (subTab !== "notes") return;
    const hasPending = notes.some((n) => n.status === "processing" || n.status === "pending");
    if (!hasPending) return;
    const timer = setInterval(() => {
      mobileApi
        .listNotes(accessToken)
        .then((res) => setNotes(res.items || []))
        .catch(() => {});
    }, 5000);
    return () => clearInterval(timer);
  }, [subTab, notes, accessToken]);

  const handleUploadNote = async () => {
    const picked = await DocumentPicker.getDocumentAsync({
      type: [
        "application/pdf",
        "text/plain",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "image/*",
      ],
      copyToCacheDirectory: true,
    });
    if (picked.canceled || !picked.assets?.[0]) return;
    const asset = picked.assets[0];
    setUploadingNote(true);
    try {
      await mobileApi.uploadNote(accessToken, {
        uri: asset.uri,
        name: asset.name || `note-${Date.now()}.pdf`,
        type: asset.mimeType || "application/pdf",
      });
      await loadNotes();
    } catch (err) {
      Alert.alert("Upload failed", getFriendlyErrorMessage(err, "Could not upload note."));
    } finally {
      setUploadingNote(false);
    }
  };

  const handleGenerateQuiz = async () => {
    if (!quizTopic.trim()) return;
    setGeneratingQuiz(true);
    try {
      const q = await mobileApi.generateQuiz(accessToken, {
        topic: quizTopic.trim(),
        difficulty: quizDifficulty,
        question_count: quizCount,
      });
      setQuizTopic("");
      setActiveQuiz(q);
      setAnswers({});
      setFeedback({});
      setQuizResult(null);
      await loadQuizzes();
    } catch (err) {
      Alert.alert("Quiz Error", getFriendlyErrorMessage(err));
    } finally {
      setGeneratingQuiz(false);
    }
  };

  const handleSelectOption = async (quizId: string, questionId: string, optionIdx: number) => {
    setAnswers((prev) => ({ ...prev, [questionId]: optionIdx }));
    try {
      const fb = await mobileApi.checkQuizAnswer(accessToken, quizId, {
        question_id: questionId,
        selected_index: optionIdx,
      });
      setFeedback((prev) => ({ ...prev, [questionId]: fb }));
    } catch {
      // Optional live feedback
    }
  };

  const handleSubmitQuiz = async () => {
    if (!activeQuiz) return;
    try {
      const res = await mobileApi.submitQuizAttempt(accessToken, activeQuiz.id, answers);
      setQuizResult(res);
    } catch (err) {
      Alert.alert("Submit failed", getFriendlyErrorMessage(err));
    }
  };

  const handleGeneratePlan = async () => {
    if (!planGoal.trim()) return;
    setGeneratingPlan(true);
    try {
      const subjects = planSubjects
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      await mobileApi.generateStudyPlan(accessToken, {
        goal: planGoal.trim(),
        subjects: subjects.length > 0 ? subjects : undefined,
        daily_hours: dailyHours,
      });
      setPlanGoal("");
      setPlanSubjects("");
      await loadPlanner();
    } catch (err) {
      Alert.alert("Planner Error", getFriendlyErrorMessage(err));
    } finally {
      setGeneratingPlan(false);
    }
  };

  const filteredNotes = notes.filter((n) =>
    noteFilter === "all" ? true : n.status === noteFilter,
  );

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

      <ScrollView contentContainerStyle={styles.content}>
        {subTab === "notes" && (
          <>
            <Pressable
              onPress={handleUploadNote}
              disabled={uploadingNote}
              style={styles.primaryBtn}
            >
              {uploadingNote ? (
                <ActivityIndicator color={COLORS.white} />
              ) : (
                <>
                  <Ionicons name="cloud-upload" size={18} color={COLORS.white} />
                  <Text style={styles.primaryBtnText}>Upload Study Note (PDF / DOCX / Image)</Text>
                </>
              )}
            </Pressable>

            <View style={styles.row}>
              {(["all", "ready", "processing", "failed"] as const).map((f) => (
                <Pressable
                  key={f}
                  onPress={() => setNoteFilter(f)}
                  style={[styles.chip, noteFilter === f && styles.chipActive]}
                >
                  <Text style={styles.chipText}>{f}</Text>
                </Pressable>
              ))}
            </View>

            {notesLoading ? (
              <ActivityIndicator color={COLORS.primary} style={{ marginTop: 20 }} />
            ) : filteredNotes.length === 0 ? (
              <Text style={styles.emptyText}>No study notes found.</Text>
            ) : (
              filteredNotes.map((n) => (
                <Pressable key={n.id} onPress={() => setSelectedNote(n)} style={styles.card}>
                  <View style={styles.cardTop}>
                    <Text style={styles.cardTitle} numberOfLines={2}>
                      {n.title}
                    </Text>
                    <Text style={styles.badge}>{n.status}</Text>
                  </View>
                  {n.summary ? (
                    <Text style={styles.cardSub} numberOfLines={3}>
                      {n.summary}
                    </Text>
                  ) : null}
                  <View style={styles.cardActions}>
                    <Pressable
                      onPress={() =>
                        onAskTutor(`Summarize and quiz me on my study note: "${n.title}"`)
                      }
                    >
                      <Text style={styles.actionLink}>Ask Tutor</Text>
                    </Pressable>
                    {n.status === "failed" && (
                      <Pressable
                        onPress={() =>
                          mobileApi
                            .retryNote(accessToken, n.id)
                            .then(loadNotes)
                            .catch((e) => Alert.alert("Error", getFriendlyErrorMessage(e)))
                        }
                      >
                        <Text style={styles.actionLink}>Retry</Text>
                      </Pressable>
                    )}
                    <Pressable
                      onPress={() => mobileApi.deleteNote(accessToken, n.id).then(loadNotes)}
                    >
                      <Text style={[styles.actionLink, { color: COLORS.danger }]}>Delete</Text>
                    </Pressable>
                  </View>
                </Pressable>
              ))
            )}
          </>
        )}

        {subTab === "quizzes" && (
          <>
            {activeQuiz ? (
              <View style={styles.card}>
                <View style={styles.cardTop}>
                  <Text style={styles.cardTitle}>{activeQuiz.topic}</Text>
                  <Pressable onPress={() => setActiveQuiz(null)}>
                    <Text style={styles.actionLink}>All Quizzes</Text>
                  </Pressable>
                </View>
                {quizResult ? (
                  <View style={styles.resultBanner}>
                    <Text style={styles.resultText}>
                      Score: {quizResult.score} / {quizResult.total}
                    </Text>
                  </View>
                ) : null}
                {activeQuiz.questions.map((q, idx) => {
                  const fb = feedback[q.id];
                  return (
                    <View key={q.id} style={styles.questionBox}>
                      <Text style={styles.questionText}>
                        {idx + 1}. {q.question}
                      </Text>
                      {q.options.map((opt, optIdx) => {
                        const selected = answers[q.id] === optIdx;
                        return (
                          <Pressable
                            key={optIdx}
                            onPress={() => handleSelectOption(activeQuiz.id, q.id, optIdx)}
                            style={[styles.optionBtn, selected && styles.optionBtnSelected]}
                          >
                            <Text style={styles.optionText}>{opt}</Text>
                          </Pressable>
                        );
                      })}
                      {fb ? (
                        <View style={{ gap: 4 }}>
                          <Text
                            style={[
                              styles.feedbackText,
                              {
                                color: fb.correct ? COLORS.success : COLORS.danger,
                              },
                            ]}
                          >
                            {fb.correct ? "Correct! " : `Correct: ${fb.correct_answer}. `}
                            {fb.explanation}
                          </Text>
                          {!fb.correct && (
                            <Pressable
                              onPress={() =>
                                onAskTutor(`Explain this quiz question step-by-step: ${q.question}`)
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
                <Pressable onPress={handleSubmitQuiz} style={styles.primaryBtn}>
                  <Text style={styles.primaryBtnText}>Submit Quiz Attempt</Text>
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
                    placeholderTextColor="#94a3b8"
                    style={styles.input}
                  />
                  <View style={styles.row}>
                    {["easy", "medium", "hard"].map((d) => (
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
                    {[3, 5, 10]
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
                    disabled={generatingQuiz}
                    style={styles.primaryBtn}
                  >
                    <Text style={styles.primaryBtnText}>
                      {generatingQuiz ? "Generating…" : `Create ${quizCount}-Question Quiz`}
                    </Text>
                  </Pressable>
                </View>

                {quizzes.map((q) => (
                  <Pressable
                    key={q.id}
                    onPress={() => {
                      setActiveQuiz(q);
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
                        onPress={() => mobileApi.deleteQuiz(accessToken, q.id).then(loadQuizzes)}
                      >
                        <Ionicons name="trash-outline" size={15} color={COLORS.danger} />
                      </Pressable>
                    </View>
                  </Pressable>
                ))}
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
                placeholderTextColor="#94a3b8"
                style={styles.input}
              />
              <TextInput
                value={planSubjects}
                onChangeText={setPlanSubjects}
                placeholder="Subjects comma-separated (optional)"
                placeholderTextColor="#94a3b8"
                style={styles.input}
              />
              <View style={styles.row}>
                {[1, 2, 3, 4].map((h) => (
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
                disabled={generatingPlan}
                style={styles.primaryBtn}
              >
                <Text style={styles.primaryBtnText}>
                  {generatingPlan ? "Building Plan…" : "Generate Study Plan"}
                </Text>
              </Pressable>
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

            {plans.map((p) => {
              const done = p.items.filter((x) => x.completed).length;
              const pct = p.items.length > 0 ? Math.round((done / p.items.length) * 100) : 0;
              return (
                <View key={p.id} style={styles.card}>
                  <View style={styles.cardTop}>
                    <Text style={styles.cardTitle}>{p.goal}</Text>
                    <Pressable
                      onPress={() => mobileApi.deleteStudyPlan(accessToken, p.id).then(loadPlanner)}
                    >
                      <Ionicons name="trash-outline" size={16} color={COLORS.danger} />
                    </Pressable>
                  </View>
                  <Text style={styles.cardSub}>
                    {done}/{p.items.length} tasks complete ({pct}%)
                  </Text>
                  <View style={styles.progressTrack}>
                    <View
                      style={[
                        styles.progressFill,
                        { width: `${pct}%`, backgroundColor: COLORS.success },
                      ]}
                    />
                  </View>
                  {p.items.map((item) => (
                    <Pressable
                      key={item.id}
                      onPress={() =>
                        mobileApi
                          .toggleStudyPlanItem(accessToken, item.id, !item.completed)
                          .then(loadPlanner)
                      }
                      style={styles.planItemRow}
                    >
                      <Ionicons
                        name={item.completed ? "checkbox" : "square-outline"}
                        size={18}
                        color={item.completed ? COLORS.success : COLORS.textMuted}
                      />
                      <Text style={[styles.planItemText, item.completed && styles.planItemDone]}>
                        {item.subject}: {item.topic} ({item.duration_minutes}m)
                      </Text>
                    </Pressable>
                  ))}
                </View>
              );
            })}
          </>
        )}

        {subTab === "library" && (
          <>
            <View style={styles.searchRow}>
              <TextInput
                value={resourceQuery}
                onChangeText={setResourceQuery}
                placeholder="Search curriculum library..."
                placeholderTextColor="#94a3b8"
                style={[styles.input, { flex: 1 }]}
              />
              <Pressable onPress={() => loadResources(resourceQuery)} style={styles.searchBtn}>
                <Ionicons name="search" size={18} color={COLORS.white} />
              </Pressable>
            </View>
            {resources.length === 0 ? (
              <Text style={styles.emptyText}>No curriculum resources found.</Text>
            ) : (
              resources.map((r) => (
                <Pressable
                  key={r.id}
                  onPress={async () => {
                    try {
                      const dl = await mobileApi.getResourceDownloadUrl(accessToken, r.id);
                      if (dl.url) await WebBrowser.openBrowserAsync(dl.url);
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
            )}
          </>
        )}
      </ScrollView>

      {/* Note Details Modal */}
      <Modal
        visible={Boolean(selectedNote)}
        transparent
        animationType="fade"
        onRequestClose={() => setSelectedNote(null)}
      >
        <View style={styles.overlay}>
          <View style={styles.dialog}>
            <Text style={styles.cardTitle}>{selectedNote?.title}</Text>
            <Text style={styles.badge}>{selectedNote?.status}</Text>
            <Text style={styles.cardSub}>
              {selectedNote?.summary || "No summary generated yet."}
            </Text>
            <View style={styles.dialogActions}>
              <Pressable onPress={() => setSelectedNote(null)}>
                <Text style={styles.actionLink}>Close</Text>
              </Pressable>
              <Pressable
                onPress={() => {
                  const t = selectedNote?.title || "";
                  setSelectedNote(null);
                  onAskTutor(`Explain key concepts from my note: "${t}"`);
                }}
                style={styles.primaryBtn}
              >
                <Text style={styles.primaryBtnText}>Ask AI Tutor</Text>
              </Pressable>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: COLORS.bg },
  tabStrip: {
    flexDirection: "row",
    backgroundColor: COLORS.surface,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
    paddingHorizontal: 10,
    paddingVertical: 8,
    gap: 6,
  },
  subTab: { flex: 1, paddingVertical: 8, alignItems: "center", borderRadius: 10 },
  subTabActive: { backgroundColor: COLORS.primarySoft },
  subTabText: { fontSize: 12, fontWeight: "700", color: COLORS.textMuted },
  subTabTextActive: { color: COLORS.primary },
  content: { padding: 14, gap: 12, paddingBottom: 28 },
  primaryBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    backgroundColor: COLORS.primary,
    borderRadius: 12,
    paddingVertical: 12,
    paddingHorizontal: 14,
  },
  primaryBtnText: { color: COLORS.white, fontSize: 13, fontWeight: "700" },
  card: {
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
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
  cardTitle: { fontSize: 14, fontWeight: "700", color: COLORS.text, flex: 1 },
  cardSub: { fontSize: 12, color: COLORS.textSecondary },
  badge: {
    alignSelf: "flex-start",
    fontSize: 11,
    fontWeight: "700",
    color: COLORS.primary,
    backgroundColor: COLORS.primarySoft,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
  },
  cardActions: { flexDirection: "row", gap: 16, marginTop: 4 },
  actionLink: { fontSize: 12, fontWeight: "700", color: COLORS.primary },
  emptyText: {
    textAlign: "center",
    fontSize: 13,
    color: COLORS.textMuted,
    marginTop: 24,
  },
  input: {
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.bg,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 13,
    color: COLORS.text,
  },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: {
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 6,
  },
  chipActive: {
    backgroundColor: COLORS.primarySoft,
    borderColor: COLORS.primary,
  },
  chipText: { fontSize: 12, fontWeight: "600", color: COLORS.text },
  questionBox: {
    gap: 6,
    paddingVertical: 8,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  questionText: { fontSize: 13, fontWeight: "700", color: COLORS.text },
  optionBtn: {
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    borderRadius: 10,
    padding: 10,
  },
  optionBtnSelected: {
    borderColor: COLORS.primary,
    backgroundColor: COLORS.primarySoft,
  },
  optionText: { fontSize: 13, color: COLORS.text },
  feedbackText: { fontSize: 12, marginTop: 4 },
  resultBanner: {
    backgroundColor: COLORS.successSoft,
    padding: 10,
    borderRadius: 10,
  },
  resultText: { fontSize: 14, fontWeight: "800", color: COLORS.success },
  progressTrack: {
    height: 6,
    backgroundColor: COLORS.surfaceMuted,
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
  planItemText: { fontSize: 13, color: COLORS.text, flex: 1 },
  planItemDone: { textDecorationLine: "line-through", color: COLORS.textMuted },
  searchRow: { flexDirection: "row", gap: 8 },
  searchBtn: {
    backgroundColor: COLORS.primary,
    borderRadius: 10,
    paddingHorizontal: 14,
    justifyContent: "center",
    alignItems: "center",
  },
  overlay: {
    flex: 1,
    backgroundColor: "rgba(31,25,20,0.5)",
    justifyContent: "center",
    padding: 20,
  },
  dialog: {
    backgroundColor: COLORS.surface,
    borderRadius: 16,
    padding: 18,
    gap: 10,
  },
  dialogActions: {
    flexDirection: "row",
    justifyContent: "flex-end",
    alignItems: "center",
    gap: 12,
    marginTop: 6,
  },
});
