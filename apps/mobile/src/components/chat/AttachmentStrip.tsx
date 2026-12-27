import React, { useMemo } from "react";
import {
  ActivityIndicator,
  Image,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { Feather } from "@expo/vector-icons";
import { ThemeColors } from "../../theme/colors";
import { useTheme } from "../../theme/ThemeContext";
import { formatFileSize, MAX_ATTACHMENTS, PendingAttachmentItem } from "./attachmentTypes";

function getFileMeta(item: PendingAttachmentItem): {
  label: string;
  kindName: string;
  bg: string;
  fg: string;
  isImage: boolean;
  isAudio: boolean;
} {
  const mime = (item.contentType || "").toLowerCase();
  const extMatch = /\.([a-zA-Z0-9]{1,6})$/.exec(item.filename || "");
  const ext = extMatch ? extMatch[1].toUpperCase() : "";

  if (mime.startsWith("image/") || /\.(png|jpe?g|gif|webp|heic|heif|bmp)$/i.test(item.filename)) {
    return {
      label: ext || "IMG",
      kindName: "Image",
      bg: "rgba(16, 185, 129, 0.14)",
      fg: "#059669",
      isImage: true,
      isAudio: false,
    };
  }
  if (
    mime.startsWith("audio/") ||
    /\.(wav|mp3|m4a|mp4|webm|ogg|oga|flac|aac)$/i.test(item.filename)
  ) {
    return {
      label: ext || "AUDIO",
      kindName: "Voice note · Tap to play",
      bg: "rgba(212, 117, 74, 0.16)",
      fg: "#d4754a",
      isImage: false,
      isAudio: true,
    };
  }
  if (mime === "application/pdf" || ext === "PDF") {
    return {
      label: "PDF",
      kindName: "PDF document",
      bg: "rgba(239, 68, 68, 0.14)",
      fg: "#dc2626",
      isImage: false,
      isAudio: false,
    };
  }
  if (mime.includes("wordprocessingml") || ext === "DOCX" || ext === "DOC") {
    return {
      label: ext || "DOCX",
      kindName: "Word document",
      bg: "rgba(37, 99, 235, 0.14)",
      fg: "#2563eb",
      isImage: false,
      isAudio: false,
    };
  }
  if (
    mime.includes("spreadsheetml") ||
    mime.includes("opendocument.spreadsheet") ||
    mime === "text/csv" ||
    mime === "text/tab-separated-values" ||
    ext === "XLSX" ||
    ext === "ODS" ||
    ext === "CSV" ||
    ext === "TSV"
  ) {
    return {
      label: ext || "SHEET",
      kindName: "Spreadsheet",
      bg: "rgba(22, 163, 74, 0.14)",
      fg: "#16a34a",
      isImage: false,
      isAudio: false,
    };
  }
  if (mime.startsWith("text/") || ext === "TXT" || ext === "MD") {
    return {
      label: ext || "TEXT",
      kindName: "Text file",
      bg: "rgba(16, 185, 129, 0.14)",
      fg: "#059669",
      isImage: false,
      isAudio: false,
    };
  }
  return {
    label: ext || "FILE",
    kindName: "Document",
    bg: "rgba(212, 117, 74, 0.14)",
    fg: "#d4754a",
    isImage: false,
    isAudio: false,
  };
}

interface AttachmentStripProps {
  items: PendingAttachmentItem[];
  onRemove: (id: string) => void;
  onRetry: (item: PendingAttachmentItem) => void;
  onPreviewImage: (uri: string, filename: string) => void;
  onPreviewAudio?: (uri: string, filename: string, contentType?: string) => void;
}

export function AttachmentStrip({
  items,
  onRemove,
  onRetry,
  onPreviewImage,
  onPreviewAudio,
}: AttachmentStripProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);

  if (items.length === 0) return null;

  return (
    <View style={styles.container}>
      <Text style={styles.headerLabel}>
        {`ATTACHMENTS · ${items.length}/${MAX_ATTACHMENTS} ${items.length === 1 ? "FILE" : "FILES"}`}
      </Text>
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.scrollContent}
      >
        {items.map((item) => {
          const meta = getFileMeta(item);
          const sizeText = formatFileSize(item.sizeBytes);
          const previewUri = item.previewUrl || item.localUri || item.url;
          const canPreviewAudio = meta.isAudio && Boolean(previewUri) && Boolean(onPreviewAudio);
          const subtitle =
            item.status === "uploading"
              ? `Uploading${item.progress > 0 ? ` ${item.progress}%` : "…"}`
              : item.status === "error"
                ? "Failed · Tap to retry"
                : [sizeText, meta.kindName].filter(Boolean).join(" · ");

          return (
            <Pressable
              key={item.id}
              onPress={() => {
                if (item.status === "error") {
                  onRetry(item);
                } else if (meta.isImage && previewUri) {
                  onPreviewImage(previewUri, item.filename);
                } else if (canPreviewAudio && previewUri) {
                  onPreviewAudio?.(previewUri, item.filename, item.contentType);
                }
              }}
              style={[styles.card, item.status === "error" && styles.cardError]}
              accessibilityRole={
                item.status === "error" || meta.isImage || canPreviewAudio ? "button" : "text"
              }
              accessibilityLabel={`${item.filename}, ${subtitle}`}
              accessibilityHint={
                item.status === "error"
                  ? "Double tap to retry the upload."
                  : meta.isImage
                    ? "Double tap to preview this image."
                    : canPreviewAudio
                      ? "Double tap to replay this audio."
                      : undefined
              }
              disabled={item.status !== "error" && !meta.isImage && !canPreviewAudio}
            >
              <View style={styles.thumbWrap}>
                {meta.isImage && previewUri ? (
                  <Image source={{ uri: previewUri }} style={styles.thumb} resizeMode="cover" />
                ) : (
                  <View style={[styles.docBadge, { backgroundColor: meta.bg }]}>
                    <Feather
                      name={meta.isAudio ? "play-circle" : "file-text"}
                      size={16}
                      color={meta.fg}
                    />
                    <Text style={[styles.docBadgeText, { color: meta.fg }]}>{meta.label}</Text>
                  </View>
                )}
                {item.status === "uploading" ? (
                  <View style={styles.thumbOverlay}>
                    <ActivityIndicator size="small" color={colors.white} />
                  </View>
                ) : item.status === "error" ? (
                  <View style={styles.thumbOverlayError}>
                    <Feather name="rotate-cw" size={15} color={colors.white} />
                  </View>
                ) : null}
              </View>

              <View style={styles.meta}>
                <Text style={styles.filename} numberOfLines={1}>
                  {item.filename}
                </Text>
                <Text
                  style={[styles.subtitle, item.status === "error" && { color: colors.danger }]}
                  numberOfLines={1}
                >
                  {subtitle}
                </Text>
                {item.status === "uploading" ? (
                  <View style={styles.progressTrack}>
                    <View
                      accessibilityRole="progressbar"
                      accessibilityLabel={`Upload progress for ${item.filename}`}
                      accessibilityValue={{ min: 0, max: 100, now: item.progress }}
                      style={[
                        styles.progressFill,
                        { width: `${Math.max(8, Math.min(100, item.progress))}%` },
                      ]}
                    />
                  </View>
                ) : item.status === "ready" ? (
                  <Text style={styles.readyText}>Ready</Text>
                ) : null}
              </View>

              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`Remove ${item.filename}`}
                hitSlop={8}
                style={styles.removeBtn}
                onPress={(e) => {
                  e.stopPropagation();
                  onRemove(item.id);
                }}
              >
                <Feather name="x" size={13} color={colors.textSecondary} />
              </Pressable>
            </Pressable>
          );
        })}
      </ScrollView>
    </View>
  );
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    container: {
      gap: 6,
      marginBottom: 8,
    },
    headerLabel: {
      fontSize: 10.5,
      fontWeight: "800",
      letterSpacing: 0.6,
      color: colors.textMuted,
      paddingHorizontal: 4,
    },
    scrollContent: {
      gap: 8,
      paddingHorizontal: 2,
      paddingVertical: 2,
    },
    card: {
      flexDirection: "row",
      alignItems: "center",
      gap: 9,
      width: 210,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: "rgba(212, 117, 74, 0.35)",
      borderRadius: 13,
      padding: 8,
      paddingRight: 28,
      position: "relative",
    },
    cardError: {
      borderColor: colors.danger,
      backgroundColor: colors.dangerSoft,
    },
    thumbWrap: {
      position: "relative",
      width: 46,
      height: 46,
      borderRadius: 9,
      overflow: "hidden",
      flexShrink: 0,
    },
    thumb: {
      width: 46,
      height: 46,
      borderRadius: 9,
      backgroundColor: colors.surfaceMuted,
    },
    docBadge: {
      width: 46,
      height: 46,
      borderRadius: 9,
      alignItems: "center",
      justifyContent: "center",
      gap: 1,
    },
    docBadgeText: {
      fontSize: 8.5,
      fontWeight: "800",
      letterSpacing: 0.3,
    },
    thumbOverlay: {
      ...StyleSheet.absoluteFill,
      backgroundColor: "rgba(0,0,0,0.45)",
      alignItems: "center",
      justifyContent: "center",
    },
    thumbOverlayError: {
      ...StyleSheet.absoluteFill,
      backgroundColor: "rgba(185,28,28,0.7)",
      alignItems: "center",
      justifyContent: "center",
    },
    meta: {
      flex: 1,
      minWidth: 0,
      gap: 2,
    },
    filename: {
      fontSize: 12.5,
      fontWeight: "700",
      color: colors.text,
    },
    subtitle: {
      fontSize: 10.5,
      fontWeight: "500",
      color: colors.textMuted,
    },
    readyText: {
      fontSize: 10,
      fontWeight: "700",
      color: colors.success,
    },
    progressTrack: {
      height: 3,
      width: "100%",
      borderRadius: 999,
      backgroundColor: colors.surfaceMuted,
      overflow: "hidden",
      marginTop: 2,
    },
    progressFill: {
      height: "100%",
      borderRadius: 999,
      backgroundColor: colors.primary,
    },
    removeBtn: {
      position: "absolute",
      top: 6,
      right: 6,
      width: 44,
      height: 44,
      borderRadius: 10,
      backgroundColor: colors.surfaceMuted,
      alignItems: "center",
      justifyContent: "center",
    },
  });
