import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  BackHandler,
  FlatList,
  Image,
  Keyboard,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  Share,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import * as Clipboard from "expo-clipboard";
import * as DocumentPicker from "expo-document-picker";
import * as ImagePicker from "expo-image-picker";
import * as SecureStore from "expo-secure-store";
import * as Speech from "expo-speech";
import { ExpoSpeechRecognitionModule } from "expo-speech-recognition";
import * as WebBrowser from "expo-web-browser";
import { Feather, Ionicons } from "@expo/vector-icons";
import { formatTextForSpeech } from "@gilaniai/markdown-core";
import { KeyboardAvoidingView } from "react-native-keyboard-controller";
import {
  ChatMessageItem,
  CitationAudit,
  CitationSource,
  MessageAttachment,
  mobileApi,
  ThreadSummary,
  TutorActivityStep,
} from "../api/client";
import { RichMessageText } from "../components/RichMessageText";
import { AttachmentStrip } from "../components/chat/AttachmentStrip";
import { AudioPreviewModal } from "../components/chat/AudioPreviewModal";
import {
  formatFileSize,
  MAX_ATTACHMENTS,
  PendingAttachmentItem,
} from "../components/chat/attachmentTypes";
import { TutorModals } from "../components/tutor/TutorModals";
import { ThinkingShimmer } from "../components/ThinkingShimmer";
import {
  isCurrentStreamEvent,
  isPersistedMessageId,
  mergeOlderMessages,
  reconcileLoadedMessages,
} from "./conversation-recovery.mjs";
import { SITE_LINKS } from "../config/siteLinks";
import { useToast } from "../context/ToastContext";
import { getFriendlyErrorMessage, getFriendlyStreamErrorMessage } from "../lib/errors";
import { formatStreamToolLabel, parseStreamActivity } from "../lib/streamActivity";
import { useResponsiveLayout } from "../lib/responsive";
import { resolveUploadMimeType, TUTOR_PICKER_MIME_TYPES } from "../lib/uploads";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

interface TutorScreenProps {
  accessToken: string;
  isActive?: boolean;
  initialThreadId?: string | null;
  prefillPrompt?: string | null;
  onConsumedPrefill?: () => void;
  onOpenBilling?: () => void;
}

function isImageAttachment(att?: MessageAttachment): boolean {
  if (!att) return false;
  if (att.contentType?.startsWith("image/")) return true;
  return /\.(png|jpe?g|gif|webp|heic|heif|bmp)$/i.test(att.filename || "");
}

function isAudioAttachment(att?: MessageAttachment): boolean {
  if (!att) return false;
  if (att.contentType?.startsWith("audio/")) return true;
  return /\.(wav|mp3|m4a|mp4|webm|ogg|oga|flac|aac)$/i.test(att.filename || "");
}

function getAttachmentExtLabel(att: MessageAttachment): string {
  const name = att.filename || "";
  const match = /\.([a-zA-Z0-9]{1,6})$/.exec(name);
  if (match) return match[1].toUpperCase();
  if (att.contentType === "application/pdf") return "PDF";
  if (att.contentType?.includes("wordprocessingml")) return "DOCX";
  if (att.contentType?.startsWith("text/")) return "TEXT";
  if (att.contentType?.startsWith("audio/")) return "AUDIO";
  if (att.contentType?.startsWith("image/")) return "IMAGE";
  return "DOCUMENT";
}

function getAttachmentCacheKey(url: string): string {
  const pathOnly = url.split("?")[0].replace(/[^a-zA-Z0-9._-]/g, "_");
  return `gilani_att_meta_${pathOnly.slice(-72)}`;
}

async function cacheAttachmentMeta(att: MessageAttachment): Promise<void> {
  if (!att.url) return;
  try {
    await SecureStore.setItemAsync(
      getAttachmentCacheKey(att.url),
      JSON.stringify({
        filename: att.filename,
        contentType: att.contentType,
        previewUrl: att.previewUrl,
      }),
    );
  } catch {
    // Best-effort local metadata cache.
  }
}

async function hydrateMessagesAttachments(
  items: ChatMessageItem[],
  accessToken: string,
): Promise<ChatMessageItem[]> {
  return Promise.all(
    items.map(async (msg) => {
      const source = msg.attachments ?? (msg.attachment ? [msg.attachment] : []);
      if (source.length === 0) return msg;
      const attachments = await Promise.all(
        source.map(async (attachment) => {
          let refreshedUrl = attachment.url;
          if (attachment.fileId) {
            try {
              const renewed = await mobileApi.renewChatAttachmentUrl(
                accessToken,
                attachment.fileId,
              );
              refreshedUrl = renewed.url;
            } catch {
              // Keep the last known URL for this attachment.
            }
          }
          try {
            const raw = await SecureStore.getItemAsync(getAttachmentCacheKey(attachment.url));
            if (!raw) return { ...attachment, url: refreshedUrl };
            const cached = JSON.parse(raw) as Partial<MessageAttachment>;
            const isUuidName = /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(attachment.filename);
            return {
              ...attachment,
              url: refreshedUrl,
              filename: isUuidName && cached.filename ? cached.filename : attachment.filename,
              contentType: attachment.contentType || cached.contentType,
              previewUrl: attachment.previewUrl || cached.previewUrl,
            };
          } catch {
            return { ...attachment, url: refreshedUrl };
          }
        }),
      );
      return { ...msg, attachment: attachments[0], attachments };
    }),
  );
}

function inferContentTypeFromName(filename: string): string | undefined {
  const ext = filename.split(".").pop()?.toLowerCase();
  if (ext === "png") return "image/png";
  if (ext === "jpg" || ext === "jpeg") return "image/jpeg";
  if (ext === "webp") return "image/webp";
  if (ext === "gif") return "image/gif";
  if (ext === "pdf") return "application/pdf";
  if (ext === "docx")
    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
  if (ext === "txt") return "text/plain";
  if (ext === "md" || ext === "markdown") return "text/markdown";
  return undefined;
}

function extractAttachmentsFromParts(parts: unknown): MessageAttachment[] {
  if (!Array.isArray(parts)) return [];
  const list: MessageAttachment[] = [];
  for (const p of parts) {
    if (p && typeof p === "object") {
      const part = p as Record<string, unknown>;
      if (
        (part.type === "file" || part.type === "attachment") &&
        (typeof part.file_id === "string" || typeof part.url === "string")
      ) {
        const filename = String(
          part.filename ||
            (typeof part.url === "string" ? part.url.split("/").pop()?.split("?")[0] : undefined) ||
            "attachment",
        );
        const contentType =
          typeof part.contentType === "string"
            ? part.contentType
            : typeof part.content_type === "string"
              ? part.content_type
              : inferContentTypeFromName(filename);
        list.push({
          fileId: typeof part.file_id === "string" ? part.file_id : undefined,
          filename,
          url: typeof part.url === "string" ? part.url : "",
          contentType,
          sizeBytes: typeof part.size_bytes === "number" ? part.size_bytes : undefined,
        });
      }
    }
  }
  return list;
}

function parseApiMessage(raw: Record<string, unknown>, idx: number): ChatMessageItem {
  const rating = raw.feedback_rating;
  const attachments = extractAttachmentsFromParts(raw.parts);
  return {
    id: String(raw.id || `msg-${idx}`),
    role: raw.role === "user" || raw.role === "system" ? raw.role : "assistant",
    content: String(raw.content || ""),
    attachment: attachments[0],
    attachments: attachments.length > 0 ? attachments : undefined,
    sources: Array.isArray(raw.citations) ? (raw.citations as CitationSource[]) : undefined,
    citationAudit:
      raw.citation_audit && typeof raw.citation_audit === "object"
        ? (raw.citation_audit as CitationAudit)
        : undefined,
    feedback: rating === 5 ? "up" : rating === 1 ? "down" : null,
    status: typeof raw.status === "string" ? raw.status : null,
  };
}

interface PendingUserMessage {
  message: ChatMessageItem;
  previousLastUserId: string | null;
}

export function TutorScreen({
  accessToken,
  isActive = true,
  initialThreadId,
  prefillPrompt,
  onConsumedPrefill,
  onOpenBilling,
}: TutorScreenProps) {
  const { colors, isDark } = useTheme();
  const toast = useToast();
  const { width } = useResponsiveLayout();
  const showSplitSidebar = width >= 768;
  const styles = useMemo(() => createStyles(colors), [colors]);

  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [threadsTotal, setThreadsTotal] = useState(0);
  const [loadingMoreThreads, setLoadingMoreThreads] = useState(false);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(initialThreadId ?? null);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [totalMessages, setTotalMessages] = useState(0);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [messagesLoadError, setMessagesLoadError] = useState<string | null>(null);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [input, setInput] = useState("");
  const [attachments, setAttachments] = useState<PendingAttachmentItem[]>([]);
  const [attachMenuOpen, setAttachMenuOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [streaming, setStreaming] = useState(false);
  const [quotaError, setQuotaError] = useState<string | null>(null);
  const [messageQuotaRemaining, setMessageQuotaRemaining] = useState<number | null>(null);
  const [quotaStatusUnavailable, setQuotaStatusUnavailable] = useState(false);
  const [threadsModalOpen, setThreadsModalOpen] = useState(false);
  const [threadSearch, setThreadSearch] = useState("");
  const [expandedSourcesMsgIds, setExpandedSourcesMsgIds] = useState<Record<string, boolean>>({});
  const [renameOpen, setRenameOpen] = useState(false);
  const [renameTitle, setRenameTitle] = useState("");
  const [renameSubject, setRenameSubject] = useState("");
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editingText, setEditingText] = useState("");
  const [escalateOpen, setEscalateOpen] = useState(false);
  const [escalateReason, setEscalateReason] = useState("");
  const [teacherEmail, setTeacherEmail] = useState("");
  const [escalating, setEscalating] = useState(false);
  const [previewImage, setPreviewImage] = useState<{ uri: string; filename: string } | null>(null);
  const [previewAudio, setPreviewAudio] = useState<{
    uri: string;
    filename: string;
    contentType?: string;
  } | null>(null);
  const [expandedStepId, setExpandedStepId] = useState<string | null>(null);
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);
  const [listening, setListening] = useState(false);
  const [recordingAudio, setRecordingAudio] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);

  const abortRef = useRef<(() => void) | null>(null);
  const recognitionRef = useRef<{ stop: () => void } | null>(null);
  const dictationBaseRef = useRef("");
  const dictationFinalRef = useRef("");
  const dictationPartialRef = useRef("");
  const nativeDictationActiveRef = useRef(false);
  const voiceNoteModeRef = useRef(false);
  const holdRecordingRef = useRef(false);
  const enqueueFilesRef = useRef<
    | ((
        files: Array<{ uri: string; name: string; type: string; sizeBytes?: number }>,
      ) => Promise<void>)
    | null
  >(null);
  const composerInputRef = useRef<React.ComponentRef<typeof TextInput> | null>(null);
  const flatListRef = useRef<FlatList<ChatMessageItem> | null>(null);
  const streamTargetIdRef = useRef<string | null>(null);
  const pendingQueueRef = useRef<string>("");
  const streamDoneRef = useRef<boolean>(false);
  const dripTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const messageRequestIdRef = useRef(0);
  const previousThreadIdRef = useRef<string | null>(null);
  const draftLoadedThreadRef = useRef<string | null>(null);
  const pendingPrefillRef = useRef(false);
  const activeThreadIdRef = useRef<string | null>(activeThreadId);
  const streamingRef = useRef(false);
  const cancelledUploadsRef = useRef<Set<string>>(new Set());
  const streamRequestIdRef = useRef(0);
  const streamThreadIdRef = useRef<string | null>(null);
  const streamErrorRef = useRef(false);
  const reconcileTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingUserMessagesRef = useRef(new Map<string, PendingUserMessage>());

  useEffect(() => {
    if (Platform.OS === "web") return;
    if (!ExpoSpeechRecognitionModule?.addListener) return;

    const resultSubscription = ExpoSpeechRecognitionModule.addListener(
      "result",
      (event: { results: any[]; isFinal: any }) => {
        if (voiceNoteModeRef.current) return;
        const transcript = event.results
          .map((result: { transcript: string }) => result.transcript?.trim())
          .filter(Boolean)
          .join(" ");
        if (!transcript) return;

        if (event.isFinal) {
          dictationFinalRef.current = [dictationFinalRef.current, transcript]
            .filter(Boolean)
            .join(" ")
            .trim();
          dictationPartialRef.current = "";
        } else {
          dictationPartialRef.current = transcript;
        }

        setInput(
          [dictationBaseRef.current, dictationFinalRef.current, dictationPartialRef.current]
            .filter(Boolean)
            .join(" "),
        );
      },
    );
    const startSubscription = ExpoSpeechRecognitionModule.addListener("start", () => {
      setListening(true);
    });
    const audioEndSubscription = ExpoSpeechRecognitionModule.addListener(
      "audioend",
      (event: { uri?: string | null }) => {
        if (!voiceNoteModeRef.current) return;
        voiceNoteModeRef.current = false;
        setRecordingAudio(false);
        if (event?.uri) {
          const audioName = `voice-note-${Date.now()}.wav`;
          setPreviewAudio({ uri: event.uri, filename: audioName, contentType: "audio/wav" });
          void enqueueFilesRef.current?.([
            {
              uri: event.uri,
              name: audioName,
              type: "audio/wav",
            },
          ]);
        }
      },
    );
    const endSubscription = ExpoSpeechRecognitionModule.addListener("end", () => {
      if (voiceNoteModeRef.current) {
        setListening(false);
        return;
      }
      if (
        nativeDictationActiveRef.current &&
        Platform.OS === "android" &&
        Number(Platform.Version) < 33
      ) {
        try {
          ExpoSpeechRecognitionModule.start({
            lang: "en-US",
            interimResults: true,
            continuous: false,
          });
          return;
        } catch {
          nativeDictationActiveRef.current = false;
        }
      }
      setListening(false);
      dictationPartialRef.current = "";
      setInput([dictationBaseRef.current, dictationFinalRef.current].filter(Boolean).join(" "));
    });
    const errorSubscription = ExpoSpeechRecognitionModule.addListener(
      "error",
      (event: { error: string; message: any }) => {
        nativeDictationActiveRef.current = false;
        voiceNoteModeRef.current = false;
        setRecordingAudio(false);
        setListening(false);
        if (event.error !== "aborted" && event.error !== "no-speech") {
          Alert.alert("Voice dictation", event.message || "Voice dictation could not continue.");
        }
      },
    );

    return () => {
      resultSubscription.remove();
      startSubscription.remove();
      audioEndSubscription.remove();
      endSubscription.remove();
      errorSubscription.remove();
    };
  }, []);

  const refreshMessageQuota = useCallback(async () => {
    try {
      const status = await mobileApi.getRateLimits(accessToken);
      setMessageQuotaRemaining(status.messages.remaining);
      setQuotaStatusUnavailable(false);
      setQuotaError(
        status.messages.remaining === 0
          ? "Daily tutor message limit reached. Upgrade or try again after midnight EAT."
          : null,
      );
    } catch {
      setQuotaStatusUnavailable(true);
    }
  }, [accessToken]);

  useEffect(() => {
    if (isActive) {
      void refreshMessageQuota();
    }
  }, [isActive, refreshMessageQuota]);

  useEffect(() => {
    if (initialThreadId) setActiveThreadId(initialThreadId);
  }, [initialThreadId]);

  useEffect(() => {
    const previousThreadId = activeThreadIdRef.current;
    if (
      previousThreadId &&
      previousThreadId !== activeThreadId &&
      streamThreadIdRef.current === previousThreadId
    ) {
      streamRequestIdRef.current += 1;
      abortRef.current?.();
      abortRef.current = null;
      if (dripTimerRef.current) {
        clearInterval(dripTimerRef.current);
        dripTimerRef.current = null;
      }
      pendingQueueRef.current = "";
      streamDoneRef.current = true;
      streamTargetIdRef.current = null;
      streamThreadIdRef.current = null;
      streamingRef.current = false;
      setStreaming(false);
    }
    if (reconcileTimerRef.current) {
      clearTimeout(reconcileTimerRef.current);
      reconcileTimerRef.current = null;
    }
    activeThreadIdRef.current = activeThreadId;
  }, [activeThreadId]);

  useEffect(() => {
    if (!isActive) return;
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
  }, [isActive, threadsModalOpen, renameOpen, editingMessageId, escalateOpen]);

  useEffect(() => {
    const kbSub = Keyboard.addListener("keyboardDidShow", () => {
      setTimeout(() => {
        flatListRef.current?.scrollToEnd({ animated: true });
      }, 100);
    });
    return () => kbSub.remove();
  }, []);

  useEffect(() => {
    if (prefillPrompt) {
      setAttachMenuOpen(false);
      setThreadsModalOpen(false);
      setRenameOpen(false);
      setEscalateOpen(false);
      setEditingMessageId(null);
      setInput(prefillPrompt);
      const currentThreadId = activeThreadIdRef.current;
      pendingPrefillRef.current =
        !currentThreadId || draftLoadedThreadRef.current !== currentThreadId;
      if (currentThreadId && !pendingPrefillRef.current) {
        draftLoadedThreadRef.current = currentThreadId;
      }
      onConsumedPrefill?.();
      setTimeout(() => {
        composerInputRef.current?.focus();
      }, 140);
    }
  }, [prefillPrompt, onConsumedPrefill]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const res = await mobileApi.listThreads(accessToken, 30, 0);
        if (!active) return;
        const items = res.threads || [];
        setThreadsTotal(res.total);
        if (items.length > 0) {
          setThreads(items);
          setActiveThreadId((prev: any) => prev || items[0].id);
        } else {
          const created = await mobileApi.createThread(accessToken, {
            title: "New Study Session",
          });
          if (!active) return;
          setThreads([created]);
          setThreadsTotal(1);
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
    };
  }, [accessToken]);

  useEffect(() => {
    if (!activeThreadId) {
      draftLoadedThreadRef.current = null;
      return;
    }
    draftLoadedThreadRef.current = null;
    if (pendingPrefillRef.current) {
      pendingPrefillRef.current = false;
      draftLoadedThreadRef.current = activeThreadId;
      return;
    }
    const draftKey = `gilani_tutor_draft_${activeThreadId.replace(/[^a-zA-Z0-9._-]/g, "_")}`;
    let active = true;
    setInput("");
    SecureStore.getItemAsync(draftKey)
      .then((raw: any) => {
        if (!active) return;
        if (pendingPrefillRef.current) {
          pendingPrefillRef.current = false;
          draftLoadedThreadRef.current = activeThreadId;
          return;
        }
        setInput(raw || "");
        draftLoadedThreadRef.current = activeThreadId;
      })
      .catch(() => {
        if (active) {
          pendingPrefillRef.current = false;
          draftLoadedThreadRef.current = activeThreadId;
        }
      });
    return () => {
      active = false;
    };
  }, [activeThreadId]);

  useEffect(() => {
    if (!activeThreadId || draftLoadedThreadRef.current !== activeThreadId) return;
    const draftKey = `gilani_tutor_draft_${activeThreadId.replace(/[^a-zA-Z0-9._-]/g, "_")}`;
    const timer = setTimeout(() => {
      const operation = input.trim()
        ? SecureStore.setItemAsync(draftKey, input)
        : SecureStore.deleteItemAsync(draftKey);
      void operation.catch(() => {});
    }, 400);
    return () => clearTimeout(timer);
  }, [activeThreadId, input]);

  const loadThreadMessages = useCallback(
    async (threadId: string) => {
      const requestId = ++messageRequestIdRef.current;
      setMessagesLoading(true);
      setMessagesLoadError(null);
      try {
        const res = await mobileApi.listMessages(accessToken, threadId, 50, 0);
        if (requestId !== messageRequestIdRef.current) return;
        const rawItems = (res.messages || []).map(parseApiMessage);
        const items = await hydrateMessagesAttachments(rawItems, accessToken);
        if (requestId !== messageRequestIdRef.current) return;
        const pending = pendingUserMessagesRef.current.get(threadId);
        const reconciled = reconcileLoadedMessages(items, pending);
        if (pending && reconciled.pendingPersisted) {
          pendingUserMessagesRef.current.delete(threadId);
        }
        setMessages(reconciled.messages);
        setTotalMessages(res.total);
        setTimeout(() => {
          flatListRef.current?.scrollToEnd({ animated: false });
        }, 80);
      } catch (err) {
        if (requestId === messageRequestIdRef.current) {
          setMessagesLoadError(getFriendlyErrorMessage(err, "Could not load this conversation."));
        }
      } finally {
        if (requestId === messageRequestIdRef.current) setMessagesLoading(false);
      }
    },
    [accessToken],
  );

  const refreshMessageTotal = (threadId: string) => {
    void mobileApi
      .listMessages(accessToken, threadId, 1, 0)
      .then((response) => {
        if (activeThreadIdRef.current === threadId) setTotalMessages(response.total);
      })
      .catch(() => {});
  };

  const scheduleMessageReconciliation = (threadId: string) => {
    if (reconcileTimerRef.current) clearTimeout(reconcileTimerRef.current);
    reconcileTimerRef.current = setTimeout(() => {
      reconcileTimerRef.current = null;
      if (activeThreadIdRef.current === threadId) {
        void loadThreadMessages(threadId);
      }
    }, 800);
  };

  useEffect(() => {
    if (!activeThreadId) {
      previousThreadIdRef.current = null;
      setMessages([]);
      setTotalMessages(0);
      setMessagesLoadError(null);
      setMessagesLoading(false);
      return;
    }
    let active = true;
    const attKey = `gilani_pending_att_${activeThreadId.replace(/[^a-zA-Z0-9._-]/g, "_")}`;
    SecureStore.getItemAsync(attKey)
      .then((raw: string | null) => {
        if (!active) return;
        if (!raw) {
          setAttachments([]);
          return;
        }
        try {
          const parsed = JSON.parse(raw) as unknown;
          const arr = Array.isArray(parsed)
            ? (parsed as MessageAttachment[])
            : parsed && typeof parsed === "object"
              ? [parsed as MessageAttachment]
              : [];
          setAttachments(
            arr.slice(0, MAX_ATTACHMENTS).map((att, idx) => ({
              id: `saved-${idx}-${att.url}`,
              fileId: att.fileId,
              filename: att.filename,
              contentType: att.contentType,
              sizeBytes: att.sizeBytes,
              url: att.url,
              previewUrl: att.previewUrl,
              status: "ready" as const,
              progress: 100,
            })),
          );
        } catch {
          setAttachments([]);
        }
      })
      .catch(() => {
        if (active) setAttachments([]);
      });
    if (previousThreadIdRef.current !== activeThreadId) {
      previousThreadIdRef.current = activeThreadId;
      setMessages([]);
      setTotalMessages(0);
      setMessagesLoadError(null);
    }
    void loadThreadMessages(activeThreadId);
    return () => {
      active = false;
      messageRequestIdRef.current += 1;
    };
  }, [activeThreadId, loadThreadMessages]);

  const handleLoadMoreThreads = async () => {
    if (loadingMoreThreads || threads.length >= threadsTotal) return;
    setLoadingMoreThreads(true);
    try {
      const res = await mobileApi.listThreads(accessToken, 30, threads.length);
      setThreads((prev: any[]) => {
        const seen = new Set(prev.map((t: { id: any }) => t.id));
        return [...prev, ...res.threads.filter((t) => !seen.has(t.id))];
      });
      setThreadsTotal(res.total);
    } catch (err) {
      Alert.alert("Could not load conversations", getFriendlyErrorMessage(err));
    } finally {
      setLoadingMoreThreads(false);
    }
  };

  const handleLoadOlder = async () => {
    const loadedServerCount = messages.filter((message: { id: string }) =>
      isPersistedMessageId(message.id),
    ).length;
    const oldestLoadedMessage = messages.find((message: { id: string }) =>
      isPersistedMessageId(message.id),
    );
    if (
      !activeThreadId ||
      !oldestLoadedMessage ||
      loadingOlder ||
      loadedServerCount >= totalMessages
    ) {
      return;
    }
    setLoadingOlder(true);
    try {
      const res = await mobileApi.listMessages(
        accessToken,
        activeThreadId,
        50,
        0,
        oldestLoadedMessage.id,
      );
      const olderRaw = (res.messages || []).map(parseApiMessage);
      const older = await hydrateMessagesAttachments(olderRaw, accessToken);
      setMessages((prev: ChatMessageItem[]) => mergeOlderMessages(older, prev));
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
      setThreads((prev: any) => [created, ...prev]);
      setThreadsTotal((n: number) => n + 1);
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
      setThreads((prev: any[]) => {
        const next = prev.filter((t: { id: string }) => t.id !== id);
        if (activeThreadId === id) {
          setActiveThreadId(next[0]?.id ?? null);
          if (next.length === 0) setMessages([]);
        }
        return next;
      });
      setThreadsTotal((n: number) => Math.max(0, n - 1));
      toast.success("Conversation deleted.");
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
      setThreads((prev: any[]) =>
        prev.map((t: { id: any }) => (t.id === activeThreadId ? { ...t, ...updated } : t)),
      );
      setRenameOpen(false);
      toast.success("Conversation updated.");
    } catch (err) {
      Alert.alert("Error", getFriendlyErrorMessage(err));
    }
  };

  const persistPendingAttachments = (threadId: string | null, items: PendingAttachmentItem[]) => {
    if (!threadId) return;
    const attKey = `gilani_pending_att_${threadId.replace(/[^a-zA-Z0-9._-]/g, "_")}`;
    const ready: MessageAttachment[] = items
      .filter((item) => item.status === "ready" && Boolean(item.url))
      .map((item) => ({
        fileId: item.fileId,
        filename: item.filename,
        url: item.url,
        contentType: item.contentType,
        previewUrl: item.previewUrl,
        sizeBytes: item.sizeBytes,
      }));
    if (ready.length > 0) {
      void SecureStore.setItemAsync(attKey, JSON.stringify(ready)).catch(() => {});
    } else {
      void SecureStore.deleteItemAsync(attKey).catch(() => {});
    }
  };

  const uploadSingleAttachment = async (
    itemId: string,
    uri: string,
    name: string,
    type: string,
    sizeBytes?: number,
  ) => {
    try {
      const uploaded = await mobileApi.uploadChatAttachment(
        accessToken,
        { uri, name, type },
        (pct) => {
          if (cancelledUploadsRef.current.has(itemId)) return;
          setAttachments((prev) =>
            prev.map((it) => (it.id === itemId ? { ...it, progress: pct } : it)),
          );
        },
      );
      if (cancelledUploadsRef.current.has(itemId)) return;
      const resolvedType = uploaded.content_type || type;
      const completedMeta: MessageAttachment = {
        fileId: uploaded.file_id,
        filename: uploaded.filename,
        url: uploaded.url,
        contentType: resolvedType,
        previewUrl: resolvedType.startsWith("image/") ? uri : undefined,
        sizeBytes,
      };
      setAttachments((prev) => {
        const next = prev.map((it) =>
          it.id === itemId
            ? {
                ...it,
                fileId: uploaded.file_id,
                filename: uploaded.filename,
                url: uploaded.url,
                contentType: resolvedType,
                previewUrl: completedMeta.previewUrl,
                status: "ready" as const,
                progress: 100,
                error: undefined,
              }
            : it,
        );
        persistPendingAttachments(activeThreadId, next);
        return next;
      });
      void cacheAttachmentMeta(completedMeta);
      toast.success(`Attached ${uploaded.filename}`);
    } catch (err) {
      if (cancelledUploadsRef.current.has(itemId)) return;
      const msg = getFriendlyErrorMessage(err, "Upload failed.");
      setAttachments((prev) =>
        prev.map((it) =>
          it.id === itemId ? { ...it, status: "error" as const, progress: 0, error: msg } : it,
        ),
      );
    }
  };

  const enqueueFiles = async (
    files: Array<{ uri: string; name: string; type: string; sizeBytes?: number }>,
  ) => {
    const remaining = MAX_ATTACHMENTS - attachments.length;
    if (remaining <= 0) {
      toast.error(`You can attach up to ${MAX_ATTACHMENTS} files per message.`);
      return;
    }
    const chosen = files.slice(0, remaining);
    if (files.length > remaining) {
      toast.info(`Only the first ${remaining} file(s) were added (max ${MAX_ATTACHMENTS}).`);
    }
    const newItems: PendingAttachmentItem[] = chosen.map((file, idx) => ({
      id: `att-${Date.now()}-${idx}-${Math.random().toString(36).slice(2, 7)}`,
      filename: file.name,
      contentType: file.type,
      sizeBytes: file.sizeBytes,
      url: "",
      previewUrl: file.type.startsWith("image/") ? file.uri : undefined,
      localUri: file.uri,
      status: "uploading",
      progress: 0,
    }));
    setAttachments((prev: any) => [...prev, ...newItems]);
    await Promise.all(
      newItems.map((item, idx) =>
        uploadSingleAttachment(
          item.id,
          chosen[idx].uri,
          chosen[idx].name,
          chosen[idx].type,
          chosen[idx].sizeBytes,
        ),
      ),
    );
  };

  useEffect(() => {
    if (!recordingAudio) {
      setRecordingSeconds(0);
      return;
    }
    const timer = setInterval(() => {
      setRecordingSeconds((sec: number) => sec + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [recordingAudio]);

  enqueueFilesRef.current = enqueueFiles;

  const toggleVoiceNoteRecording = async () => {
    if (Platform.OS === "web") {
      toast.info("Use the paperclip Document picker to attach an audio file on web.");
      return;
    }
    if (recordingAudio || voiceNoteModeRef.current) {
      ExpoSpeechRecognitionModule?.stop?.();
      return;
    }
    if (attachments.length >= MAX_ATTACHMENTS) {
      toast.error(`You can attach up to ${MAX_ATTACHMENTS} files per message.`);
      return;
    }
    try {
      const permission = await ExpoSpeechRecognitionModule.requestPermissionsAsync();
      if (!permission.granted) {
        Alert.alert(
          "Microphone permission needed",
          "Allow GilaniAI to use the microphone to record a voice note.",
        );
        return;
      }
      voiceNoteModeRef.current = true;
      setRecordingAudio(true);
      ExpoSpeechRecognitionModule.start({
        lang: "en-US",
        interimResults: false,
        continuous: Platform.OS !== "android" || Number(Platform.Version) >= 33,
        recordingOptions: { persist: true },
      });
    } catch {
      voiceNoteModeRef.current = false;
      setRecordingAudio(false);
      toast.error("Voice recording requires a build with speech recognition enabled.");
    }
  };

  const handleRemoveAttachment = (id: string) => {
    cancelledUploadsRef.current.add(id);
    setAttachments((prev) => {
      const next = prev.filter((item) => item.id !== id);
      persistPendingAttachments(activeThreadId, next);
      return next;
    });
  };

  const handleRetryAttachment = (item: PendingAttachmentItem) => {
    if (!item.localUri) return;
    cancelledUploadsRef.current.delete(item.id);
    setAttachments((prev) =>
      prev.map((it) =>
        it.id === item.id
          ? { ...it, status: "uploading" as const, progress: 0, error: undefined }
          : it,
      ),
    );
    void uploadSingleAttachment(
      item.id,
      item.localUri,
      item.filename,
      item.contentType || "application/octet-stream",
      item.sizeBytes,
    );
  };

  const handlePickDocument = async () => {
    const remaining = MAX_ATTACHMENTS - attachments.length;
    if (remaining <= 0) {
      toast.error(`You can attach up to ${MAX_ATTACHMENTS} files per message.`);
      return;
    }
    const res = await DocumentPicker.getDocumentAsync({
      type: TUTOR_PICKER_MIME_TYPES,
      copyToCacheDirectory: true,
      multiple: true,
    });
    if (res.canceled || !res.assets?.length) return;
    await enqueueFiles(
      res.assets.map((asset) => {
        const name = asset.name || `document-${Date.now()}`;
        return {
          uri: asset.uri,
          name,
          type: resolveUploadMimeType(name, asset.mimeType),
          sizeBytes: asset.size,
        };
      }),
    );
  };

  const handlePickImage = async (fromCamera: boolean) => {
    const remaining = MAX_ATTACHMENTS - attachments.length;
    if (remaining <= 0) {
      toast.error(`You can attach up to ${MAX_ATTACHMENTS} files per message.`);
      return;
    }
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
          allowsMultipleSelection: true,
          selectionLimit: remaining,
        });
    if (result.canceled || !result.assets?.length) return;
    await enqueueFiles(
      result.assets.map((asset) => {
        const name = asset.fileName || `photo-${Date.now()}.jpg`;
        return {
          uri: asset.uri,
          name,
          type: resolveUploadMimeType(name, asset.mimeType, "image/jpeg"),
          sizeBytes: asset.fileSize ?? undefined,
        };
      }),
    );
  };

  const toggleDictation = async () => {
    if (Platform.OS === "web" && typeof window !== "undefined") {
      const win = window as unknown as {
        SpeechRecognition?: new () => {
          continuous: boolean;
          interimResults: boolean;
          lang: string;
          onresult:
            | ((event: {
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
          interimResults: boolean;
          lang: string;
          onresult:
            | ((event: {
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
      const Recognition = win.SpeechRecognition || win.webkitSpeechRecognition;
      if (!Recognition) {
        toast.error("Voice dictation is not supported in this browser.");
        return;
      }
      if (listening) {
        recognitionRef.current?.stop();
        return;
      }

      dictationBaseRef.current = input.trimEnd();
      dictationFinalRef.current = "";
      dictationPartialRef.current = "";
      const recognition = new Recognition();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = "en-US";
      recognition.onresult = (event) => {
        for (let index = event.resultIndex; index < event.results.length; index += 1) {
          const result = event.results[index];
          const transcript = result?.[0]?.transcript?.trim() ?? "";
          if (!transcript) continue;
          if (result.isFinal) {
            dictationFinalRef.current = [dictationFinalRef.current, transcript]
              .filter(Boolean)
              .join(" ")
              .trim();
            dictationPartialRef.current = "";
          } else {
            dictationPartialRef.current = transcript;
          }
        }
        setInput(
          [dictationBaseRef.current, dictationFinalRef.current, dictationPartialRef.current]
            .filter(Boolean)
            .join(" "),
        );
      };
      recognition.onerror = () => {
        dictationPartialRef.current = "";
        setListening(false);
      };
      recognition.onend = () => {
        dictationPartialRef.current = "";
        setInput([dictationBaseRef.current, dictationFinalRef.current].filter(Boolean).join(" "));
        setListening(false);
      };
      recognitionRef.current = recognition;
      try {
        recognition.start();
        setListening(true);
      } catch {
        setListening(false);
        toast.error("Could not start microphone dictation.");
      }
      return;
    }

    if (listening || nativeDictationActiveRef.current) {
      nativeDictationActiveRef.current = false;
      ExpoSpeechRecognitionModule.stop();
      return;
    }

    try {
      const permission = await ExpoSpeechRecognitionModule.requestPermissionsAsync();
      if (!permission.granted) {
        Alert.alert(
          "Microphone permission needed",
          "Allow GilaniAI to use the microphone for voice dictation.",
        );
        return;
      }
      dictationBaseRef.current = input.trimEnd();
      dictationFinalRef.current = "";
      dictationPartialRef.current = "";
      nativeDictationActiveRef.current = true;
      ExpoSpeechRecognitionModule.start({
        lang: "en-US",
        interimResults: true,
        continuous: Platform.OS !== "android" || Number(Platform.Version) >= 33,
        addsPunctuation: Platform.OS === "ios",
      });
      setListening(true);
    } catch {
      nativeDictationActiveRef.current = false;
      setListening(false);
      toast.error("Could not start microphone dictation.");
    }
  };

  const stopDripTimer = () => {
    if (dripTimerRef.current) {
      clearInterval(dripTimerRef.current);
      dripTimerRef.current = null;
    }
  };

  useEffect(() => {
    return () => {
      streamRequestIdRef.current += 1;
      streamingRef.current = false;
      abortRef.current?.();
      abortRef.current = null;
      if (Platform.OS === "web") recognitionRef.current?.stop();
      else ExpoSpeechRecognitionModule.abort();
      nativeDictationActiveRef.current = false;
      Speech.stop();
      if (dripTimerRef.current) clearInterval(dripTimerRef.current);
      if (reconcileTimerRef.current) clearTimeout(reconcileTimerRef.current);
      pendingQueueRef.current = "";
    };
    // This is a true unmount cleanup; access-token refreshes must not abort an active stream.
  }, []);

  const startDripLoop = () => {
    if (dripTimerRef.current) return;
    dripTimerRef.current = setInterval(() => {
      const pending = pendingQueueRef.current;
      const targetId = streamTargetIdRef.current;
      if (!targetId) return;

      if (pending.length > 0) {
        const takeCount = streamDoneRef.current
          ? Math.max(24, Math.ceil(pending.length / 6))
          : pending.length > 180
            ? 24
            : pending.length > 60
              ? 10
              : 4;
        const slice = pending.slice(0, takeCount);
        pendingQueueRef.current = pending.slice(takeCount);

        setMessages((prev) =>
          prev.map((m) => (m.id === targetId ? { ...m, content: m.content + slice } : m)),
        );
        flatListRef.current?.scrollToEnd({ animated: false });
      } else if (streamDoneRef.current) {
        stopDripTimer();
        streamingRef.current = false;
        abortRef.current = null;
        streamTargetIdRef.current = null;
        streamThreadIdRef.current = null;
        setStreaming(false);
      }
    }, 20);
  };

  const streamConversation = (
    history: Array<{ role: "user" | "assistant" | "system"; content: string }>,
    assistantId: string,
    isRetry = false,
    attachmentMeta?: MessageAttachment | MessageAttachment[] | null,
    isFirstTurn = false,
    userMessageId?: string,
    threadIdOverride?: string,
  ) => {
    const threadId = threadIdOverride || activeThreadId;
    if (!threadId || streamingRef.current) return;
    const requestId = ++streamRequestIdRef.current;
    stopDripTimer();
    pendingQueueRef.current = "";
    streamDoneRef.current = false;
    streamErrorRef.current = false;
    streamTargetIdRef.current = assistantId;
    streamThreadIdRef.current = threadId;
    streamingRef.current = true;
    setQuotaError(null);
    setStreaming(true);
    setMessages((prev) =>
      prev.map((message) =>
        message.id === assistantId
          ? { ...message, status: "streaming", errorText: undefined }
          : message,
      ),
    );
    startDripLoop();

    const attachmentList = Array.isArray(attachmentMeta)
      ? attachmentMeta
      : attachmentMeta
        ? [attachmentMeta]
        : [];
    const firstAtt = attachmentList[0] ?? null;

    abortRef.current = mobileApi.streamChatMessage(
      accessToken,
      threadId,
      {
        messages: history,
        is_retry: isRetry,
        attachment_url: attachmentList.length > 0 ? null : (firstAtt?.url ?? null),
        attachment_filename: attachmentList.length > 0 ? null : (firstAtt?.filename ?? null),
        attachment_content_type: attachmentList.length > 0 ? null : (firstAtt?.contentType ?? null),
        attachments:
          attachmentList.length > 0
            ? attachmentList.slice(0, MAX_ATTACHMENTS).map((att) => ({
                file_id: att.fileId ?? null,
                url: att.url || null,
                filename: att.filename,
                content_type: att.contentType ?? null,
              }))
            : undefined,
      },
      (event) => {
        if (
          !isCurrentStreamEvent(
            requestId,
            streamRequestIdRef.current,
            streamThreadIdRef.current,
            activeThreadIdRef.current,
          )
        ) {
          return;
        }
        const targetId = streamTargetIdRef.current;
        if (!targetId) return;

        if (event.type === "billing-estimate") {
          if (
            !Number.isSafeInteger(event.estimatedCredits) ||
            event.estimatedCredits < 0 ||
            !Number.isSafeInteger(event.includedCredits) ||
            event.includedCredits < 0 ||
            !Number.isSafeInteger(event.purchasedCredits) ||
            event.purchasedCredits < 0
          ) {
            return;
          }
          setMessages((prev) =>
            prev.map((message) =>
              message.id === targetId
                ? {
                    ...message,
                    billingEstimate: {
                      estimatedCredits: event.estimatedCredits,
                      includedCredits: event.includedCredits,
                      purchasedCredits: event.purchasedCredits,
                      maxOperationCredits: event.maxOperationCredits,
                    },
                  }
                : message,
            ),
          );
        } else if (event.type === "tool-call") {
          if (
            typeof event.toolCallId !== "string" ||
            !event.toolCallId ||
            event.toolCallId.length > 100
          ) {
            return;
          }
          const label = formatStreamToolLabel(event.toolName);
          if (!label) return;
          const step: TutorActivityStep = {
            id: `tool-${event.toolCallId}`,
            toolName: event.toolName,
            label,
            status: "active",
          };
          setMessages((prev) =>
            prev.map((message) => {
              if (message.id !== targetId) return message;
              const steps = message.activitySteps || [];
              const existingIndex = steps.findIndex((item) => item.id === step.id);
              return {
                ...message,
                activitySteps:
                  existingIndex < 0
                    ? [...steps, step]
                    : steps.map((item, index) => (index === existingIndex ? step : item)),
              };
            }),
          );
        } else if (event.type === "tool-result") {
          if (
            typeof event.toolCallId !== "string" ||
            !event.toolCallId ||
            event.toolCallId.length > 100
          ) {
            return;
          }
          setMessages((prev) =>
            prev.map((message) =>
              message.id === targetId
                ? {
                    ...message,
                    activitySteps: (message.activitySteps || []).map((step) =>
                      step.id === `tool-${event.toolCallId}`
                        ? { ...step, status: event.ok === false ? "error" : "completed" }
                        : step,
                    ),
                  }
                : message,
            ),
          );
        } else if (event.type === "tool-status") {
          const toolName = event.toolName;
          const label = formatStreamToolLabel(toolName);
          if (!toolName || !label) return;
          setMessages((prev) =>
            prev.map((message) => {
              if (message.id !== targetId) return message;
              const existing = message.activitySteps || [];
              if (event.status === "unavailable") {
                return {
                  ...message,
                  activitySteps: existing.map((step) =>
                    step.toolName === toolName && step.status === "active"
                      ? { ...step, status: "error" }
                      : step,
                  ),
                };
              }
              if (existing.some((step) => step.toolName === toolName)) return message;
              return {
                ...message,
                activitySteps: [
                  ...existing,
                  {
                    id: `status-${toolName}-${existing.length}`,
                    toolName,
                    label,
                    status: "active",
                  },
                ],
              };
            }),
          );
        } else if (event.type === "activity" && event.label) {
          const activity = parseStreamActivity(event.activityId, event.label, event.status);
          if (!activity) return;
          const id = activity.id;
          const step: TutorActivityStep = {
            id: activity.id,
            toolName: "activity",
            label: activity.label,
            status: activity.status,
          };
          setMessages((prev) =>
            prev.map((message) => {
              if (message.id !== targetId) return message;
              const existing = message.activitySteps || [];
              const index = existing.findIndex((item) => item.id === id);
              if (index >= 0) {
                return {
                  ...message,
                  activitySteps: existing.map((item) =>
                    item.id === id ? { ...item, ...step } : item,
                  ),
                };
              }
              return { ...message, activitySteps: [...existing, step] };
            }),
          );
        } else if (event.type === "text-delta") {
          pendingQueueRef.current += event.textDelta;
        } else if (event.type === "annotations") {
          const pendingUser = pendingUserMessagesRef.current.get(threadId);
          const localUserId = userMessageId || pendingUser?.message.id;
          if (event.userMessageId && localUserId) {
            setMessages((prev) =>
              prev.map((message) =>
                message.id === localUserId ? { ...message, id: event.userMessageId! } : message,
              ),
            );
            pendingUserMessagesRef.current.delete(threadId);
          }
          if (event.threadTitle) {
            setThreads((prev) =>
              prev.map((thread) =>
                thread.id === threadId ? { ...thread, title: event.threadTitle } : thread,
              ),
            );
          }
          const nextId = event.messageId || targetId;
          if (event.messageId) streamTargetIdRef.current = event.messageId;
          setMessages((prev) =>
            prev.map((message) =>
              message.id === targetId
                ? {
                    ...message,
                    id: nextId,
                    sources: event.sources ?? message.sources,
                    citationAudit: event.citationAudit ?? message.citationAudit,
                  }
                : message,
            ),
          );
        } else if (event.type === "error") {
          stopDripTimer();
          const remaining = pendingQueueRef.current;
          pendingQueueRef.current = "";
          streamDoneRef.current = true;
          streamErrorRef.current = true;
          streamingRef.current = false;
          setStreaming(false);
          abortRef.current = null;
          const friendlyError = getFriendlyStreamErrorMessage(event.errorText);
          if (/daily .*message limit|daily tutor limit|quota/i.test(friendlyError)) {
            setQuotaError(friendlyError);
            setMessageQuotaRemaining(0);
          }
          setMessages((prev) =>
            prev.map((message) =>
              message.id === targetId
                ? {
                    ...message,
                    content: message.content + remaining,
                    status: message.content || remaining ? "interrupted" : "failed",
                    errorText: friendlyError,
                  }
                : message,
            ),
          );
          scheduleMessageReconciliation(threadId);
        } else if (event.type === "done") {
          void refreshMessageQuota();
          streamDoneRef.current = true;
          if (!streamErrorRef.current) refreshMessageTotal(threadId);
          setMessages((prev) =>
            prev.map((message) =>
              message.id === targetId
                ? {
                    ...message,
                    status: streamErrorRef.current ? message.status || "interrupted" : "complete",
                    activitySteps: (message.activitySteps || []).map((step) =>
                      step.status === "active"
                        ? { ...step, status: streamErrorRef.current ? "error" : "completed" }
                        : step,
                    ),
                  }
                : message,
            ),
          );
          if (pendingQueueRef.current.length === 0) {
            stopDripTimer();
            streamingRef.current = false;
            abortRef.current = null;
            streamTargetIdRef.current = null;
            streamThreadIdRef.current = null;
            setStreaming(false);
          }
          if (isFirstTurn) {
            mobileApi
              .generateThreadTitle(accessToken, threadId)
              .then((updated) => {
                setThreads((prev: any[]) =>
                  prev.map((thread: { id: any }) =>
                    thread.id === threadId ? { ...thread, ...updated } : thread,
                  ),
                );
              })
              .catch(() => {});
          }
        }
      },
    );
  };

  const isUploadingAny = attachments.some(
    (item: { status: string }) => item.status === "uploading",
  );
  const hasReadyAttachments = attachments.some(
    (item: { status: string; url: any }) => item.status === "ready" && Boolean(item.url),
  );

  const handleSend = async () => {
    const text = input.trim();
    if ((!text && !hasReadyAttachments) || streamingRef.current || isUploadingAny) {
      return;
    }
    if (messageQuotaRemaining === 0) {
      const message = "Daily tutor message limit reached. Upgrade or try again after midnight EAT.";
      setQuotaError(message);
      toast.error(message);
      return;
    }
    let threadId = activeThreadId || activeThreadIdRef.current || threads[0]?.id || null;
    if (!threadId) {
      try {
        const created = await mobileApi.createThread(accessToken, {
          title: "New Study Session",
        });
        threadId = created.id;
        setThreads((prev) => [created, ...prev.filter((t) => t.id !== created.id)]);
        setThreadsTotal((prev) => Math.max(prev, 1));
        setActiveThreadId(created.id);
        activeThreadIdRef.current = created.id;
      } catch (err) {
        toast.error(getFriendlyErrorMessage(err, "Could not start a study session."));
        return;
      }
    }
    if (pendingUserMessagesRef.current.has(threadId)) {
      toast.error("Retry your previous message before sending another.");
      return;
    }
    const readyAttachments: MessageAttachment[] = attachments
      .filter((item) => item.status === "ready" && Boolean(item.url))
      .slice(0, MAX_ATTACHMENTS)
      .map((item) => ({
        fileId: item.fileId,
        filename: item.filename,
        url: item.url,
        contentType: item.contentType,
        previewUrl: item.previewUrl,
        sizeBytes: item.sizeBytes,
      }));
    const isFirstTurn = messages.length === 0;
    const previousLastUserId =
      [...messages].reverse().find((message: { role: string }) => message.role === "user")?.id ??
      null;
    const userContent =
      text ||
      (readyAttachments.length === 1
        ? `Uploaded ${readyAttachments[0].filename}`
        : readyAttachments.length > 1
          ? `Uploaded ${readyAttachments.length} files`
          : "");

    const userMsg: ChatMessageItem = {
      id: `user-${Date.now()}`,
      role: "user",
      content: userContent,
      attachment: readyAttachments[0],
      attachments: readyAttachments.length > 0 ? readyAttachments : undefined,
    };
    pendingUserMessagesRef.current.set(threadId, {
      message: userMsg,
      previousLastUserId,
    });
    const assistantId = `assistant-${Date.now()}`;
    const nextHistory = [
      ...messages.map((message: { role: any; content: any }) => ({
        role: message.role,
        content: message.content,
      })),
      { role: "user" as const, content: userContent },
    ];

    setInput("");
    setAttachments([]);
    persistPendingAttachments(threadId, []);
    setMessages((prev: any) => [
      ...prev,
      userMsg,
      {
        id: assistantId,
        role: "assistant",
        content: "",
        activitySteps: [],
        status: "streaming",
      },
    ]);
    setTimeout(() => {
      flatListRef.current?.scrollToEnd({ animated: true });
    }, 60);

    streamConversation(
      nextHistory,
      assistantId,
      false,
      readyAttachments,
      isFirstTurn,
      userMsg.id,
      threadId,
    );
  };

  const handleRegenerate = (assistantMsgId: string) => {
    if (streamingRef.current || !activeThreadId) return;
    if (messageQuotaRemaining === 0) {
      const message = "Daily tutor message limit reached. Upgrade or try again after midnight EAT.";
      setQuotaError(message);
      toast.error(message);
      return;
    }
    const idx = messages.findIndex((message: { id: string }) => message.id === assistantMsgId);
    if (idx <= 0) return;
    const historyMessages = messages.slice(0, idx);
    const historyUpToUser = historyMessages.map((message: { role: any; content: any }) => ({
      role: message.role,
      content: message.content,
    }));
    const lastUser = [...historyMessages]
      .reverse()
      .find((message: { role: string }) => message.role === "user");
    if (!lastUser) return;
    const retryAsNewMessage = !isPersistedMessageId(lastUser.id);
    const newAssistantId = `assistant-${Date.now()}`;
    setMessages((prev: string | any[]) => [
      ...prev.slice(0, idx),
      {
        id: newAssistantId,
        role: "assistant",
        content: "",
        thinking: "",
        activitySteps: [],
        status: "streaming",
      },
    ]);
    streamConversation(
      historyUpToUser,
      newAssistantId,
      !retryAsNewMessage,
      null,
      false,
      retryAsNewMessage ? lastUser.id : undefined,
    );
  };

  const handleRetryUserMessage = (userMessageId: string) => {
    const userIndex = messages.findIndex((message: { id: string }) => message.id === userMessageId);
    if (userIndex < 0) return;
    const assistantResponse = messages
      .slice(userIndex + 1)
      .find((message: { role: string }) => message.role === "assistant");
    if (assistantResponse) handleRegenerate(assistantResponse.id);
  };

  const handleStopStreaming = () => {
    const threadId = streamThreadIdRef.current;
    const targetId = streamTargetIdRef.current;
    streamRequestIdRef.current += 1;
    abortRef.current?.();
    abortRef.current = null;
    stopDripTimer();
    const remaining = pendingQueueRef.current;
    pendingQueueRef.current = "";
    if (targetId) {
      setMessages((prev) =>
        prev.map((message) =>
          message.id === targetId
            ? {
                ...message,
                content: message.content + remaining,
                status: "interrupted",
                errorText: "You stopped this response. Your partial answer is saved.",
              }
            : message,
        ),
      );
    }
    streamDoneRef.current = true;
    streamErrorRef.current = true;
    streamingRef.current = false;
    streamTargetIdRef.current = null;
    streamThreadIdRef.current = null;
    setStreaming(false);
    if (threadId) scheduleMessageReconciliation(threadId);
  };

  const handleFeedback = async (msgId: string, rating: "up" | "down") => {
    if (!activeThreadId) return;
    try {
      await mobileApi.sendFeedback(accessToken, activeThreadId, msgId, rating);
      setMessages((prev) => prev.map((m) => (m.id === msgId ? { ...m, feedback: rating } : m)));
      toast.success("Feedback saved.");
    } catch (err) {
      Alert.alert("Feedback not saved", getFriendlyErrorMessage(err));
    }
  };

  const handleSaveEditedMessage = async () => {
    if (!activeThreadId || streamingRef.current || !editingMessageId || !editingText.trim()) {
      return;
    }
    if (messageQuotaRemaining === 0) {
      const message = "Daily tutor message limit reached. Upgrade or try again after midnight EAT.";
      setQuotaError(message);
      toast.error(message);
      return;
    }
    const threadId = activeThreadId;
    const msgId = editingMessageId;
    const nextContent = editingText.trim();
    setEditingMessageId(null);
    try {
      await mobileApi.editMessage(accessToken, threadId, msgId, nextContent);
      if (activeThreadIdRef.current !== threadId) return;
      const idx = messages.findIndex((message: { id: any }) => message.id === msgId);
      const prior = idx >= 0 ? messages.slice(0, idx) : messages;
      const userMsg: ChatMessageItem = {
        id: msgId,
        role: "user",
        content: nextContent,
      };
      const assistantId = `assistant-${Date.now()}`;
      setMessages([
        ...prior,
        userMsg,
        {
          id: assistantId,
          role: "assistant",
          content: "",
          activitySteps: [],
          status: "streaming",
        },
      ]);
      streamConversation(
        [
          ...prior.map((message: { role: any; content: any }) => ({
            role: message.role,
            content: message.content,
          })),
          { role: "user", content: nextContent },
        ],
        assistantId,
        true,
        null,
        false,
      );
    } catch (err) {
      Alert.alert("Error", getFriendlyErrorMessage(err));
    }
  };

  const handleDeleteMessage = async (msgId: string) => {
    if (!activeThreadId) return;
    try {
      await mobileApi.deleteMessage(accessToken, activeThreadId, msgId);
      setMessages((prev: any[]) => prev.filter((m: { id: string }) => m.id !== msgId));
    } catch (err) {
      Alert.alert("Error", getFriendlyErrorMessage(err));
    }
  };

  const handleExport = async () => {
    if (messages.length === 0) return;
    const title = activeThread?.title || "GilaniAI Study Session";
    const body = messages
      .map(
        (m: { role: string; content: any }) =>
          `${m.role === "user" ? "Student" : "GilaniAI"}:\n${m.content}`,
      )
      .join("\n\n---\n\n");
    await Share.share({ title, message: `# ${title}\n\n${body}` });
  };

  const handleEscalate = async () => {
    if (!activeThreadId) return;
    setEscalating(true);
    try {
      let reviewerId: string | undefined;
      if (teacherEmail.trim()) {
        const teacher = await mobileApi.lookupTeacher(accessToken, teacherEmail.trim());
        reviewerId = teacher.id;
      }
      await mobileApi.escalateThread(accessToken, activeThreadId, {
        reason: escalateReason.trim() || undefined,
        reviewer_id: reviewerId,
      });
      setEscalateOpen(false);
      setEscalateReason("");
      setTeacherEmail("");
      toast.success("Sent for teacher review.");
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
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Open conversations, ${activeThread?.title || "AI Study Tutor"}`}
          onPress={() => setThreadsModalOpen(true)}
          style={styles.headerLeft}
        >
          <Ionicons name="menu" size={22} color={colors.text} />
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
            accessibilityRole="button"
            accessibilityLabel="New chat"
            onPress={handleNewSession}
            style={styles.claudeNewChatBtn}
          >
            <Feather name="edit" size={19} color={colors.text} />
          </Pressable>
        </View>
      </View>

      {quotaError ? (
        <Pressable onPress={onOpenBilling} style={styles.quotaBanner}>
          <Ionicons name="alert-circle" size={16} color={colors.warning} />
          <Text style={styles.quotaBannerText}>{quotaError}</Text>
          <Text style={styles.quotaUpgrade}>Upgrade</Text>
        </Pressable>
      ) : null}
      {quotaStatusUnavailable && !quotaError ? (
        <View style={styles.quotaBanner}>
          <Ionicons name="information-circle-outline" size={16} color={colors.textSecondary} />
          <Text style={styles.quotaBannerText}>
            Usage status is unavailable. The server will verify your allowance when you send.
          </Text>
        </View>
      ) : null}

      {loading ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={colors.primary} />
        </View>
      ) : (
        <View style={[styles.flex, showSplitSidebar && styles.splitPane]}>
          {showSplitSidebar ? (
            <View style={styles.splitSidebar}>
              <View style={styles.splitSidebarHead}>
                <Text style={styles.splitSidebarTitle}>Conversations</Text>
                <Pressable onPress={handleNewSession} hitSlop={8}>
                  <Ionicons name="add-circle-outline" size={20} color={colors.primary} />
                </Pressable>
              </View>
              <TextInput
                value={threadSearch}
                onChangeText={setThreadSearch}
                placeholder="Search..."
                placeholderTextColor={colors.textMuted}
                style={styles.splitSearchInput}
              />
              <FlatList<ThreadSummary>
                data={filteredThreads}
                keyExtractor={(item: ThreadSummary) => item.id}
                contentContainerStyle={{ gap: 6, paddingBottom: 16 }}
                renderItem={({ item: t }: { item: ThreadSummary }) => (
                  <Pressable
                    onPress={() => setActiveThreadId(t.id)}
                    style={[
                      styles.splitThreadItem,
                      t.id === activeThreadId && styles.splitThreadItemActive,
                    ]}
                  >
                    <Text style={styles.splitThreadTitle} numberOfLines={1}>
                      {t.title || "New Study Session"}
                    </Text>
                  </Pressable>
                )}
              />
            </View>
          ) : null}
          <KeyboardAvoidingView
            behavior="padding"
            automaticOffset
            keyboardVerticalOffset={0}
            style={styles.flex}
          >
            <FlatList<ChatMessageItem>
              ref={flatListRef}
              data={messages}
              style={styles.flex}
              keyExtractor={(item: { id: any }) => item.id}
              keyboardShouldPersistTaps="handled"
              keyboardDismissMode={Platform.OS === "ios" ? "interactive" : "on-drag"}
              initialNumToRender={12}
              maxToRenderPerBatch={8}
              windowSize={9}
              contentContainerStyle={[styles.listContent, { paddingBottom: 16 }]}
              ListHeaderComponent={
                <>
                  {messagesLoadError && messages.length > 0 ? (
                    <Pressable
                      onPress={() => activeThreadId && void loadThreadMessages(activeThreadId)}
                      style={styles.loadOlderBtn}
                    >
                      <Text style={styles.loadOlderText}>
                        Messages could not refresh. Tap to retry.
                      </Text>
                    </Pressable>
                  ) : null}
                  {messages.length < totalMessages ? (
                    <Pressable
                      onPress={handleLoadOlder}
                      disabled={loadingOlder}
                      style={styles.loadOlderBtn}
                    >
                      <Text style={styles.loadOlderText}>
                        {loadingOlder ? "Loading older…" : "Load older messages"}
                      </Text>
                    </Pressable>
                  ) : null}
                </>
              }
              ListEmptyComponent={
                messagesLoading ? (
                  <View style={styles.center}>
                    <ActivityIndicator color={colors.primary} />
                  </View>
                ) : messagesLoadError ? (
                  <View style={styles.emptyBox}>
                    <Text style={styles.emptyTitle}>Could not load this conversation.</Text>
                    <Text style={styles.emptySub}>{messagesLoadError}</Text>
                    <Pressable
                      onPress={() => activeThreadId && void loadThreadMessages(activeThreadId)}
                      style={styles.loadOlderBtn}
                    >
                      <Text style={styles.loadOlderText}>Retry</Text>
                    </Pressable>
                  </View>
                ) : (
                  <View style={styles.emptyBox}>
                    <Ionicons name="sparkles" size={34} color={colors.primary} />
                    <Text style={styles.emptyTitle}>
                      Ready when you are. What concept are we revising?
                    </Text>
                    <Text style={styles.emptySub}>
                      Attach a past paper photo, upload PDF notes, or ask any syllabus question.
                    </Text>
                  </View>
                )
              }
              renderItem={({ item, index }: { item: ChatMessageItem; index: number }) => {
                const isLastStreaming = streaming && index === messages.length - 1;
                const isPersisted =
                  !item.id.startsWith("user-") && !item.id.startsWith("assistant-");
                const steps = item.activitySteps || [];
                const showInitialThinking =
                  isLastStreaming &&
                  item.role === "assistant" &&
                  !item.content &&
                  steps.length === 0;

                let citationAuditText: string | null = null;
                if (item.citationAudit) {
                  if (item.citationAudit.has_unknown_ids) {
                    citationAuditText = `Unmatched citation IDs: ${item.citationAudit.unknown_ids.join(", ")}.`;
                  } else if (item.citationAudit.cited_ids.length > 0) {
                    citationAuditText = "Inline citation IDs match retrieved sources.";
                  } else if (item.citationAudit.available_ids.length > 0) {
                    citationAuditText = "Sources were retrieved for this explanation.";
                  }
                }

                return (
                  <View
                    style={[
                      styles.messageItem,
                      item.role === "user" ? styles.userMessageItem : styles.assistantMessageItem,
                    ]}
                  >
                    <View
                      style={[
                        styles.bubble,
                        item.role === "user" ? styles.userBubble : styles.aiBubble,
                      ]}
                    >
                      {(() => {
                        const msgAttachments: MessageAttachment[] =
                          item.attachments && item.attachments.length > 0
                            ? item.attachments
                            : item.attachment
                              ? [item.attachment]
                              : [];
                        if (msgAttachments.length === 0) return null;
                        const renderedAttachments = msgAttachments.map(
                          (att: MessageAttachment, attIdx: number) =>
                            isImageAttachment(att) ? (
                              <Pressable
                                key={`${item.id}-att-${attIdx}`}
                                onPress={() =>
                                  setPreviewImage({
                                    uri: att.previewUrl || att.url,
                                    filename: att.filename,
                                  })
                                }
                                style={styles.userImageWrap}
                                accessibilityRole="button"
                                accessibilityLabel={`Preview image ${att.filename}`}
                              >
                                <Image
                                  source={{ uri: att.previewUrl || att.url }}
                                  style={[
                                    styles.userImagePreview,
                                    msgAttachments.length > 1 && { width: 150, height: 118 },
                                  ]}
                                  resizeMode="cover"
                                />
                                <Text
                                  style={[
                                    styles.userImageCaption,
                                    msgAttachments.length > 1 && { maxWidth: 150 },
                                    item.role !== "user" && { color: colors.textSecondary },
                                  ]}
                                  numberOfLines={1}
                                >
                                  {[att.filename, formatFileSize(att.sizeBytes)]
                                    .filter(Boolean)
                                    .join(" · ")}
                                </Text>
                              </Pressable>
                            ) : (
                              <Pressable
                                key={`${item.id}-att-${attIdx}`}
                                onPress={() => {
                                  if (isAudioAttachment(att) && att.url) {
                                    setPreviewAudio({
                                      uri: att.url,
                                      filename: att.filename,
                                      contentType: att.contentType,
                                    });
                                  } else if (att.url && /^https?:\/\//i.test(att.url)) {
                                    void WebBrowser.openBrowserAsync(att.url);
                                  }
                                }}
                                style={[
                                  styles.userDocCard,
                                  item.role !== "user" && styles.assistantDocCard,
                                ]}
                                accessibilityRole="button"
                                accessibilityLabel={
                                  isAudioAttachment(att)
                                    ? `Play audio ${att.filename}`
                                    : `Open document ${att.filename}`
                                }
                              >
                                <View
                                  style={[
                                    styles.userDocIconWrap,
                                    item.role !== "user" && {
                                      backgroundColor: colors.primarySoft,
                                    },
                                  ]}
                                >
                                  <Feather
                                    name={isAudioAttachment(att) ? "play-circle" : "file-text"}
                                    size={16}
                                    color={item.role === "user" ? colors.white : colors.primary}
                                  />
                                </View>
                                <View style={styles.userDocMeta}>
                                  <Text
                                    style={[
                                      styles.userDocName,
                                      item.role !== "user" && { color: colors.text },
                                    ]}
                                    numberOfLines={1}
                                  >
                                    {att.filename}
                                  </Text>
                                  <Text
                                    style={[
                                      styles.userDocType,
                                      item.role !== "user" && { color: colors.textMuted },
                                    ]}
                                  >
                                    {[getAttachmentExtLabel(att), formatFileSize(att.sizeBytes)]
                                      .filter(Boolean)
                                      .join(" · ")}
                                  </Text>
                                </View>
                                <Feather
                                  name="external-link"
                                  size={14}
                                  color={
                                    item.role === "user"
                                      ? colors.primaryMutedText
                                      : colors.textMuted
                                  }
                                />
                              </Pressable>
                            ),
                        );

                        if (msgAttachments.length === 1) {
                          return (
                            <View style={{ marginBottom: item.content ? 6 : 0 }}>
                              {renderedAttachments}
                            </View>
                          );
                        }
                        return (
                          <ScrollView
                            horizontal
                            showsHorizontalScrollIndicator={false}
                            contentContainerStyle={{ gap: 8 }}
                            style={{
                              flexGrow: 0,
                              flexShrink: 0,
                              marginBottom: item.content ? 6 : 0,
                            }}
                          >
                            {renderedAttachments}
                          </ScrollView>
                        );
                      })()}

                      {item.role === "assistant" && item.billingEstimate ? (
                        <View
                          style={{
                            marginBottom: 8,
                            padding: 9,
                            borderRadius: 10,
                            backgroundColor: colors.primarySoft,
                          }}
                        >
                          <Text style={{ color: colors.primary, fontSize: 12, fontWeight: "700" }}>
                            Estimated credit hold:{" "}
                            {item.billingEstimate.estimatedCredits.toLocaleString()} credits
                          </Text>
                          <Text
                            style={{
                              color: colors.textMuted,
                              fontSize: 11,
                              marginTop: 3,
                            }}
                          >
                            {item.billingEstimate.includedCredits.toLocaleString()} from monthly
                            allowance · {item.billingEstimate.purchasedCredits.toLocaleString()} from
                            purchased credits.
                          </Text>
                          <Text
                            style={{
                              color: colors.textMuted,
                              fontSize: 11,
                              marginTop: 3,
                            }}
                          >
                            Temporary reservation. Final charge uses measured AI usage; unused
                            credits are released.
                          </Text>
                        </View>
                      ) : null}

                      {/* Top of AI bubble: Thinking indicator & clickable tool calls */}
                      {showInitialThinking ? (
                        <View style={styles.thinkingPillTop}>
                          <ThinkingShimmer label="Thinking…" colors={colors} />
                        </View>
                      ) : null}

                      {item.role === "assistant" && steps.length > 0 ? (
                        <View style={styles.stepsContainer}>
                          {steps.map((st) => {
                            const isExpanded = expandedStepId === st.id;
                            return (
                              <Pressable
                                key={st.id}
                                onPress={() => setExpandedStepId(isExpanded ? null : st.id)}
                                style={styles.stepPill}
                              >
                                <View style={styles.stepRow}>
                                  {st.status === "active" || st.status === "waiting" ? (
                                    <ActivityIndicator size="small" color={colors.primary} />
                                  ) : (
                                    <Ionicons
                                      name={
                                        st.status === "error" ? "alert-circle" : "checkmark-circle"
                                      }
                                      size={15}
                                      color={st.status === "error" ? colors.danger : colors.success}
                                    />
                                  )}
                                  {st.status === "active" || st.status === "waiting" ? (
                                    <ThinkingShimmer label={st.label} colors={colors} />
                                  ) : (
                                    <Text style={styles.stepLabel} numberOfLines={1}>
                                      {st.label}
                                    </Text>
                                  )}
                                  <Ionicons
                                    name={isExpanded ? "chevron-up" : "chevron-down"}
                                    size={14}
                                    color={colors.textMuted}
                                  />
                                </View>
                                {isExpanded ? (
                                  <View style={styles.stepDetailBox}>
                                    <Text style={styles.stepDetailTool}>Status: {st.status}</Text>
                                    {st.detail ? <RichMessageText content={st.detail} /> : null}
                                  </View>
                                ) : null}
                              </Pressable>
                            );
                          })}
                        </View>
                      ) : null}

                      {item.content ? (
                        <RichMessageText
                          content={item.content}
                          isUser={item.role === "user"}
                          streaming={isLastStreaming}
                        />
                      ) : null}
                      {item.role === "assistant" &&
                      (item.status === "interrupted" || item.status === "failed") ? (
                        <Text style={{ color: colors.warning, fontSize: 12, marginTop: 6 }}>
                          {item.errorText ||
                            "This response was interrupted. Your partial answer is saved; tap retry."}
                        </Text>
                      ) : item.role === "assistant" &&
                        item.status === "streaming" &&
                        !isLastStreaming ? (
                        <Text style={{ color: colors.textMuted, fontSize: 12, marginTop: 6 }}>
                          This response may still be generating. Refresh the conversation to check.
                        </Text>
                      ) : null}

                      {item.sources && item.sources.length > 0 ? (
                        <View style={styles.sourcesWrap}>
                          <Pressable
                            onPress={() =>
                              setExpandedSourcesMsgIds((prev) => ({
                                ...prev,
                                [item.id]: !prev[item.id],
                              }))
                            }
                            accessibilityRole="button"
                            accessibilityLabel={
                              expandedSourcesMsgIds[item.id]
                                ? "Hide sources and references"
                                : `Show ${item.sources.length} sources and references`
                            }
                            style={[
                              styles.sourcesHeader,
                              { justifyContent: "space-between", paddingVertical: 2 },
                            ]}
                          >
                            <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
                              <Ionicons
                                name="document-text-outline"
                                size={14}
                                color={colors.primary}
                              />
                              <Text style={styles.sourcesLabel}>
                                {item.sources.length}{" "}
                                {item.sources.length === 1 ? "source" : "sources"} · References
                              </Text>
                            </View>
                            <Ionicons
                              name={expandedSourcesMsgIds[item.id] ? "chevron-up" : "chevron-down"}
                              size={14}
                              color={colors.textMuted}
                            />
                          </Pressable>
                          {expandedSourcesMsgIds[item.id] ? (
                            <>
                              {item.sources.map((s, idx) => {
                                const rawUrl = s.url ?? s.source_url;
                                const safeUrl =
                                  rawUrl && /^https?:\/\//i.test(rawUrl) ? rawUrl : undefined;
                                const sourceId = s.id ?? s.citation_id ?? `S${idx + 1}`;
                                const sourceType = s.sourceType ?? s.source_type;
                                const pages = s.pageNumbers ?? s.page_numbers ?? [];
                                const meta = [
                                  s.curriculum,
                                  s.subject,
                                  s.level,
                                  pages.length > 0 ? `p. ${pages.join(", ")}` : null,
                                ]
                                  .filter(Boolean)
                                  .join(" · ");

                                return (
                                  <Pressable
                                    key={`${item.id}-src-${sourceId}-${idx}`}
                                    onPress={() => {
                                      if (safeUrl) WebBrowser.openBrowserAsync(safeUrl);
                                    }}
                                    style={styles.sourceItem}
                                  >
                                    <View style={styles.sourceTopRow}>
                                      <Text style={styles.sourceId}>[{sourceId}]</Text>
                                      <Text
                                        style={[
                                          styles.sourceLink,
                                          !safeUrl && {
                                            color: colors.text,
                                            textDecorationLine: "none",
                                          },
                                        ]}
                                        numberOfLines={2}
                                      >
                                        {s.title || safeUrl || "Curriculum Source"}
                                      </Text>
                                      <Text style={styles.sourceBadge}>
                                        {sourceType === "private_note"
                                          ? "Your note"
                                          : s.sourceClass ||
                                            s.source_class ||
                                            sourceType ||
                                            "Reference"}
                                      </Text>
                                    </View>
                                    {meta ? <Text style={styles.sourceMeta}>{meta}</Text> : null}
                                  </Pressable>
                                );
                              })}
                              {citationAuditText ? (
                                <Text
                                  style={[
                                    styles.auditText,
                                    item.citationAudit?.has_unknown_ids && {
                                      color: colors.warning,
                                    },
                                  ]}
                                >
                                  {citationAuditText}
                                </Text>
                              ) : null}
                            </>
                          ) : null}
                        </View>
                      ) : null}
                    </View>
                    {item.role === "assistant" &&
                    !isLastStreaming &&
                    item.status !== "streaming" &&
                    (item.content || item.errorText) ? (
                      <View style={styles.msgActionRow}>
                        {item.content ? (
                          <>
                            <Pressable
                              onPress={() => {
                                if (speakingMsgId === item.id) {
                                  Speech.stop();
                                  setSpeakingMsgId(null);
                                  return;
                                }
                                Speech.stop();
                                setSpeakingMsgId(item.id);
                                const spokenText = formatTextForSpeech(item.content);
                                if (!spokenText) {
                                  setSpeakingMsgId(null);
                                  return;
                                }
                                Speech.speak(spokenText, {
                                  onDone: () => setSpeakingMsgId(null),
                                  onStopped: () => setSpeakingMsgId(null),
                                  onError: () => setSpeakingMsgId(null),
                                });
                              }}
                              style={styles.msgActionBtn}
                              accessibilityRole="button"
                              accessibilityLabel={
                                speakingMsgId === item.id
                                  ? "Stop reading response"
                                  : "Read response aloud"
                              }
                            >
                              <Ionicons
                                name={
                                  speakingMsgId === item.id
                                    ? "volume-mute-outline"
                                    : "volume-high-outline"
                                }
                                size={16}
                                color={
                                  speakingMsgId === item.id ? colors.primary : colors.textMuted
                                }
                              />
                            </Pressable>
                            <Pressable
                              onPress={async () => {
                                await Clipboard.setStringAsync(item.content);
                                toast.success("Copied to clipboard.");
                              }}
                              style={styles.msgActionBtn}
                              accessibilityRole="button"
                              accessibilityLabel="Copy response"
                            >
                              <Feather name="copy" size={15} color={colors.textMuted} />
                            </Pressable>
                            <Pressable
                              onPress={() =>
                                Share.share({
                                  message: `${item.content}\n\n— Shared from GilaniAI (https://gilaniai.site)`,
                                })
                              }
                              style={styles.msgActionBtn}
                              accessibilityRole="button"
                              accessibilityLabel="Share response"
                            >
                              <Feather name="share-2" size={15} color={colors.textMuted} />
                            </Pressable>
                          </>
                        ) : null}
                        <Pressable
                          onPress={() => handleRegenerate(item.id)}
                          style={styles.msgActionBtn}
                          accessibilityRole="button"
                          accessibilityLabel="Retry response"
                        >
                          <Feather name="rotate-cw" size={15} color={colors.textMuted} />
                        </Pressable>
                        {item.content && isPersisted ? (
                          <>
                            <Pressable
                              onPress={() => handleFeedback(item.id, "up")}
                              style={[
                                styles.feedbackPill,
                                item.feedback === "up" && styles.feedbackPillUp,
                              ]}
                              accessibilityRole="button"
                              accessibilityLabel="Mark response helpful"
                              accessibilityState={{ selected: item.feedback === "up" }}
                            >
                              <Feather
                                name="thumbs-up"
                                size={14}
                                color={item.feedback === "up" ? colors.success : colors.textMuted}
                              />
                            </Pressable>
                            <Pressable
                              onPress={() => handleFeedback(item.id, "down")}
                              style={[
                                styles.feedbackPill,
                                item.feedback === "down" && styles.feedbackPillDown,
                              ]}
                              accessibilityRole="button"
                              accessibilityLabel="Mark response not helpful"
                              accessibilityState={{ selected: item.feedback === "down" }}
                            >
                              <Feather
                                name="thumbs-down"
                                size={14}
                                color={item.feedback === "down" ? colors.danger : colors.textMuted}
                              />
                            </Pressable>
                          </>
                        ) : null}
                      </View>
                    ) : null}

                    {item.role === "user" && isPersisted && !streaming ? (
                      <View style={styles.userActionRow}>
                        <Pressable
                          onPress={async () => {
                            await Clipboard.setStringAsync(item.content);
                            toast.success("Copied to clipboard.");
                          }}
                          style={styles.msgActionBtn}
                          accessibilityRole="button"
                          accessibilityLabel="Copy your message"
                        >
                          <Feather name="copy" size={14} color={colors.textMuted} />
                        </Pressable>
                        <Pressable
                          onPress={() => {
                            setEditingMessageId(item.id);
                            setEditingText(item.content);
                          }}
                          style={styles.msgActionBtn}
                          accessibilityRole="button"
                          accessibilityLabel="Edit your message"
                        >
                          <Feather name="edit-2" size={14} color={colors.textMuted} />
                        </Pressable>
                        <Pressable
                          onPress={() => handleRetryUserMessage(item.id)}
                          style={styles.msgActionBtn}
                          accessibilityRole="button"
                          accessibilityLabel="Retry this message"
                        >
                          <Feather name="rotate-cw" size={14} color={colors.textMuted} />
                        </Pressable>
                        <Pressable
                          onPress={() => handleDeleteMessage(item.id)}
                          style={styles.msgActionBtn}
                          accessibilityRole="button"
                          accessibilityLabel="Delete your message"
                        >
                          <Feather name="trash-2" size={14} color={colors.textMuted} />
                        </Pressable>
                      </View>
                    ) : null}
                  </View>
                );
              }}
            />

            <View style={styles.composerDock}>
              {recordingAudio ? (
                <View style={styles.recordingBanner}>
                  <View style={styles.recordingDot} />
                  <Text style={styles.recordingText}>
                    {`Recording voice note ${Math.floor(recordingSeconds / 60)}:${String(recordingSeconds % 60).padStart(2, "0")} · Release to attach`}
                  </Text>
                </View>
              ) : null}
              <AttachmentStrip
                items={attachments}
                onRemove={handleRemoveAttachment}
                onRetry={handleRetryAttachment}
                onPreviewImage={(uri, filename) => setPreviewImage({ uri, filename })}
                onPreviewAudio={(uri, filename, contentType) =>
                  setPreviewAudio({ uri, filename, contentType })
                }
              />

              <View style={styles.composerOuter}>
                {attachMenuOpen ? (
                  <View style={styles.attachMenu}>
                    <Pressable
                      onPress={() => {
                        setAttachMenuOpen(false);
                        void handlePickDocument();
                      }}
                      style={({ pressed }) => [
                        styles.attachMenuItem,
                        pressed && styles.attachMenuItemPressed,
                      ]}
                    >
                      <Ionicons name="document-text-outline" size={18} color={colors.primary} />
                      <Text style={styles.attachMenuText}>Document</Text>
                    </Pressable>
                    <Pressable
                      onPress={() => {
                        setAttachMenuOpen(false);
                        void handlePickImage(false);
                      }}
                      style={({ pressed }) => [
                        styles.attachMenuItem,
                        pressed && styles.attachMenuItemPressed,
                      ]}
                    >
                      <Ionicons name="image-outline" size={18} color={colors.primary} />
                      <Text style={styles.attachMenuText}>Photo</Text>
                    </Pressable>
                    <Pressable
                      onPress={() => {
                        setAttachMenuOpen(false);
                        void handlePickImage(true);
                      }}
                      style={({ pressed }) => [
                        styles.attachMenuItem,
                        pressed && styles.attachMenuItemPressed,
                      ]}
                    >
                      <Ionicons name="camera-outline" size={18} color={colors.primary} />
                      <Text style={styles.attachMenuText}>Camera</Text>
                    </Pressable>
                    {Platform.OS !== "web" ? (
                      <Pressable
                        onPress={() => {
                          setAttachMenuOpen(false);
                          void toggleVoiceNoteRecording();
                        }}
                        style={({ pressed }) => [
                          styles.attachMenuItem,
                          pressed && styles.attachMenuItemPressed,
                        ]}
                      >
                        <Ionicons name="mic-circle-outline" size={18} color={colors.primary} />
                        <Text style={styles.attachMenuText}>
                          {recordingAudio ? "Stop Recording" : "Voice Note"}
                        </Text>
                      </Pressable>
                    ) : null}
                  </View>
                ) : null}

                <View style={styles.composerBox}>
                  <TextInput
                    accessibilityLabel="Message for AI Tutor"
                    ref={composerInputRef}
                    value={input}
                    onChangeText={setInput}
                    onFocus={() => setAttachMenuOpen(false)}
                    editable={messageQuotaRemaining !== 0}
                    placeholder={
                      messageQuotaRemaining === 0
                        ? "Daily tutor message limit reached. Resets at midnight EAT."
                        : messages.length === 0
                          ? "How can I help you study today?"
                          : "Reply to GilaniAI..."
                    }
                    placeholderTextColor={colors.textMuted}
                    multiline
                    style={[
                      styles.composerInput,
                      messageQuotaRemaining === 0 && styles.sendDisabled,
                    ]}
                  />
                  <View style={styles.composerToolbar}>
                    <View style={styles.composerActions}>
                      <Pressable
                        onPress={() => setAttachMenuOpen((prev: any) => !prev)}
                        disabled={
                          attachments.length >= MAX_ATTACHMENTS ||
                          streaming ||
                          messageQuotaRemaining === 0
                        }
                        accessibilityLabel="Attach document, photo, or camera"
                        style={[
                          styles.attachBtn,
                          attachMenuOpen && styles.attachBtnActive,
                          (attachments.length >= MAX_ATTACHMENTS ||
                            streaming ||
                            messageQuotaRemaining === 0) &&
                            styles.sendDisabled,
                        ]}
                      >
                        <Ionicons
                          name="attach"
                          size={20}
                          color={attachMenuOpen ? colors.primary : colors.textSecondary}
                        />
                      </Pressable>
                      <Pressable
                        delayLongPress={250}
                        onLongPress={() => {
                          setAttachMenuOpen(false);
                          if (Platform.OS !== "web" && !recordingAudio) {
                            holdRecordingRef.current = true;
                            void toggleVoiceNoteRecording();
                          }
                        }}
                        onPressOut={() => {
                          if (holdRecordingRef.current) {
                            holdRecordingRef.current = false;
                            if (voiceNoteModeRef.current) {
                              ExpoSpeechRecognitionModule?.stop?.();
                            }
                          }
                        }}
                        onPress={() => {
                          setAttachMenuOpen(false);
                          if (holdRecordingRef.current) return;
                          if (recordingAudio) {
                            void toggleVoiceNoteRecording();
                          } else {
                            void toggleDictation();
                          }
                        }}
                        disabled={streaming || messageQuotaRemaining === 0}
                        accessibilityLabel={
                          recordingAudio
                            ? "Release to attach voice note"
                            : listening
                              ? "Stop voice dictation"
                              : "Tap for dictation, hold to record voice note"
                        }
                        style={[
                          styles.attachBtn,
                          recordingAudio && styles.recordingMicBtn,
                          (streaming || messageQuotaRemaining === 0) && styles.sendDisabled,
                        ]}
                      >
                        <Ionicons
                          name={
                            recordingAudio ? "stop-circle" : listening ? "mic-off" : "mic-outline"
                          }
                          size={20}
                          color={recordingAudio || listening ? colors.danger : colors.textSecondary}
                        />
                      </Pressable>
                    </View>

                    <Pressable
                      onPress={() => {
                        setAttachMenuOpen(false);
                        if (streaming) {
                          handleStopStreaming();
                        } else {
                          void handleSend();
                        }
                      }}
                      disabled={
                        !streaming &&
                        (isUploadingAny ||
                          (!input.trim() && !hasReadyAttachments) ||
                          messageQuotaRemaining === 0)
                      }
                      accessibilityLabel={streaming ? "Stop generating" : "Send message"}
                      style={[
                        styles.sendBtn,
                        streaming && styles.stopBtn,
                        !streaming &&
                          (isUploadingAny ||
                            (!input.trim() && !hasReadyAttachments) ||
                            messageQuotaRemaining === 0) &&
                          styles.sendDisabled,
                      ]}
                    >
                      <Ionicons name={streaming ? "stop" : "send"} size={16} color={colors.white} />
                    </Pressable>
                  </View>
                </View>
              </View>

              <Pressable
                onPress={() => WebBrowser.openBrowserAsync(SITE_LINKS.aiDisclaimerFaq)}
                style={styles.disclaimerWrap}
              >
                <Text style={styles.disclaimerText}>
                  GilaniAI can make mistakes. Always verify important formulas.
                </Text>
              </Pressable>
            </View>
          </KeyboardAvoidingView>
        </View>
      )}

      <TutorModals
        threadsModalOpen={threadsModalOpen}
        onCloseThreadsModal={() => setThreadsModalOpen(false)}
        onNewSession={handleNewSession}
        onOpenRename={() => {
          setRenameTitle(activeThread?.title || "");
          setRenameSubject(activeThread?.subject || "");
          setRenameOpen(true);
        }}
        onShareThread={handleExport}
        onOpenEscalate={() => setEscalateOpen(true)}
        threadSearch={threadSearch}
        onChangeThreadSearch={setThreadSearch}
        filteredThreads={filteredThreads}
        threadsCount={threads.length}
        threadsTotal={threadsTotal}
        loadingMoreThreads={loadingMoreThreads}
        onLoadMoreThreads={handleLoadMoreThreads}
        activeThreadId={activeThreadId}
        onSelectThread={(id) => setActiveThreadId(id)}
        onDeleteThread={handleDeleteThread}
        renameOpen={renameOpen}
        onCloseRename={() => setRenameOpen(false)}
        renameTitle={renameTitle}
        onChangeRenameTitle={setRenameTitle}
        renameSubject={renameSubject}
        onChangeRenameSubject={setRenameSubject}
        onSaveRename={handleSaveThreadRename}
        editingMessageId={editingMessageId}
        onCloseEditingMessage={() => setEditingMessageId(null)}
        editingText={editingText}
        onChangeEditingText={setEditingText}
        onSaveEditedMessage={handleSaveEditedMessage}
        escalateOpen={escalateOpen}
        onCloseEscalate={() => setEscalateOpen(false)}
        teacherEmail={teacherEmail}
        onChangeTeacherEmail={setTeacherEmail}
        escalateReason={escalateReason}
        onChangeEscalateReason={setEscalateReason}
        escalating={escalating}
        onSubmitEscalate={handleEscalate}
      />
      <AudioPreviewModal
        visible={Boolean(previewAudio)}
        uri={previewAudio?.uri ?? null}
        filename={previewAudio?.filename || "Voice Note"}
        contentType={previewAudio?.contentType}
        onClose={() => setPreviewAudio(null)}
      />
      <Modal
        visible={Boolean(previewImage)}
        transparent
        animationType="fade"
        onRequestClose={() => setPreviewImage(null)}
      >
        <View style={styles.imageModalBackdrop}>
          <View style={styles.imageModalHeader}>
            <Text style={styles.imageModalTitle} numberOfLines={1}>
              {previewImage?.filename || "Attachment"}
            </Text>
            <Pressable
              onPress={() => setPreviewImage(null)}
              hitSlop={12}
              accessibilityRole="button"
              accessibilityLabel="Close image preview"
            >
              <Feather name="x" size={24} color={colors.white} />
            </Pressable>
          </View>
          {previewImage ? (
            <Image
              source={{ uri: previewImage.uri }}
              style={styles.imageModalFull}
              resizeMode="contain"
            />
          ) : null}
        </View>
      </Modal>
    </View>
  );
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    root: { flex: 1, backgroundColor: colors.bg },
    flex: { flex: 1 },
    center: { flex: 1, justifyContent: "center", alignItems: "center" },
    header: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "space-between",
      paddingHorizontal: 14,
      paddingVertical: 10,
      backgroundColor: colors.surface,
      borderBottomWidth: 1,
      borderBottomColor: colors.border,
    },
    headerLeft: {
      flex: 1,
      flexDirection: "row",
      alignItems: "center",
      gap: 8,
      marginRight: 8,
    },
    headerTitle: { fontSize: 16, fontWeight: "700", color: colors.text },
    headerSub: { fontSize: 12, color: colors.textMuted },
    headerActions: { flexDirection: "row", alignItems: "center", gap: 6 },
    iconBtn: { padding: 5 },
    teacherBtn: {
      flexDirection: "row",
      alignItems: "center",
      gap: 4,
      backgroundColor: colors.primarySoft,
      paddingHorizontal: 9,
      paddingVertical: 6,
      borderRadius: 8,
    },
    teacherBtnText: { fontSize: 12, fontWeight: "700", color: colors.primary },
    newBtn: { backgroundColor: colors.primary, padding: 6, borderRadius: 8 },
    claudeNewChatBtn: {
      width: 36,
      height: 36,
      borderRadius: 10,
      alignItems: "center",
      justifyContent: "center",
    },
    quotaBanner: {
      flexDirection: "row",
      alignItems: "center",
      gap: 8,
      backgroundColor: colors.warningSoft,
      paddingHorizontal: 14,
      paddingVertical: 8,
      borderBottomWidth: 1,
      borderBottomColor: colors.border,
    },
    quotaBannerText: { flex: 1, fontSize: 13, color: colors.text },
    quotaUpgrade: { fontSize: 13, fontWeight: "800", color: colors.primary },
    listContent: { padding: 14, gap: 12, flexGrow: 1 },
    loadOlderBtn: {
      alignSelf: "center",
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 999,
      paddingHorizontal: 14,
      paddingVertical: 6,
      marginBottom: 4,
    },
    loadOlderText: { fontSize: 13, fontWeight: "600", color: colors.primary },
    emptyBox: {
      marginTop: 48,
      alignItems: "center",
      paddingHorizontal: 20,
      gap: 8,
    },
    emptyTitle: {
      fontSize: 17,
      fontWeight: "700",
      color: colors.text,
      textAlign: "center",
    },
    emptySub: { fontSize: 14, color: colors.textMuted, textAlign: "center" },
    messageItem: { width: "100%", minWidth: 0, gap: 2 },
    userMessageItem: { alignItems: "flex-end" },
    assistantMessageItem: { alignItems: "flex-start" },
    bubble: {
      maxWidth: "92%",
      borderRadius: 16,
      paddingHorizontal: 14,
      paddingVertical: 11,
      gap: 6,
      minWidth: 0,
      flexShrink: 1,
    },
    userBubble: { alignSelf: "flex-end", backgroundColor: colors.primary },
    aiBubble: {
      alignSelf: "stretch",
      width: "100%",
      maxWidth: "100%",
      minWidth: 0,
      flexShrink: 1,
      backgroundColor: "transparent",
      borderWidth: 0,
      paddingHorizontal: 6,
      paddingVertical: 4,
    },
    attachChip: {
      flexDirection: "row",
      alignItems: "center",
      gap: 4,
      marginBottom: 4,
    },
    attachText: { fontSize: 13, fontWeight: "600", color: colors.primary },
    userImageWrap: {
      gap: 4,
      marginBottom: 4,
    },
    userImagePreview: {
      width: 210,
      height: 155,
      borderRadius: 12,
      backgroundColor: colors.surfaceMuted,
    },
    userImageCaption: {
      fontSize: 12,
      fontWeight: "600",
      color: colors.primaryMutedText,
      maxWidth: 210,
    },
    userDocCard: {
      flexDirection: "row",
      alignItems: "center",
      gap: 10,
      paddingHorizontal: 10,
      paddingVertical: 8,
      borderRadius: 12,
      backgroundColor: "rgba(255,255,255,0.14)",
      marginBottom: 4,
      minWidth: 180,
      maxWidth: 260,
    },
    assistantDocCard: {
      backgroundColor: colors.surfaceMuted,
      borderWidth: 1,
      borderColor: colors.border,
    },
    userDocIconWrap: {
      width: 32,
      height: 32,
      borderRadius: 8,
      backgroundColor: "rgba(255,255,255,0.18)",
      alignItems: "center",
      justifyContent: "center",
    },
    userDocMeta: {
      flex: 1,
      minWidth: 0,
    },
    userDocName: {
      fontSize: 13,
      fontWeight: "600",
      color: colors.white,
    },
    userDocType: {
      fontSize: 11,
      fontWeight: "700",
      color: colors.primaryMutedText,
    },
    thinkingPillTop: {
      flexDirection: "row",
      alignItems: "center",
      gap: 8,
      alignSelf: "flex-start",
      backgroundColor: "transparent",
      paddingHorizontal: 0,
      paddingVertical: 4,
    },
    thinkingPillText: {
      fontSize: 13.5,
      fontWeight: "600",
      color: colors.textSecondary,
    },
    stepsContainer: { gap: 4, marginBottom: 4, backgroundColor: "transparent" },
    stepPill: {
      backgroundColor: "transparent",
      borderWidth: 0,
      paddingHorizontal: 0,
      paddingVertical: 3,
      gap: 4,
    },
    stepRow: { flexDirection: "row", alignItems: "center", gap: 8 },
    stepLabel: {
      flex: 1,
      fontSize: 13,
      fontWeight: "600",
      color: colors.text,
    },
    stepDetailBox: {
      borderTopWidth: 1,
      borderTopColor: colors.border,
      paddingTop: 6,
      gap: 2,
    },
    stepDetailTool: {
      fontSize: 11,
      fontWeight: "700",
      color: colors.textMuted,
    },
    stepDetailText: { fontSize: 12, color: colors.textSecondary },
    sourcesWrap: {
      marginTop: 8,
      paddingTop: 10,
      borderTopWidth: 1,
      borderTopColor: colors.border,
      gap: 8,
    },
    sourcesHeader: { flexDirection: "row", alignItems: "center", gap: 6 },
    sourcesLabel: { fontSize: 13, fontWeight: "700", color: colors.text },
    sourceItem: { gap: 2 },
    sourceTopRow: {
      flexDirection: "row",
      alignItems: "center",
      gap: 6,
      flexWrap: "wrap",
    },
    sourceId: {
      fontFamily: "monospace",
      fontSize: 11,
      fontWeight: "700",
      color: colors.text,
      backgroundColor: colors.surfaceMuted,
      paddingHorizontal: 5,
      paddingVertical: 2,
      borderRadius: 4,
    },
    sourceLink: {
      flexShrink: 1,
      fontSize: 13,
      fontWeight: "600",
      color: colors.primary,
      textDecorationLine: "underline",
    },
    sourceBadge: {
      fontSize: 10,
      fontWeight: "600",
      color: colors.textSecondary,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 999,
      paddingHorizontal: 7,
      paddingVertical: 2,
    },
    sourceMeta: { fontSize: 11, color: colors.textMuted, paddingLeft: 6 },
    auditText: { fontSize: 11, color: colors.textMuted, marginTop: 2 },
    msgActionRow: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "flex-start",
      alignSelf: "flex-start",
      gap: 8,
      marginTop: 2,
      paddingLeft: 4,
    },
    msgActionBtn: {
      width: 44,
      height: 44,
      borderRadius: 8,
      alignItems: "center",
      justifyContent: "center",
    },
    feedbackPill: {
      width: 44,
      height: 44,
      borderRadius: 999,
      alignItems: "center",
      justifyContent: "center",
    },
    feedbackPillUp: {
      backgroundColor: colors.successSoft,
    },
    feedbackPillDown: {
      backgroundColor: colors.dangerSoft,
    },
    copyText: { fontSize: 12, color: colors.textMuted },
    userActionRow: {
      flexDirection: "row",
      justifyContent: "flex-end",
      alignSelf: "flex-end",
      gap: 8,
      marginTop: 2,
      paddingRight: 4,
    },
    userActionText: {
      fontSize: 12,
      color: colors.primaryMutedText,
      fontWeight: "600",
    },
    pendingAttachment: {
      flexDirection: "row",
      alignItems: "center",
      gap: 10,
      marginHorizontal: 4,
      marginBottom: 8,
      backgroundColor: colors.surface,
      paddingHorizontal: 10,
      paddingVertical: 8,
      borderRadius: 14,
      borderWidth: 1,
      borderColor: "rgba(212, 117, 74, 0.35)",
    },
    pendingThumbWrap: {
      position: "relative",
      width: 48,
      height: 48,
      borderRadius: 10,
      overflow: "hidden",
      flexShrink: 0,
    },
    pendingThumb: {
      width: 48,
      height: 48,
      borderRadius: 10,
      backgroundColor: colors.surfaceMuted,
    },
    pendingDocIcon: {
      width: 48,
      height: 48,
      borderRadius: 10,
      backgroundColor: colors.primarySoft,
      alignItems: "center",
      justifyContent: "center",
    },
    pendingThumbOverlay: {
      position: "absolute",
      top: 0,
      right: 0,
      bottom: 0,
      left: 0,
      backgroundColor: "rgba(0,0,0,0.45)",
      alignItems: "center",
      justifyContent: "center",
    },
    pendingMeta: {
      flex: 1,
      minWidth: 0,
      gap: 2,
    },
    pendingAttachmentText: {
      fontSize: 13.5,
      fontWeight: "600",
      color: colors.text,
    },
    pendingAttachmentSub: {
      fontSize: 11.5,
      fontWeight: "600",
      color: colors.textMuted,
    },
    pendingProgressTrack: {
      height: 3,
      width: "100%",
      borderRadius: 999,
      backgroundColor: colors.surfaceMuted,
      overflow: "hidden",
      marginTop: 3,
    },
    pendingProgressFill: {
      height: "100%",
      borderRadius: 999,
      backgroundColor: colors.primary,
    },
    pendingRemoveBtn: {
      width: 28,
      height: 28,
      borderRadius: 14,
      backgroundColor: colors.surfaceMuted,
      alignItems: "center",
      justifyContent: "center",
      flexShrink: 0,
    },
    imageModalBackdrop: {
      flex: 1,
      backgroundColor: "rgba(0,0,0,0.94)",
      paddingTop: 48,
      paddingBottom: 24,
      paddingHorizontal: 16,
    },
    imageModalHeader: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "space-between",
      gap: 12,
      marginBottom: 12,
    },
    imageModalTitle: {
      flex: 1,
      fontSize: 15,
      fontWeight: "600",
      color: colors.white,
    },
    imageModalFull: {
      flex: 1,
      width: "100%",
    },
    composerDock: {
      width: "100%",
      paddingTop: 0,
      paddingBottom: 6,
      flexShrink: 0,
    },
    composerOuter: {
      position: "relative",
      borderWidth: 1,
      borderColor: "rgba(212, 117, 74, 0.45)",
      borderRadius: 16,
      paddingHorizontal: 12,
      paddingTop: 0,
      paddingBottom: 0,
      backgroundColor: colors.primarySoft,
    },
    attachMenu: {
      position: "absolute",
      bottom: "100%",
      left: 12,
      marginBottom: 8,
      width: 180,
      borderRadius: 14,
      borderWidth: 1,
      borderColor: colors.borderStrong,
      backgroundColor: colors.surface,
      padding: 6,
      shadowColor: "#000",
      shadowOpacity: 0.14,
      shadowRadius: 10,
      shadowOffset: { width: 0, height: 4 },
      elevation: 8,
      zIndex: 30,
      gap: 2,
    },
    attachMenuItem: {
      flexDirection: "row",
      alignItems: "center",
      gap: 10,
      paddingHorizontal: 10,
      paddingVertical: 10,
      borderRadius: 10,
    },
    attachMenuItemPressed: {
      backgroundColor: colors.surfaceMuted,
    },
    attachMenuText: {
      fontSize: 14,
      fontWeight: "600",
      color: colors.text,
    },
    composerBox: {
      borderWidth: 0,
      borderRadius: 28,
      backgroundColor: "transparent",
      paddingHorizontal: 14,
      paddingTop: 8,
      paddingBottom: 8,
    },
    composerInput: {
      width: "100%",
      maxHeight: 132,
      minHeight: 38,
      paddingHorizontal: 2,
      paddingTop: 4,
      paddingBottom: 8,
      borderRadius: 0,
      backgroundColor: "transparent",
      fontSize: 16,
      lineHeight: 22,
      color: colors.text,
    },
    composerToolbar: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "space-between",
      paddingTop: 0,
    },
    composerActions: {
      flexDirection: "row",
      alignItems: "center",
      gap: 2,
    },
    attachBtn: {
      width: 44,
      height: 44,
      alignItems: "center",
      justifyContent: "center",
      borderRadius: 10,
    },
    attachBtnActive: {
      backgroundColor: colors.surfaceMuted,
    },
    recordingMicBtn: {
      backgroundColor: colors.dangerSoft,
    },
    recordingBanner: {
      flexDirection: "row",
      alignItems: "center",
      gap: 8,
      marginBottom: 8,
      paddingHorizontal: 12,
      paddingVertical: 8,
      borderRadius: 12,
      backgroundColor: colors.dangerSoft,
      borderWidth: 1,
      borderColor: colors.danger,
    },
    recordingDot: {
      width: 9,
      height: 9,
      borderRadius: 5,
      backgroundColor: colors.danger,
    },
    recordingText: {
      fontSize: 13,
      fontWeight: "600",
      color: colors.danger,
    },
    sendBtn: {
      backgroundColor: colors.primary,
      borderRadius: 12,
      width: 44,
      height: 44,
      justifyContent: "center",
      alignItems: "center",
    },
    stopBtn: { backgroundColor: colors.danger },
    sendDisabled: { opacity: 0.4 },
    disclaimerWrap: {
      backgroundColor: "transparent",
      paddingTop: 2,
      paddingBottom: 0,
      alignItems: "center",
    },
    disclaimerText: {
      fontSize: 11,
      color: colors.textMuted,
      textDecorationLine: "underline",
    },
    modalContainer: {
      flex: 1,
      backgroundColor: colors.bg,
      padding: 16,
      paddingTop: 48,
    },
    modalHeader: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
      marginBottom: 12,
    },
    modalTitle: { fontSize: 18, fontWeight: "800", color: colors.text },
    searchInput: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      backgroundColor: colors.surface,
      borderRadius: 12,
      paddingHorizontal: 12,
      paddingVertical: 10,
      fontSize: 15,
      color: colors.text,
    },
    threadRow: { flexDirection: "row", alignItems: "center", gap: 8 },
    threadSelect: {
      flex: 1,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 12,
      padding: 12,
    },
    threadSelectActive: {
      borderColor: colors.primary,
      backgroundColor: colors.primarySoft,
    },
    threadSelectText: { fontSize: 15, fontWeight: "600", color: colors.text },
    deleteThreadBtn: { padding: 10 },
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
    dialogTitle: { fontSize: 16, fontWeight: "700", color: colors.text },
    dialogInput: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      backgroundColor: colors.bg,
      borderRadius: 10,
      paddingHorizontal: 12,
      paddingVertical: 10,
      fontSize: 15,
      color: colors.text,
    },
    dialogActions: {
      flexDirection: "row",
      justifyContent: "flex-end",
      gap: 10,
      marginTop: 6,
    },
    cancelBtn: { paddingHorizontal: 14, paddingVertical: 10 },
    cancelBtnText: {
      fontSize: 14,
      fontWeight: "600",
      color: colors.textMuted,
    },
    submitBtn: {
      backgroundColor: colors.primary,
      borderRadius: 10,
      paddingHorizontal: 16,
      paddingVertical: 10,
    },
    submitBtnText: { fontSize: 14, fontWeight: "700", color: colors.white },
    splitPane: {
      flexDirection: "row",
    },
    splitSidebar: {
      width: 260,
      backgroundColor: colors.surface,
      borderRightWidth: 1,
      borderRightColor: colors.border,
      padding: 12,
      gap: 10,
    },
    splitSidebarHead: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "space-between",
    },
    splitSidebarTitle: {
      fontSize: 14,
      fontWeight: "800",
      color: colors.text,
    },
    splitSearchInput: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      borderRadius: 10,
      paddingHorizontal: 10,
      paddingVertical: 7,
      fontSize: 13,
      color: colors.text,
      backgroundColor: colors.bg,
    },
    splitThreadItem: {
      paddingHorizontal: 10,
      paddingVertical: 9,
      borderRadius: 10,
    },
    splitThreadItemActive: {
      backgroundColor: colors.primarySoft,
    },
    splitThreadTitle: {
      fontSize: 13.5,
      fontWeight: "600",
      color: colors.text,
    },
  });
