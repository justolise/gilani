import React, { useMemo, useState } from "react";
import { Platform, Pressable, StyleSheet, Text, View } from "react-native";
import { WebView } from "react-native-webview";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

interface DiagramWebCardProps {
  kind: "math" | "mermaid" | "svg";
  source: string;
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function buildHtml(
  kind: "math" | "mermaid" | "svg",
  source: string,
  colors: ThemeColors,
  isDark: boolean,
): string {
  if (kind === "svg") {
    return `<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1.0">
<style>body{margin:0;padding:8px;background:${colors.surface};color:${colors.text};display:flex;justify-content:center;align-items:center;}svg{max-width:100%;height:auto;}</style>
</head><body>${source}</body></html>`;
  }

  if (kind === "mermaid") {
    return `<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1.0">
<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
<style>body{margin:0;padding:10px;background:${colors.surface};color:${colors.text};font-family:sans-serif;}</style>
</head><body><div class="mermaid">${escapeHtml(source)}</div>
<script>mermaid.initialize({startOnLoad:true,theme:${isDark ? '"dark"' : '"neutral"'}});</script>
</body></html>`;
  }

  return `<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1.0">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
<script src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/katex@0.16.11/contrib/mhchem.min.js"></script>
<style>body{margin:0;padding:10px 12px;background:${colors.surfaceMuted};color:${colors.text};font-size:17px;display:flex;justify-content:center;overflow-x:auto;}</style>
</head><body><div id="math"></div>
<script>
try {
  katex.render(${JSON.stringify(source)}, document.getElementById("math"), { displayMode: true, throwOnError: false });
} catch (e) {
  document.getElementById("math").textContent = ${JSON.stringify(source)};
}
</script></body></html>`;
}

export function DiagramWebCard({ kind, source }: DiagramWebCardProps) {
  const { colors, isDark } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const [height, setHeight] = useState(kind === "math" ? 74 : 220);

  if (Platform.OS === "web") {
    return (
      <View style={styles.fallback}>
        <Text style={styles.fallbackLabel}>{kind.toUpperCase()}</Text>
        <Text selectable style={styles.fallbackCode}>
          {source}
        </Text>
      </View>
    );
  }

  return (
    <View style={styles.wrap}>
      <View style={styles.bar}>
        <Text style={styles.barTitle}>
          {kind === "math" ? "Rendered Formula" : kind === "mermaid" ? "Diagram" : "Illustration"}
        </Text>
        {kind !== "math" && (
          <Pressable onPress={() => setHeight((h) => (h === 220 ? 360 : 220))}>
            <Text style={styles.resizeLink}>{height === 220 ? "Expand" : "Compact"}</Text>
          </Pressable>
        )}
      </View>
      <WebView
        originWhitelist={["*"]}
        source={{ html: buildHtml(kind, source, colors, isDark) }}
        style={{ height, backgroundColor: "transparent" }}
        scrollEnabled={kind !== "math"}
        javaScriptEnabled
      />
    </View>
  );
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    wrap: {
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 10,
      overflow: "hidden",
      backgroundColor: colors.surface,
      marginVertical: 4,
    },
    bar: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
      paddingHorizontal: 10,
      paddingVertical: 5,
      backgroundColor: colors.surfaceMuted,
      borderBottomWidth: 1,
      borderBottomColor: colors.border,
    },
    barTitle: {
      fontSize: 11,
      fontWeight: "700",
      color: colors.textSecondary,
    },
    resizeLink: { fontSize: 11, fontWeight: "700", color: colors.primary },
    fallback: {
      backgroundColor: colors.surfaceMuted,
      borderRadius: 10,
      padding: 10,
      marginVertical: 4,
    },
    fallbackLabel: {
      fontSize: 11,
      fontWeight: "700",
      color: colors.textMuted,
    },
    fallbackCode: {
      fontFamily: "monospace",
      fontSize: 13.5,
      color: colors.text,
      marginTop: 4,
    },
  });
