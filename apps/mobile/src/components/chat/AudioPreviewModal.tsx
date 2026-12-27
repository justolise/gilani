import React, { useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Modal,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { Feather, Ionicons } from "@expo/vector-icons";
import { WebView } from "react-native-webview";
import { ThemeColors } from "../../theme/colors";
import { useTheme } from "../../theme/ThemeContext";

interface AudioPreviewModalProps {
  visible: boolean;
  uri: string | null;
  filename: string;
  contentType?: string;
  onClose: () => void;
}

function buildAudioHtml(src: string, colors: ThemeColors, isDark: boolean): string {
  const safeSrc = JSON.stringify(src).replace(/</g, "\\u003c");
  return `<!DOCTYPE html>
<html><head>
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<style>
  *{box-sizing:border-box;}
  html,body{margin:0;padding:0;background:transparent;color:${colors.text};font-family:-apple-system,BlinkMacSystemFont,sans-serif;}
  .wrap{padding:6px 2px;display:flex;align-items:center;justify-content:center;}
  audio{width:100%;height:48px;border-radius:12px;color-scheme:${isDark ? "dark" : "light"};}
</style>
</head><body>
<div class="wrap"><audio id="player" controls autoplay playsinline></audio></div>
<script>
  var p = document.getElementById("player");
  p.src = ${safeSrc};
</script>
</body></html>`;
}

export function AudioPreviewModal({
  visible,
  uri,
  filename,
  contentType,
  onClose,
}: AudioPreviewModalProps) {
  const { colors, isDark } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const [resolvedSrc, setResolvedSrc] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!visible || !uri) {
      setResolvedSrc(null);
      setError(null);
      setLoading(false);
      return;
    }
    if (/^(?:https?:|data:)/i.test(uri)) {
      setResolvedSrc(uri);
      setError(null);
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);

    fetch(uri)
      .then((res) => res.blob())
      .then(
        (blob) =>
          new Promise<string>((resolve, reject) => {
            const reader = new FileReader();
            reader.onloadend = () => {
              if (typeof reader.result === "string") resolve(reader.result);
              else reject(new Error("Could not read audio data."));
            };
            reader.onerror = () => reject(new Error("Could not read audio file."));
            reader.readAsDataURL(blob);
          }),
      )
      .then((dataUrl) => {
        if (cancelled) return;
        const normalized =
          contentType && dataUrl.startsWith("data:application/octet-stream")
            ? dataUrl.replace("data:application/octet-stream", `data:${contentType}`)
            : dataUrl;
        setResolvedSrc(normalized);
        setLoading(false);
      })
      .catch(() => {
        if (!cancelled) {
          setError("Could not load this audio recording for playback.");
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [visible, uri, contentType]);

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View style={styles.card}>
          <View style={styles.header}>
            <View style={styles.titleRow}>
              <View style={styles.iconWrap}>
                <Ionicons name="mic" size={18} color={colors.primary} />
              </View>
              <View style={styles.titleMeta}>
                <Text style={styles.title} numberOfLines={1}>
                  {filename || "Voice Note"}
                </Text>
                <Text style={styles.subtitle}>Preview & replay before sending</Text>
              </View>
            </View>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Close audio preview"
              hitSlop={10}
              onPress={onClose}
              style={styles.closeBtn}
            >
              <Feather name="x" size={18} color={colors.textSecondary} />
            </Pressable>
          </View>

          <View style={styles.playerBox}>
            {loading ? (
              <View style={styles.center}>
                <ActivityIndicator size="small" color={colors.primary} />
                <Text style={styles.hint}>Loading audio…</Text>
              </View>
            ) : error ? (
              <Text style={styles.errorText}>{error}</Text>
            ) : resolvedSrc ? (
              Platform.OS === "web" ? (
                <audio controls autoPlay src={resolvedSrc} style={{ width: "100%" }} />
              ) : (
                <WebView
                  originWhitelist={["about:blank", "data:*", "https://*"]}
                  source={{ html: buildAudioHtml(resolvedSrc, colors, isDark) }}
                  style={{ height: 68, width: "100%", backgroundColor: "transparent" }}
                  scrollEnabled={false}
                  mediaPlaybackRequiresUserAction={false}
                  allowsInlineMediaPlayback
                  javaScriptEnabled
                  domStorageEnabled={false}
                  allowFileAccess={false}
                />
              )
            ) : null}
          </View>

          <Pressable onPress={onClose} style={styles.doneBtn}>
            <Text style={styles.doneBtnText}>Done</Text>
          </Pressable>
        </View>
      </View>
    </Modal>
  );
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    backdrop: {
      flex: 1,
      backgroundColor: "rgba(0,0,0,0.55)",
      justifyContent: "center",
      padding: 20,
    },
    card: {
      backgroundColor: colors.surface,
      borderRadius: 18,
      borderWidth: 1,
      borderColor: colors.borderStrong,
      padding: 16,
      gap: 14,
    },
    header: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "space-between",
      gap: 10,
    },
    titleRow: {
      flex: 1,
      flexDirection: "row",
      alignItems: "center",
      gap: 10,
      minWidth: 0,
    },
    iconWrap: {
      width: 38,
      height: 38,
      borderRadius: 10,
      backgroundColor: colors.primarySoft,
      alignItems: "center",
      justifyContent: "center",
      flexShrink: 0,
    },
    titleMeta: {
      flex: 1,
      minWidth: 0,
      gap: 2,
    },
    title: {
      fontSize: 14.5,
      fontWeight: "700",
      color: colors.text,
    },
    subtitle: {
      fontSize: 12,
      color: colors.textMuted,
    },
    closeBtn: {
      width: 32,
      height: 32,
      borderRadius: 16,
      backgroundColor: colors.surfaceMuted,
      alignItems: "center",
      justifyContent: "center",
    },
    playerBox: {
      minHeight: 68,
      justifyContent: "center",
      backgroundColor: colors.bg,
      borderRadius: 12,
      borderWidth: 1,
      borderColor: colors.border,
      paddingHorizontal: 10,
      paddingVertical: 6,
    },
    center: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "center",
      gap: 8,
    },
    hint: {
      fontSize: 13,
      color: colors.textMuted,
    },
    errorText: {
      fontSize: 13,
      color: colors.danger,
      textAlign: "center",
    },
    doneBtn: {
      alignSelf: "flex-end",
      backgroundColor: colors.primary,
      borderRadius: 10,
      paddingHorizontal: 18,
      paddingVertical: 9,
    },
    doneBtnText: {
      fontSize: 13.5,
      fontWeight: "700",
      color: colors.white,
    },
  });
