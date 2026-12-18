import React, { useState } from "react";
import { Platform, Pressable, StyleSheet, Text, View } from "react-native";
import { WebView } from "react-native-webview";
import { COLORS } from "../theme/colors";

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

function buildHtml(kind: "math" | "mermaid" | "svg", source: string): string {
  if (kind === "svg") {
    return `<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1.0">
<style>body{margin:0;padding:8px;background:${COLORS.surface};display:flex;justify-content:center;align-items:center;}svg{max-width:100%;height:auto;}</style>
</head><body>${source}</body></html>`;
  }

  if (kind === "mermaid") {
    return `<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1.0">
<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
<style>body{margin:0;padding:10px;background:${COLORS.surface};font-family:sans-serif;}</style>
</head><body><div class="mermaid">${escapeHtml(source)}</div>
<script>mermaid.initialize({startOnLoad:true,theme:"neutral"});</script>
</body></html>`;
  }

  // KaTeX math block
  return `<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1.0">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
<script src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/katex@0.16.11/contrib/mhchem.min.js"></script>
<style>body{margin:0;padding:8px 10px;background:${COLORS.surfaceMuted};color:${COLORS.text};display:flex;justify-content:center;overflow-x:auto;}</style>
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
  const [height, setHeight] = useState(kind === "math" ? 68 : 220);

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
        source={{ html: buildHtml(kind, source) }}
        style={{ height, backgroundColor: "transparent" }}
        scrollEnabled={kind !== "math"}
        javaScriptEnabled
      />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 10,
    overflow: "hidden",
    backgroundColor: COLORS.surface,
    marginVertical: 4,
  },
  bar: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 10,
    paddingVertical: 5,
    backgroundColor: COLORS.surfaceMuted,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  barTitle: { fontSize: 10, fontWeight: "700", color: COLORS.textSecondary },
  resizeLink: { fontSize: 10, fontWeight: "700", color: COLORS.primary },
  fallback: {
    backgroundColor: COLORS.surfaceMuted,
    borderRadius: 10,
    padding: 10,
    marginVertical: 4,
  },
  fallbackLabel: { fontSize: 10, fontWeight: "700", color: COLORS.textMuted },
  fallbackCode: {
    fontFamily: "monospace",
    fontSize: 12,
    color: COLORS.text,
    marginTop: 4,
  },
});
