import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  BackHandler,
  FlatList,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  Share,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import * as Clipboard from "expo-clipboard";
import * as DocumentPicker from "expo-document-picker";
import * as ImagePicker from "expo-image-picker";
import * as Speech from "expo-speech";
import * as WebBrowser from "expo-web-browser";
import { Ionicons } from "@expo/vector-icons";
import { ChatMessageItem, MessageAttachment, mobileApi, ThreadSummary } from "../api/client";
import { RichMessageText } from "../components/RichMessageText";
import { SITE_LINKS } from "../config/siteLinks";
import { getFriendlyErrorMessage } from "../lib/errors";
import { COLORS } from "../theme/colors";

interface TutorScreenProps {
  accessToken: string;
  initialThreadId?: string | null;
  prefillPrompt?: string | null;
  onConsumedPrefill?: () => void;
  onOpenBilling?: () => void;
}

const TOOL_LABELS: Record<string, string> = {
  searchCurriculumNotes: "Checking curriculum notes…",
  searchWeb: "Searching verified web sources…",
  searchWikipedia: "Checking encyclopedia…",
  fetchUrl: "Reading webpage…",
  evaluateCode: "Verifying calculation…",
  solveSymbolicMath: "Verifying math with SymPy…",
  balanceChemicalEquation: "Balancing chemical equation…",
  convertUnits: "Verifying unit conversion…",
  computeNumerical: "Computing statistics…",
};

function parseApiMessage(raw: Record<string, unknown>, idx: number): ChatMessageItem {
  const parts = Array.isArray(raw.parts) ? raw.parts : [];
  let attachment: MessageAttachment | undefined;
  for (const p of parts) {
    if (p && typeof p === "object") {
      const part = p as Record<string, unknown>;
      if (part.type === "file" && typeof part.url === "string") {
        attachment = {
          filename: String(part.filename || "attachment"),
          url: part.url,
          contentType: typeof part.contentType === "string" ? part.contentType : undefined,
        };
        break;
      }
    }
  }
  return {
    id: String(raw.id || `msg-${idx}`),
    role: raw.role === "user" || raw.role === "system" ? raw.role : "assistant",
    content: String(raw.content || ""),
    attachment,
  };
}

export function TutorScreen({
  accessToken,
  initialThreadId,
  prefillPrompt,
  onConsumedPrefill,
  onOpenBilling,
}: TutorScreenProps) {
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(initialThreadId ?? null);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [totalMessages, setTotalMessages] = useState(0);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [input, setInput] = useState("");
  const [attachment, setAttachment] = useState<MessageAttachment | null>(null);
  const [uploading, setUploading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [streaming, setStreaming] = useState(false);
  const [toolStatus, setToolStatus] = useState<string | null>(null);
  const [quotaError, setQuotaError] = useState<string | null>(null);
  const [threadsModalOpen, setThreadsModalOpen] = useState(false);
  const [threadSearch, setThreadSearch] = useState("");
  const [renameOpen, setRenameOpen] = useState(false);
  const [renameTitle, setRenameTitle] = useState("");
  const [renameSubject, setRenameSubject] = useState("");
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editingText, setEditingText] = useState("");
  const [escalateOpen, setEscalateOpen] = useState(false);
  const [escalateReason, setEscalateReason] = useState("");
  const [teacherEmail, setTeacherEmail] = useState("");
  const [escalating, setEscalating] = useState(false);
  const [expandedThinking, setExpandedThinking] = useState<Record<string, boolean>>({});
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);
  const [listening, setListening] = useState(false);
  const abortRef = useRef<(() => void) | null>(null);
  const recognitionRef = useRef<{ stop: () => void } | null>(null);
  const composerInputRef = useRef<React.ComponentRef<typeof TextInput> | null>(null);

  useEffect(() => {
    if (initialThreadId) setActiveThreadId(initialThreadId);
  }, [initialThreadId]);

  useEffect(() => {
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      if (threadsModalOpen) {
        setThreadsModalOpen(false);
        return true;
      }
      if (renameOpen) {
        setRenameOpen(false);
        return true;
      }
      if (editingMessageId) {
        setEditingMessageId(null);
        return true;
      }
      if (escalateOpen) {
        setEscalateOpen(false);
        return true;
      }
      return false;
    });
    return () => sub.remove();
  }, [threadsModalOpen, renameOpen, editingMessageId, escalateOpen]);

  useEffect(() => {
    if (prefillPrompt) {
      setInput(prefillPrompt);
      onConsumedPrefill?.();
    }
  }, [prefillPrompt, onConsumedPrefill]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const res = await mobileApi.listThreads(accessToken);
        if (!active) return;
        const items = res.items || [];
        if (items.length > 0) {
          setThreads(items);
          setActiveThreadId((prev) => prev || items[0].id);
        } else {
          const created = await mobileApi.createThread(accessToken, {
            title: "New Study Session",
          });
          if (!active) return;
          setThreads([created]);
          setActiveThreadId(created.id);
        }
      } catch (err) {
        if (active) {
          Alert.alert("Error", getFriendlyErrorMessage(err));
        }
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
      abortRef.current?.();
      recognitionRef.current?.stop();
      Speech.stop();
    };
  }, [accessToken]);

  useEffect(() => {
    if (!activeThreadId) return;
    let active = true;
    mobileApi
      .listMessages(accessToken, activeThreadId, 40, 0)
      .then((res) => {
        if (!active) return;
        const items = (res.items || []).map(parseApiMessage);
        setMessages(items);
        setTotalMessages(res.total ?? items.length);
      })
      .catch(() => {
        if (active) {
          setMessages([]);
          setTotalMessages(0);
        }
      });
    return () => {
      active = false;
    };
  }, [accessToken, activeThreadId]);

  const handleLoadOlder = async () => {
    if (!activeThreadId || loadingOlder || messages.length >= totalMessages) return;
    setLoadingOlder(true);
    try {
      const res = await mobileApi.listMessages(accessToken, activeThreadId, 40, messages.length);
      const older = (res.items || []).map(parseApiMessage);
      setMessages((prev) => [...older, ...prev]);
    } catch (err) {
      Alert.alert("Error", getFriendlyErrorMessage(err));
    } finally {
      setLoadingOlder(false);
    }
  };

  const handleNewSession = async () => {
    try {
      const created = await mobileApi.createThread(accessToken, {
        title: "New Study Session",
      });
      setThreads((prev) => [created, ...prev]);
      setActiveThreadId(created.id);
      setMessages([]);
      setTotalMessages(0);
      setThreadsModalOpen(false);
    } catch (err) {
      Alert.alert("Error", getFriendlyErrorMessage(err));
    }
  };

  const handleDeleteThread = async (id: string) => {
    try {
      await mobileApi.deleteThread(accessToken, id);
      setThreads((prev) => {
        const next = prev.filter((t) => t.id !== id);
        if (activeThreadId === id) {
          setActiveThreadId(next[0]?.id ?? null);
          if (next.length === 0) setMessages([]);
        }
        return next;
      });
    } catch (err) {
      Alert.alert("Error", getFriendlyErrorMessage(err));
    }
  };

  const handleSaveThreadRename = async () => {
    if (!activeThreadId) return;
    try {
      const updated = await mobileApi.updateThread(accessToken, activeThreadId, {
        title: renameTitle.trim() || undefined,
        subject: renameSubject.trim() || undefined,
      });
      setThreads((prev) => prev.map((t) => (t.id === activeThreadId ? { ...t, ...updated } : t)));
      setRenameOpen(false);
    } catch (err) {
      Alert.alert("Error", getFriendlyErrorMessage(err));
    }
  };

  const uploadFile = async (uri: string, name: string, type: string) => {
    setUploading(true);
    try {
      const uploaded = await mobileApi.uploadChatAttachment(accessToken, {
        uri,
        name,
        type,
      });
      setAttachment({
        filename: uploaded.filename,
        url: uploaded.url,
        contentType: uploaded.content_type || type,
      });
    } catch (err) {
      Alert.alert("Upload failed", getFriendlyErrorMessage(err, "Could not upload attachment."));
    } finally {
      setUploading(false);
    }
  };

  const handlePickDocument = async () => {
    const res = await DocumentPicker.getDocumentAsync({
      type: [
        "application/pdf",
        "text/plain",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "image/*",
      ],
      copyToCacheDirectory: true,
    });
    if (res.canceled || !res.assets?.[0]) return;
    const asset = res.assets[0];
    await uploadFile(
      asset.uri,
      asset.name || `document-${Date.now()}`,
      asset.mimeType || "application/octet-stream",
    );
  };

  const handlePickImage = async (fromCamera: boolean) => {
    const perm = fromCamera
      ? await ImagePicker.requestCameraPermissionsAsync()
      : await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) {
      Alert.alert("Permission needed", "Allow camera/photo access to attach images.");
      return;
    }
    const result = fromCamera
      ? await ImagePicker.launchCameraAsync({ quality: 0.85 })
      : await ImagePicker.launchImageLibraryAsync({
          mediaTypes: ["images"],
          quality: 0.85,
        });
    if (result.canceled || !result.assets?.[0]) return;
    const asset = result.assets[0];
    await uploadFile(
      asset.uri,
      asset.fileName || `photo-${Date.now()}.jpg`,
      asset.mimeType || "image/jpeg",
    );
  };

  const sendPrompt = (text: string, currentAttachment?: MessageAttachment) => {
    if (!activeThreadId || streaming) return;
    const isFirstTurn = messages.length === 0;
    const userMsg: ChatMessageItem = {
      id: `user-${Date.now()}`,
      role: "user",
      content: text || (currentAttachment ? `Uploaded ${currentAttachment.filename}` : ""),
      attachment: currentAttachment,
    };
    const assistantId = `assistant-${Date.now()}`;

    setQuotaError(null);
    setMessages((prev) => [
      ...prev,
      userMsg,
      { id: assistantId, role: "assistant", content: "", thinking: "" },
    ]);
    setStreaming(true);
    setToolStatus("Thinking…");

    abortRef.current = mobileApi.streamChatMessage(
      accessToken,
      activeThreadId,
      userMsg.content,
      (event) => {
        if (event.type === "tool-status" || event.type === "step-start") {
          const label =
            (event.type === "tool-status" && event.message) ||
            (event.toolName && TOOL_LABELS[event.toolName]) ||
            `Running ${event.toolName || "study tool"}…`;
          setToolStatus(label);
        } else if (event.type === "reasoning" && event.text) {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId ? { ...m, thinking: `${m.thinking || ""}${event.text}` } : m,
            ),
          );
        } else if (event.type === "text-delta") {
          setToolStatus(null);
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId ? { ...m, content: m.content + event.textDelta } : m,
            ),
          );
        } else if (event.type === "sources") {
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantId ? { ...m, sources: event.sources } : m)),
          );
        } else if (event.type === "error") {
          setToolStatus(null);
          setStreaming(false);
          if (event.errorText?.toLowerCase().includes("limit")) {
            setQuotaError(event.errorText);
          }
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId
                ? {
                    ...m,
                    content: m.content || event.errorText || "Could not reach tutor.",
                  }
                : m,
            ),
          );
        } else if (event.type === "done") {
          setToolStatus(null);
          setStreaming(false);
          if (isFirstTurn && activeThreadId) {
            mobileApi
              .generateThreadTitle(accessToken, activeThreadId)
              .then((updated) => {
                setThreads((prev) =>
                  prev.map((t) => (t.id === activeThreadId ? { ...t, ...updated } : t)),
                );
              })
              .catch(() => {});
          }
        }
      },
      currentAttachment,
    );
  };

  const handleSend = () => {
    const text = input.trim();
    if ((!text && !attachment) || !activeThreadId || streaming || uploading) return;
    const att = attachment || undefined;
    setInput("");
    setAttachment(null);
    sendPrompt(text, att);
  };

  const handleFeedback = async (msgId: string, rating: "up" | "down") => {
    if (!activeThreadId) return;
    setMessages((prev) => prev.map((m) => (m.id === msgId ? { ...m, feedback: rating } : m)));
    await mobileApi.sendFeedback(accessToken, activeThreadId, msgId, rating).catch(() => {});
  };

  const handleSaveEditedMessage = async () => {
    if (!activeThreadId || !editingMessageId || !editingText.trim()) return;
    const msgId = editingMessageId;
    const nextContent = editingText.trim();
    setEditingMessageId(null);
    try {
      await mobileApi.editMessage(accessToken, activeThreadId, msgId, nextContent);
      const idx = messages.findIndex((m) => m.id === msgId);
      if (idx >= 0) {
        setMessages((prev) => prev.slice(0, idx));
      }
      sendPrompt(nextContent);
    } catch (err) {
      Alert.alert("Error", getFriendlyErrorMessage(err));
    }
  };

  const handleDeleteMessage = async (msgId: string) => {
    if (!activeThreadId) return;
    try {
      await mobileApi.deleteMessage(accessToken, activeThreadId, msgId);
      setMessages((prev) => prev.filter((m) => m.id !== msgId));
    } catch (err) {
      Alert.alert("Error", getFriendlyErrorMessage(err));
    }
  };

  const handleExport = async () => {
    if (messages.length === 0) return;
    const title = activeThread?.title || "GilaniAI Study Session";
    const body = messages
      .map((m) => `${m.role === "user" ? "Student" : "GilaniAI"}:\n${m.content}`)
      .join("\n\n---\n\n");
    await Share.share({ title, message: `# ${title}\n\n${body}` });
  };

  const handleEscalate = async () => {
    if (!activeThreadId) return;
    setEscalating(true);
    try {
      await mobileApi.escalateThread(accessToken, activeThreadId, {
        reason: escalateReason.trim() || undefined,
        teacher_email: teacherEmail.trim() || undefined,
      });
      setEscalateOpen(false);
      setEscalateReason("");
      setTeacherEmail("");
      Alert.alert("Submitted", "Your conversation was sent for teacher review.");
    } catch (err) {
      Alert.alert("Error", getFriendlyErrorMessage(err));
    } finally {
      setEscalating(false);
    }
  };

  const activeThread = threads.find((t) => t.id === activeThreadId);
  const filteredThreads = threads.filter((t) =>
    (t.title || "New Study Session").toLowerCase().includes(threadSearch.trim().toLowerCase()),
  );

  return (
    <View style={styles.root}>
      <View style={styles.header}>
        <Pressable onPress={() => setThreadsModalOpen(true)} style={styles.headerLeft}>
          <Ionicons name="menu" size={20} color={COLORS.text} />
          <View style={styles.flex}>
            <Text style={styles.headerTitle} numberOfLines={1}>
              {activeThread?.title || "AI Study Tutor"}
            </Text>
            {activeThread?.subject ? (
              <Text style={styles.headerSub} numberOfLines={1}>
                {activeThread.subject}
              </Text>
            ) : null}
          </View>
        </Pressable>
        <View style={styles.headerActions}>
          <Pressable
            onPress={() => {
              setRenameTitle(activeThread?.title || "");
              setRenameSubject(activeThread?.subject || "");
              setRenameOpen(true);
            }}
            style={styles.iconBtn}
          >
            <Ionicons name="pencil-outline" size={17} color={COLORS.textSecondary} />
          </Pressable>
          <Pressable onPress={handleExport} style={styles.iconBtn}>
            <Ionicons name="share-outline" size={18} color={COLORS.textSecondary} />
          </Pressable>
          <Pressable onPress={() => setEscalateOpen(true)} style={styles.teacherBtn}>
            <Ionicons name="school-outline" size={15} color={COLORS.primary} />
            <Text style={styles.teacherBtnText}>Teacher</Text>
          </Pressable>
          <Pressable onPress={handleNewSession} style={styles.newBtn}>
            <Ionicons name="add" size={16} color={COLORS.white} />
          </Pressable>
        </View>
      </View>

      {quotaError ? (
        <Pressable onPress={onOpenBilling} style={styles.quotaBanner}>
          <Ionicons name="alert-circle" size={16} color={COLORS.warning} />
          <Text style={styles.quotaBannerText}>{quotaError}</Text>
          <Text style={styles.quotaUpgrade}>Upgrade</Text>
        </Pressable>
      ) : null}

      {loading ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={COLORS.primary} />
        </View>
      ) : (
        <KeyboardAvoidingView
          behavior={Platform.OS === "ios" ? "padding" : undefined}
          style={styles.flex}
        >
          <FlatList
            data={messages}
            keyExtractor={(item) => item.id}
            contentContainerStyle={styles.listContent}
            ListHeaderComponent={
              messages.length < totalMessages ? (
                <Pressable
                  onPress={handleLoadOlder}
                  disabled={loadingOlder}
                  style={styles.loadOlderBtn}
                >
                  <Text style={styles.loadOlderText}>
                    {loadingOlder ? "Loading older…" : "Load older messages"}
                  </Text>
                </Pressable>
              ) : undefined
            }
            ListEmptyComponent={
              <View style={styles.emptyBox}>
                <Ionicons name="sparkles" size={32} color={COLORS.primary} />
                <Text style={styles.emptyTitle}>
                  Ready when you are. What concept are we revising?
                </Text>
                <Text style={styles.emptySub}>
                  Attach a past paper photo, upload PDF notes, or ask any syllabus question.
                </Text>
              </View>
            }
            renderItem={({ item, index }) => {
              const isLastStreaming = streaming && index === messages.length - 1;
              const isPersisted = !item.id.startsWith("user-") && !item.id.startsWith("assistant-");
              return (
                <View
                  style={[
                    styles.bubble,
                    item.role === "user" ? styles.userBubble : styles.aiBubble,
                  ]}
                >
                  {item.attachment ? (
                    <View style={styles.attachChip}>
                      <Ionicons
                        name="attach"
                        size={13}
                        color={item.role === "user" ? COLORS.white : COLORS.primary}
                      />
                      <Text
                        style={[styles.attachText, item.role === "user" && { color: COLORS.white }]}
                        numberOfLines={1}
                      >
                        {item.attachment.filename}
                      </Text>
                    </View>
                  ) : null}

                  {item.thinking ? (
                    <Pressable
                      onPress={() =>
                        setExpandedThinking((p) => ({
                          ...p,
                          [item.id]: !p[item.id],
                        }))
                      }
                      style={styles.thinkingBox}
                    >
                      <Text style={styles.thinkingToggle}>
                        {expandedThinking[item.id] ? "Hide reasoning ▲" : "View reasoning ▼"}
                      </Text>
                      {expandedThinking[item.id] ? (
                        <Text style={styles.thinkingBody}>{item.thinking}</Text>
                      ) : null}
                    </Pressable>
                  ) : null}

                  <RichMessageText
                    content={item.content}
                    isUser={item.role === "user"}
                    streaming={isLastStreaming}
                  />

                  {item.sources && item.sources.length > 0 ? (
                    <View style={styles.sourcesWrap}>
                      <Text style={styles.sourcesLabel}>Sources</Text>
                      {item.sources.slice(0, 5).map((s, idx) => (
                        <Pressable
                          key={`${item.id}-src-${idx}`}
                          onPress={() => {
                            if (s.url) WebBrowser.openBrowserAsync(s.url);
                          }}
                        >
                          <Text style={styles.sourceLink} numberOfLines={1}>
                            [{idx + 1}] {s.title || s.url || "Curriculum Source"}
                          </Text>
                        </Pressable>
                      ))}
                    </View>
                  ) : null}

                  {item.role === "assistant" && item.content && !isLastStreaming ? (
                    <View style={styles.msgActionRow}>
                      <Pressable
                        onPress={() => {
                          if (speakingMsgId === item.id) {
                            Speech.stop();
                            setSpeakingMsgId(null);
                            return;
                          }
                          Speech.stop();
                          setSpeakingMsgId(item.id);
                          Speech.speak(item.content.replace(/[`*_#$]/g, ""), {
                            onDone: () => setSpeakingMsgId(null),
                            onStopped: () => setSpeakingMsgId(null),
                            onError: () => setSpeakingMsgId(null),
                          });
                        }}
                        style={styles.msgActionBtn}
                      >
                        <Ionicons
                          name={
                            speakingMsgId === item.id
                              ? "volume-mute-outline"
                              : "volume-high-outline"
                          }
                          size={14}
                          color={speakingMsgId === item.id ? COLORS.primary : COLORS.textMuted}
                        />
                        <Text style={styles.copyText}>
                          {speakingMsgId === item.id ? "Stop" : "Listen"}
                        </Text>
                      </Pressable>
                      <Pressable
                        onPress={() => Clipboard.setStringAsync(item.content)}
                        style={styles.msgActionBtn}
                      >
                        <Ionicons name="copy-outline" size={13} color={COLORS.textMuted} />
                        <Text style={styles.copyText}>Copy</Text>
                      </Pressable>
                      {isPersisted && (
                        <>
                          <Pressable
                            onPress={() => handleFeedback(item.id, "up")}
                            style={styles.msgActionBtn}
                          >
                            <Ionicons
                              name={item.feedback === "up" ? "thumbs-up" : "thumbs-up-outline"}
                              size={13}
                              color={item.feedback === "up" ? COLORS.success : COLORS.textMuted}
                            />
                          </Pressable>
                          <Pressable
                            onPress={() => handleFeedback(item.id, "down")}
                            style={styles.msgActionBtn}
                          >
                            <Ionicons
                              name={
                                item.feedback === "down" ? "thumbs-down" : "thumbs-down-outline"
                              }
                              size={13}
                              color={item.feedback === "down" ? COLORS.danger : COLORS.textMuted}
                            />
                          </Pressable>
                        </>
                      )}
                    </View>
                  ) : null}

                  {item.role === "user" && isPersisted && !streaming ? (
                    <View style={styles.userActionRow}>
                      <Pressable
                        onPress={() => {
                          setEditingMessageId(item.id);
                          setEditingText(item.content);
                        }}
                      >
                        <Text style={styles.userActionText}>Edit</Text>
                      </Pressable>
                      <Pressable onPress={() => handleDeleteMessage(item.id)}>
                        <Text style={styles.userActionText}>Delete</Text>
                      </Pressable>
                    </View>
                  ) : null}
                </View>
              );
            }}
          />

          {toolStatus ? (
            <View style={styles.statusPill}>
              <ActivityIndicator size="small" color={COLORS.primary} />
              <Text style={styles.statusText}>{toolStatus}</Text>
            </View>
          ) : null}

          {attachment ? (
            <View style={styles.pendingAttachment}>
              <Ionicons name="document" size={14} color={COLORS.primary} />
              <Text style={styles.pendingAttachmentText} numberOfLines={1}>
                {attachment.filename}
              </Text>
              <Pressable onPress={() => setAttachment(null)}>
                <Ionicons name="close-circle" size={18} color={COLORS.textMuted} />
              </Pressable>
            </View>
          ) : null}

          <View style={styles.composer}>
            <Pressable
              onPress={handlePickDocument}
              disabled={uploading || streaming}
              style={styles.attachBtn}
            >
              {uploading ? (
                <ActivityIndicator size="small" color={COLORS.primary} />
              ) : (
                <Ionicons name="attach" size={20} color={COLORS.textSecondary} />
              )}
            </Pressable>
            <Pressable
              onPress={() => handlePickImage(false)}
              disabled={uploading || streaming}
              style={styles.attachBtn}
            >
              <Ionicons name="image-outline" size={20} color={COLORS.textSecondary} />
            </Pressable>
            <Pressable
              onPress={() => handlePickImage(true)}
              disabled={uploading || streaming}
              style={styles.attachBtn}
            >
              <Ionicons name="camera-outline" size={20} color={COLORS.textSecondary} />
            </Pressable>
            <Pressable
              onPress={() => {
                if (Platform.OS === "web" && typeof window !== "undefined") {
                  const win = window as unknown as {
                    SpeechRecognition?: new () => {
                      continuous: boolean;
                      lang: string;
                      onresult:
                        | ((e: {
                            resultIndex: number;
                            results: ArrayLike<{ isFinal: boolean; 0: { transcript?: string } }>;
                          }) => void)
                        | null;
                      onerror: (() => void) | null;
                      onend: (() => void) | null;
                      start: () => void;
                      stop: () => void;
                    };
                    webkitSpeechRecognition?: new () => {
                      continuous: boolean;
                      lang: string;
                      onresult:
                        | ((e: {
                            resultIndex: number;
                            results: ArrayLike<{ isFinal: boolean; 0: { transcript?: string } }>;
                          }) => void)
                        | null;
                      onerror: (() => void) | null;
                      onend: (() => void) | null;
                      start: () => void;
                      stop: () => void;
                    };
                  };
                  const Ctor = win.SpeechRecognition || win.webkitSpeechRecognition;
                  if (Ctor) {
                    if (listening) {
                      recognitionRef.current?.stop();
                      setListening(false);
                      return;
                    }
                    const rec = new Ctor();
                    rec.continuous = true;
                    rec.lang = "en-US";
                    rec.onresult = (ev) => {
                      let out = "";
                      for (let idx = ev.resultIndex; idx < ev.results.length; idx++) {
                        if (ev.results[idx]?.isFinal) out += ev.results[idx][0]?.transcript ?? "";
                      }
                      const trimmed = out.trim();
                      if (trimmed) {
                        setInput((prev) => (prev ? `${prev.trimEnd()} ${trimmed}` : trimmed));
                      }
                    };
                    rec.onerror = () => setListening(false);
                    rec.onend = () => setListening(false);
                    recognitionRef.current = rec;
                    rec.start();
                    setListening(true);
                    return;
                  }
                }
                composerInputRef.current?.focus();
                Alert.alert(
                  "Voice Dictation",
                  "Tap the microphone icon on your phone's keyboard to dictate your question.",
                );
              }}
              disabled={streaming}
              style={styles.attachBtn}
            >
              <Ionicons
                name={listening ? "mic-off" : "mic-outline"}
                size={20}
                color={listening ? COLORS.danger : COLORS.textSecondary}
              />
            </Pressable>
            <TextInput
              ref={composerInputRef}
              value={input}
              onChangeText={setInput}
              placeholder="Ask GilaniAI..."
              placeholderTextColor="#94a3b8"
              multiline
              style={styles.composerInput}
            />
            <Pressable
              onPress={streaming ? () => abortRef.current?.() : handleSend}
              disabled={!streaming && !input.trim() && !attachment}
              style={[
                styles.sendBtn,
                streaming && styles.stopBtn,
                !streaming && !input.trim() && !attachment && styles.sendDisabled,
              ]}
            >
              <Ionicons name={streaming ? "stop" : "send"} size={16} color={COLORS.white} />
            </Pressable>
          </View>

          <Pressable
            onPress={() => WebBrowser.openBrowserAsync(SITE_LINKS.aiDisclaimerFaq)}
            style={styles.disclaimerWrap}
          >
            <Text style={styles.disclaimerText}>
              GilaniAI can make mistakes. Always verify important formulas.
            </Text>
          </Pressable>
        </KeyboardAvoidingView>
      )}

      {/* Threads Drawer Modal */}
      <Modal
        visible={threadsModalOpen}
        animationType="slide"
        onRequestClose={() => setThreadsModalOpen(false)}
      >
        <View style={styles.modalContainer}>
          <View style={styles.modalHeader}>
            <Text style={styles.modalTitle}>Study Conversations</Text>
            <Pressable onPress={() => setThreadsModalOpen(false)}>
              <Ionicons name="close" size={24} color={COLORS.text} />
            </Pressable>
          </View>
          <TextInput
            value={threadSearch}
            onChangeText={setThreadSearch}
            placeholder="Search conversations..."
            placeholderTextColor="#94a3b8"
            style={styles.searchInput}
          />
          <FlatList
            data={filteredThreads}
            keyExtractor={(t) => t.id}
            contentContainerStyle={{ gap: 8, paddingVertical: 12 }}
            renderItem={({ item }) => (
              <View style={styles.threadRow}>
                <Pressable
                  onPress={() => {
                    setActiveThreadId(item.id);
                    setThreadsModalOpen(false);
                  }}
                  style={[
                    styles.threadSelect,
                    item.id === activeThreadId && styles.threadSelectActive,
                  ]}
                >
                  <Text
                    style={[
                      styles.threadSelectText,
                      item.id === activeThreadId && { color: COLORS.primary },
                    ]}
                    numberOfLines={1}
                  >
                    {item.title || "New Study Session"}
                  </Text>
                </Pressable>
                <Pressable
                  onPress={() => handleDeleteThread(item.id)}
                  style={styles.deleteThreadBtn}
                >
                  <Ionicons name="trash-outline" size={16} color={COLORS.danger} />
                </Pressable>
              </View>
            )}
          />
        </View>
      </Modal>

      {/* Rename / Subject Modal */}
      <Modal
        visible={renameOpen}
        transparent
        animationType="fade"
        onRequestClose={() => setRenameOpen(false)}
      >
        <View style={styles.overlay}>
          <View style={styles.dialog}>
            <Text style={styles.dialogTitle}>Edit Conversation</Text>
            <TextInput
              value={renameTitle}
              onChangeText={setRenameTitle}
              placeholder="Session title"
              placeholderTextColor="#94a3b8"
              style={styles.dialogInput}
            />
            <TextInput
              value={renameSubject}
              onChangeText={setRenameSubject}
              placeholder="Subject (e.g. Chemistry)"
              placeholderTextColor="#94a3b8"
              style={styles.dialogInput}
            />
            <View style={styles.dialogActions}>
              <Pressable onPress={() => setRenameOpen(false)} style={styles.cancelBtn}>
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </Pressable>
              <Pressable onPress={handleSaveThreadRename} style={styles.submitBtn}>
                <Text style={styles.submitBtnText}>Save</Text>
              </Pressable>
            </View>
          </View>
        </View>
      </Modal>

      {/* Edit User Message Modal */}
      <Modal
        visible={Boolean(editingMessageId)}
        transparent
        animationType="fade"
        onRequestClose={() => setEditingMessageId(null)}
      >
        <View style={styles.overlay}>
          <View style={styles.dialog}>
            <Text style={styles.dialogTitle}>Edit & Resend</Text>
            <TextInput
              value={editingText}
              onChangeText={setEditingText}
              multiline
              style={[styles.dialogInput, { minHeight: 80 }]}
            />
            <View style={styles.dialogActions}>
              <Pressable onPress={() => setEditingMessageId(null)} style={styles.cancelBtn}>
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </Pressable>
              <Pressable onPress={handleSaveEditedMessage} style={styles.submitBtn}>
                <Text style={styles.submitBtnText}>Resend</Text>
              </Pressable>
            </View>
          </View>
        </View>
      </Modal>

      {/* Teacher Review Modal */}
      <Modal
        visible={escalateOpen}
        transparent
        animationType="fade"
        onRequestClose={() => setEscalateOpen(false)}
      >
        <View style={styles.overlay}>
          <View style={styles.dialog}>
            <Text style={styles.dialogTitle}>Request Teacher Review</Text>
            <TextInput
              value={teacherEmail}
              onChangeText={setTeacherEmail}
              placeholder="Teacher email (optional)"
              placeholderTextColor="#94a3b8"
              autoCapitalize="none"
              style={styles.dialogInput}
            />
            <TextInput
              value={escalateReason}
              onChangeText={setEscalateReason}
              placeholder="What would you like verified?"
              placeholderTextColor="#94a3b8"
              multiline
              style={[styles.dialogInput, { minHeight: 80 }]}
            />
            <View style={styles.dialogActions}>
              <Pressable onPress={() => setEscalateOpen(false)} style={styles.cancelBtn}>
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </Pressable>
              <Pressable onPress={handleEscalate} disabled={escalating} style={styles.submitBtn}>
                <Text style={styles.submitBtnText}>{escalating ? "Sending…" : "Submit"}</Text>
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
  flex: { flex: 1 },
  center: { flex: 1, justifyContent: "center", alignItems: "center" },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 14,
    paddingVertical: 10,
    backgroundColor: COLORS.surface,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  headerLeft: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    marginRight: 8,
  },
  headerTitle: { fontSize: 15, fontWeight: "700", color: COLORS.text },
  headerSub: { fontSize: 11, color: COLORS.textMuted },
  headerActions: { flexDirection: "row", alignItems: "center", gap: 6 },
  iconBtn: { padding: 5 },
  teacherBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: COLORS.primarySoft,
    paddingHorizontal: 9,
    paddingVertical: 6,
    borderRadius: 8,
  },
  teacherBtnText: { fontSize: 12, fontWeight: "700", color: COLORS.primary },
  newBtn: { backgroundColor: COLORS.primary, padding: 6, borderRadius: 8 },
  quotaBanner: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: COLORS.warningSoft,
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  quotaBannerText: { flex: 1, fontSize: 12, color: COLORS.text },
  quotaUpgrade: { fontSize: 12, fontWeight: "800", color: COLORS.primary },
  listContent: { padding: 14, gap: 12, flexGrow: 1 },
  loadOlderBtn: {
    alignSelf: "center",
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 999,
    paddingHorizontal: 14,
    paddingVertical: 6,
    marginBottom: 4,
  },
  loadOlderText: { fontSize: 12, fontWeight: "600", color: COLORS.primary },
  emptyBox: {
    marginTop: 48,
    alignItems: "center",
    paddingHorizontal: 20,
    gap: 8,
  },
  emptyTitle: {
    fontSize: 16,
    fontWeight: "700",
    color: COLORS.text,
    textAlign: "center",
  },
  emptySub: { fontSize: 13, color: COLORS.textMuted, textAlign: "center" },
  bubble: {
    maxWidth: "90%",
    borderRadius: 16,
    paddingHorizontal: 14,
    paddingVertical: 10,
  },
  userBubble: { alignSelf: "flex-end", backgroundColor: COLORS.primary },
  aiBubble: {
    alignSelf: "flex-start",
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  attachChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    marginBottom: 6,
  },
  attachText: { fontSize: 11, fontWeight: "600", color: COLORS.primary },
  thinkingBox: {
    backgroundColor: COLORS.surfaceMuted,
    borderRadius: 8,
    padding: 8,
    marginBottom: 8,
  },
  thinkingToggle: {
    fontSize: 11,
    fontWeight: "700",
    color: COLORS.textSecondary,
  },
  thinkingBody: { fontSize: 11, color: COLORS.textMuted, marginTop: 4 },
  sourcesWrap: {
    marginTop: 8,
    paddingTop: 8,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
    gap: 4,
  },
  sourcesLabel: { fontSize: 11, fontWeight: "700", color: COLORS.textMuted },
  sourceLink: { fontSize: 11, color: COLORS.primary },
  msgActionRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "flex-end",
    gap: 12,
    marginTop: 8,
  },
  msgActionBtn: { flexDirection: "row", alignItems: "center", gap: 4 },
  copyText: { fontSize: 11, color: COLORS.textMuted },
  userActionRow: {
    flexDirection: "row",
    justifyContent: "flex-end",
    gap: 12,
    marginTop: 6,
  },
  userActionText: {
    fontSize: 11,
    color: COLORS.primaryMutedText,
    fontWeight: "600",
  },
  statusPill: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    alignSelf: "flex-start",
    marginHorizontal: 14,
    marginBottom: 6,
    backgroundColor: COLORS.primarySoft,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 999,
  },
  statusText: { fontSize: 12, color: COLORS.primaryDark, fontWeight: "600" },
  pendingAttachment: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    marginHorizontal: 14,
    marginBottom: 6,
    backgroundColor: COLORS.primarySoft,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 10,
  },
  pendingAttachmentText: {
    flex: 1,
    fontSize: 12,
    fontWeight: "600",
    color: COLORS.primaryDark,
  },
  composer: {
    flexDirection: "row",
    alignItems: "flex-end",
    gap: 6,
    paddingHorizontal: 10,
    paddingTop: 8,
    paddingBottom: 6,
    backgroundColor: COLORS.surface,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  attachBtn: { padding: 8 },
  composerInput: {
    flex: 1,
    maxHeight: 110,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    borderRadius: 14,
    paddingHorizontal: 12,
    paddingVertical: 8,
    fontSize: 14,
    color: COLORS.text,
    backgroundColor: COLORS.bg,
  },
  sendBtn: {
    backgroundColor: COLORS.primary,
    borderRadius: 12,
    padding: 10,
    justifyContent: "center",
    alignItems: "center",
  },
  stopBtn: { backgroundColor: COLORS.danger },
  sendDisabled: { opacity: 0.4 },
  disclaimerWrap: {
    backgroundColor: COLORS.surface,
    paddingBottom: 6,
    alignItems: "center",
  },
  disclaimerText: {
    fontSize: 10,
    color: COLORS.textMuted,
    textDecorationLine: "underline",
  },
  modalContainer: {
    flex: 1,
    backgroundColor: COLORS.bg,
    padding: 16,
    paddingTop: 48,
  },
  modalHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 12,
  },
  modalTitle: { fontSize: 18, fontWeight: "800", color: COLORS.text },
  searchInput: {
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    borderRadius: 12,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
    color: COLORS.text,
  },
  threadRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  threadSelect: {
    flex: 1,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 12,
    padding: 12,
  },
  threadSelectActive: {
    borderColor: COLORS.primary,
    backgroundColor: COLORS.primarySoft,
  },
  threadSelectText: { fontSize: 14, fontWeight: "600", color: COLORS.text },
  deleteThreadBtn: { padding: 10 },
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
  dialogTitle: { fontSize: 16, fontWeight: "700", color: COLORS.text },
  dialogInput: {
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
    color: COLORS.text,
  },
  dialogActions: {
    flexDirection: "row",
    justifyContent: "flex-end",
    gap: 10,
    marginTop: 6,
  },
  cancelBtn: { paddingHorizontal: 14, paddingVertical: 10 },
  cancelBtnText: { fontSize: 13, fontWeight: "600", color: COLORS.textMuted },
  submitBtn: {
    backgroundColor: COLORS.primary,
    borderRadius: 10,
    paddingHorizontal: 16,
    paddingVertical: 10,
  },
  submitBtnText: { fontSize: 13, fontWeight: "700", color: COLORS.white },
});
