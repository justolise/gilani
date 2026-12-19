import React, { useMemo, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import * as Clipboard from "expo-clipboard";
import * as WebBrowser from "expo-web-browser";
import { Ionicons } from "@expo/vector-icons";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";
import { DiagramWebCard } from "./DiagramWebCard";

interface RichMessageTextProps {
  content: string;
  isUser?: boolean;
  streaming?: boolean;
}

const SUPERSCRIPTS: Record<string, string> = {
  "0": "⁰",
  "1": "¹",
  "2": "²",
  "3": "³",
  "4": "⁴",
  "5": "⁵",
  "6": "⁶",
  "7": "⁷",
  "8": "⁸",
  "9": "⁹",
  "+": "⁺",
  "-": "⁻",
  n: "ⁿ",
  i: "ⁱ",
};

const SUBSCRIPTS: Record<string, string> = {
  "0": "₀",
  "1": "₁",
  "2": "₂",
  "3": "₃",
  "4": "₄",
  "5": "₅",
  "6": "₆",
  "7": "₇",
  "8": "₈",
  "9": "₉",
  "+": "₊",
  "-": "₋",
};

function toSuper(s: string): string {
  return s
    .split("")
    .map((c) => SUPERSCRIPTS[c] ?? c)
    .join("");
}

function toSub(s: string): string {
  return s
    .split("")
    .map((c) => SUBSCRIPTS[c] ?? c)
    .join("");
}

function formatMathText(raw: string): string {
  return raw
    .replace(/\\ce\{([^}]+)\}/g, "$1")
    .replace(/\\text\{([^}]+)\}/g, "$1")
    .replace(/\\textbf\{([^}]+)\}/g, "$1")
    .replace(/\\mathbf\{([^}]+)\}/g, "$1")
    .replace(/\\mathrm\{([^}]+)\}/g, "$1")
    .replace(/\\frac\{([^}]+)\}\{([^}]+)\}/g, "($1)/($2)")
    .replace(/\\sqrt\{([^}]+)\}/g, "√($1)")
    .replace(/\\sum/g, "∑")
    .replace(/\\int/g, "∫")
    .replace(/\\infty/g, "∞")
    .replace(/\\rightarrow|\\to/g, "→")
    .replace(/\\leftarrow/g, "←")
    .replace(/\\rightleftharpoons/g, "⇌")
    .replace(/\\Rightarrow/g, "⇒")
    .replace(/\\times/g, "×")
    .replace(/\\cdot/g, "·")
    .replace(/\\div/g, "÷")
    .replace(/\\pm/g, "±")
    .replace(/\\leq/g, "≤")
    .replace(/\\geq/g, "≥")
    .replace(/\\neq/g, "≠")
    .replace(/\\approx/g, "≈")
    .replace(/\\Delta/g, "Δ")
    .replace(/\\alpha/g, "α")
    .replace(/\\beta/g, "β")
    .replace(/\\gamma/g, "γ")
    .replace(/\\theta/g, "θ")
    .replace(/\\lambda/g, "λ")
    .replace(/\\mu/g, "μ")
    .replace(/\\pi/g, "π")
    .replace(/\\sigma/g, "σ")
    .replace(/\\omega/g, "ω")
    .replace(/\\circ/g, "°")
    .replace(/\^\{([^}]+)\}/g, (_, g) => toSuper(g))
    .replace(/\^([0-9+\-ni])/g, (_, g) => toSuper(g))
    .replace(/_\{([^}]+)\}/g, (_, g) => toSub(g))
    .replace(/_([0-9+\-])/g, (_, g) => toSub(g));
}

function autoHealStreamingMarkdown(raw: string): string {
  const fenceCount = (raw.match(/```/g) || []).length;
  if (fenceCount % 2 === 1) {
    return `${raw}\n\`\`\``;
  }
  return raw;
}

function getCalloutStyle(kind: string, colors: ThemeColors) {
  switch (kind) {
    case "DEFINITION":
    case "EXAMPLE":
      return {
        label: kind === "DEFINITION" ? "Definition" : "Worked Example",
        bg: colors.primarySoft,
        border: colors.primary,
        titleColor: colors.primaryDark,
      };
    case "FORMULA":
      return {
        label: "Formula",
        bg: colors.surfaceMuted,
        border: colors.primaryDark,
        titleColor: colors.primaryDark,
      };
    case "TIP":
      return {
        label: "Study Tip",
        bg: colors.successSoft,
        border: colors.success,
        titleColor: colors.success,
      };
    case "WARNING":
    case "WATCHOUT":
      return {
        label: "Watch Out",
        bg: colors.warningSoft,
        border: colors.warning,
        titleColor: colors.warning,
      };
    default:
      return {
        label: "Note",
        bg: colors.surfaceMuted,
        border: colors.borderStrong,
        titleColor: colors.textSecondary,
      };
  }
}

function renderInlineSpans(
  text: string,
  isUser: boolean,
  keyPrefix: string,
  styles: ReturnType<typeof createStyles>,
): React.ReactNode[] {
  const cleaned = text.replace(/\$\$([\s\S]*?)\$\$|\$([^$]+)\$/g, (_, b, i) =>
    formatMathText(b ?? i ?? ""),
  );
  const parts = cleaned.split(/(\[[^\]]+\]\([^)]+\)|\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
  return parts.map((part, idx) => {
    const key = `${keyPrefix}-${idx}`;
    const linkMatch = /^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/.exec(part);
    if (linkMatch) {
      return (
        <Text
          key={key}
          onPress={() => WebBrowser.openBrowserAsync(linkMatch[2])}
          style={[styles.link, isUser && styles.linkUser]}
        >
          {linkMatch[1]}
        </Text>
      );
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <Text key={key} style={styles.bold}>
          {part.slice(2, -2)}
        </Text>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <Text key={key} style={[styles.inlineCode, isUser && styles.inlineCodeUser]}>
          {part.slice(1, -1)}
        </Text>
      );
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return (
        <Text key={key} style={styles.italic}>
          {part.slice(1, -1)}
        </Text>
      );
    }
    return <Text key={key}>{part}</Text>;
  });
}

function CodeBlockCard({
  lang,
  code,
  styles,
  colors,
}: {
  lang: string;
  code: string;
  styles: ReturnType<typeof createStyles>;
  colors: ThemeColors;
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await Clipboard.setStringAsync(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <View style={styles.codeBlock}>
      <View style={styles.codeHeader}>
        <Text style={styles.codeLang}>{lang || "code"}</Text>
        <Pressable onPress={handleCopy} style={styles.codeCopyBtn}>
          <Ionicons
            name={copied ? "checkmark" : "copy-outline"}
            size={14}
            color={colors.primaryMutedText}
          />
          <Text style={styles.codeCopyText}>{copied ? "Copied" : "Copy"}</Text>
        </Pressable>
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false}>
        <Text selectable style={styles.codeText}>
          {code}
        </Text>
      </ScrollView>
    </View>
  );
}

export function RichMessageText({
  content,
  isUser = false,
  streaming = false,
}: RichMessageTextProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);

  if (!content) {
    return null;
  }

  const normalized = streaming ? autoHealStreamingMarkdown(content) : content;
  const segments = normalized.split(/(```[\s\S]*?```)/g);

  return (
    <View style={styles.wrap}>
      {segments.map((seg, sIdx) => {
        if (seg.startsWith("```") && seg.endsWith("```")) {
          const rawInner = seg.slice(3, -3);
          const firstNewline = rawInner.indexOf("\n");
          const lang =
            firstNewline > -1 ? rawInner.slice(0, firstNewline).trim().toLowerCase() : "";
          const code = (firstNewline > -1 ? rawInner.slice(firstNewline + 1) : rawInner).trim();
          if (!streaming && (lang === "mermaid" || lang === "svg" || code.startsWith("<svg"))) {
            return (
              <DiagramWebCard
                key={`diag-${sIdx}`}
                kind={lang === "mermaid" ? "mermaid" : "svg"}
                source={code}
              />
            );
          }
          return (
            <CodeBlockCard
              key={`code-${sIdx}`}
              lang={lang}
              code={code}
              styles={styles}
              colors={colors}
            />
          );
        }

        const lines = seg.split("\n");
        const blocks: React.ReactNode[] = [];
        let i = 0;

        while (i < lines.length) {
          const line = lines[i];
          const trimmed = line.trim();
          const key = `l-${sIdx}-${i}`;

          if (!trimmed) {
            blocks.push(<View key={key} style={{ height: 5 }} />);
            i++;
            continue;
          }

          if (/^---+$/.test(trimmed)) {
            blocks.push(<View key={key} style={styles.hr} />);
            i++;
            continue;
          }

          if (trimmed.startsWith("$$") && trimmed.endsWith("$$") && trimmed.length > 4) {
            const latex = trimmed.slice(2, -2).trim();
            if (!streaming) {
              blocks.push(<DiagramWebCard key={key} kind="math" source={latex} />);
            } else {
              blocks.push(
                <View key={key} style={styles.mathBlock}>
                  <Text selectable style={styles.mathBlockText}>
                    {formatMathText(latex)}
                  </Text>
                </View>,
              );
            }
            i++;
            continue;
          }

          if (/^\|.*\|$/.test(trimmed)) {
            const tableRows: string[][] = [];
            while (i < lines.length && /^\|.*\|$/.test(lines[i].trim())) {
              const rowStr = lines[i].trim();
              const cells = rowStr
                .split("|")
                .slice(1, -1)
                .map((c) => c.trim());
              const isSeparator = cells.length > 0 && cells.every((c) => /^[\s:-]+$/.test(c));
              if (!isSeparator) {
                tableRows.push(cells);
              }
              i++;
            }
            if (tableRows.length > 0) {
              blocks.push(
                <ScrollView
                  key={key}
                  horizontal
                  showsHorizontalScrollIndicator={false}
                  style={styles.tableScroll}
                >
                  <View style={styles.tableWrap}>
                    {tableRows.map((row, rIdx) => (
                      <View
                        key={`${key}-r-${rIdx}`}
                        style={[styles.tableRow, rIdx === 0 && styles.tableHeaderRow]}
                      >
                        {row.map((cell, cIdx) => (
                          <Text
                            key={`${key}-r-${rIdx}-c-${cIdx}`}
                            selectable
                            style={[styles.tableCell, rIdx === 0 && styles.tableHeaderText]}
                          >
                            {renderInlineSpans(cell, false, `${key}-${rIdx}-${cIdx}`, styles)}
                          </Text>
                        ))}
                      </View>
                    ))}
                  </View>
                </ScrollView>,
              );
            }
            continue;
          }

          if (trimmed.startsWith(">")) {
            const quoteLines: string[] = [];
            while (i < lines.length && lines[i].trim().startsWith(">")) {
              quoteLines.push(lines[i].trim().replace(/^>\s?/, ""));
              i++;
            }
            const firstLine = quoteLines[0] || "";
            const calloutMatch = /^\[!([A-Za-z]+)\]\s*(.*)$/.exec(firstLine);
            if (calloutMatch) {
              const kind = calloutMatch[1].toUpperCase();
              const styleDef = getCalloutStyle(kind, colors);
              const bodyLines = [
                ...(calloutMatch[2] ? [calloutMatch[2]] : []),
                ...quoteLines.slice(1),
              ];
              blocks.push(
                <View
                  key={key}
                  style={[
                    styles.calloutCard,
                    {
                      backgroundColor: styleDef.bg,
                      borderLeftColor: styleDef.border,
                    },
                  ]}
                >
                  <Text style={[styles.calloutTitle, { color: styleDef.titleColor }]}>
                    {styleDef.label}
                  </Text>
                  {bodyLines.map((bl, bIdx) => (
                    <Text key={`${key}-cb-${bIdx}`} selectable style={styles.body}>
                      {renderInlineSpans(bl, false, `${key}-cb-${bIdx}`, styles)}
                    </Text>
                  ))}
                </View>,
              );
            } else {
              blocks.push(
                <View key={key} style={styles.quoteBox}>
                  <Text selectable style={[styles.body, isUser && styles.bodyUser]}>
                    {renderInlineSpans(quoteLines.join("\n"), isUser, key, styles)}
                  </Text>
                </View>,
              );
            }
            continue;
          }

          if (trimmed.startsWith("### ")) {
            blocks.push(
              <Text key={key} selectable style={[styles.h3, isUser && styles.bodyUser]}>
                {renderInlineSpans(trimmed.slice(4), isUser, key, styles)}
              </Text>,
            );
            i++;
            continue;
          }

          if (trimmed.startsWith("## ") || trimmed.startsWith("# ")) {
            const offset = trimmed.startsWith("## ") ? 3 : 2;
            blocks.push(
              <Text key={key} selectable style={[styles.h2, isUser && styles.bodyUser]}>
                {renderInlineSpans(trimmed.slice(offset), isUser, key, styles)}
              </Text>,
            );
            i++;
            continue;
          }

          if (/^[-*]\s+/.test(trimmed)) {
            blocks.push(
              <View key={key} style={styles.bulletRow}>
                <Text style={[styles.bulletDot, isUser && styles.bodyUser]}>•</Text>
                <Text selectable style={[styles.body, styles.flex1, isUser && styles.bodyUser]}>
                  {renderInlineSpans(trimmed.replace(/^[-*]\s+/, ""), isUser, key, styles)}
                </Text>
              </View>,
            );
            i++;
            continue;
          }

          const numMatch = /^(\d+\.)\s+(.*)$/.exec(trimmed);
          if (numMatch) {
            blocks.push(
              <View key={key} style={styles.bulletRow}>
                <Text style={[styles.bulletDot, isUser && styles.bodyUser]}>{numMatch[1]}</Text>
                <Text selectable style={[styles.body, styles.flex1, isUser && styles.bodyUser]}>
                  {renderInlineSpans(numMatch[2], isUser, key, styles)}
                </Text>
              </View>,
            );
            i++;
            continue;
          }

          blocks.push(
            <Text key={key} selectable style={[styles.body, isUser && styles.bodyUser]}>
              {renderInlineSpans(line, isUser, key, styles)}
            </Text>,
          );
          i++;
        }

        return blocks;
      })}
    </View>
  );
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    wrap: { gap: 4, width: "100%", minWidth: 0, flexShrink: 1 },
    flex1: { flex: 1, minWidth: 0, flexShrink: 1 },
    body: { fontSize: 16, lineHeight: 24, color: colors.text, flexShrink: 1 },
    bodyUser: { color: colors.white },
    bold: { fontWeight: "700" },
    italic: { fontStyle: "italic" },
    link: {
      color: colors.primary,
      textDecorationLine: "underline",
      fontWeight: "600",
    },
    linkUser: { color: colors.white },
    h2: { fontSize: 19, fontWeight: "800", color: colors.text, marginTop: 6 },
    h3: { fontSize: 17, fontWeight: "700", color: colors.text, marginTop: 4 },
    hr: { height: 1, backgroundColor: colors.border, marginVertical: 8 },
    inlineCode: {
      fontFamily: "monospace",
      backgroundColor: colors.surfaceMuted,
      color: colors.primaryDark,
      fontSize: 14.5,
    },
    inlineCodeUser: {
      backgroundColor: "rgba(255,255,255,0.2)",
      color: colors.white,
    },
    codeBlock: {
      backgroundColor: colors.codeBg,
      borderRadius: 10,
      padding: 12,
      marginVertical: 4,
      gap: 6,
    },
    codeHeader: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
      borderBottomWidth: 1,
      borderBottomColor: "rgba(255,255,255,0.12)",
      paddingBottom: 4,
    },
    codeLang: {
      fontSize: 11,
      fontWeight: "700",
      color: colors.borderStrong,
      textTransform: "uppercase",
    },
    codeCopyBtn: { flexDirection: "row", alignItems: "center", gap: 4 },
    codeCopyText: {
      fontSize: 11,
      fontWeight: "700",
      color: colors.primaryMutedText,
    },
    codeText: {
      fontFamily: "monospace",
      fontSize: 13.5,
      lineHeight: 20,
      color: colors.codeText,
    },
    mathBlock: {
      backgroundColor: colors.surfaceMuted,
      borderRadius: 10,
      paddingHorizontal: 12,
      paddingVertical: 10,
      marginVertical: 4,
      alignItems: "center",
    },
    mathBlockText: {
      fontSize: 16,
      fontWeight: "600",
      color: colors.text,
      textAlign: "center",
    },
    calloutCard: {
      borderLeftWidth: 3,
      borderRadius: 10,
      paddingHorizontal: 12,
      paddingVertical: 10,
      marginVertical: 4,
      gap: 4,
      width: "100%",
      minWidth: 0,
      flexShrink: 1,
    },
    calloutTitle: {
      fontSize: 12,
      fontWeight: "800",
      textTransform: "uppercase",
      flexShrink: 1,
    },
    quoteBox: {
      borderLeftWidth: 3,
      borderLeftColor: colors.primary,
      paddingLeft: 10,
      marginVertical: 3,
      width: "100%",
      minWidth: 0,
      flexShrink: 1,
    },
    bulletRow: {
      flexDirection: "row",
      gap: 8,
      paddingLeft: 4,
      width: "100%",
      minWidth: 0,
      flexShrink: 1,
    },
    bulletDot: {
      fontSize: 16,
      lineHeight: 24,
      fontWeight: "700",
      color: colors.primary,
    },
    tableScroll: { marginVertical: 4 },
    tableWrap: {
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 8,
      overflow: "hidden",
    },
    tableRow: {
      flexDirection: "row",
      borderBottomWidth: 1,
      borderBottomColor: colors.border,
    },
    tableHeaderRow: { backgroundColor: colors.surfaceMuted },
    tableCell: {
      minWidth: 104,
      maxWidth: 200,
      paddingHorizontal: 10,
      paddingVertical: 7,
      fontSize: 13.5,
      lineHeight: 19,
      color: colors.text,
    },
    tableHeaderText: { fontWeight: "700", color: colors.text },
  });
