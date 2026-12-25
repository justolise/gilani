import {
  parseMarkdownTableRow,
  isMarkdownTableSeparator,
  parseListItem,
} from "./markdownSyntax.ts";

export type MarkdownBlock =
  | { type: "paragraph"; lines: string[] }
  | { type: "heading"; depth: number; text: string }
  | { type: "thematicBreak" }
  | { type: "blockquote"; lines: string[]; blocks: MarkdownBlock[] }
  | {
      type: "list";
      ordered: boolean;
      items: Array<{
        marker: string;
        text: string;
        indent: number;
        checked: boolean;
        task: boolean;
      }>;
    }
  | { type: "table"; rows: string[][] }
  | { type: "code"; language: string; value: string }
  | { type: "math"; value: string };

export type MarkdownDocument = { source: string; blocks: MarkdownBlock[] };

const HR = /^(?:[-*_])(?:\s*[-*_]){2,}$/;
const FENCE = /^\s* {0,3}(\x60{3,}|~{3,})\s*([^\s]*)?.*$/;

function isBlockStart(line: string): boolean {
  const value = line.trim();
  return (
    !value ||
    /^#{1,6}\s/.test(value) ||
    value.startsWith(">") ||
    value.startsWith("\x60\x60\x60") ||
    value.startsWith("~~~") ||
    value.startsWith("$$") ||
    HR.test(value) ||
    parseListItem(line) !== null
  );
}

/** Parse the shared block structure used by native and web Markdown renderers. */
export function parseMarkdownDocument(source: string): MarkdownDocument {
  const lines = source.replace(/\r\n?/g, "\n").split("\n");
  const blocks: MarkdownBlock[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();
    if (!trimmed) {
      i++;
      continue;
    }

    const fence = FENCE.exec(line);
    if (fence) {
      const marker = fence[1];
      const language = fence[2] ?? "";
      const code: string[] = [];
      i++;
      while (i < lines.length) {
        const closingFence = lines[i].trim();
        const isClosing =
          closingFence.length >= marker.length &&
          [...closingFence.slice(0, marker.length)].every((character) => character === marker[0]) &&
          closingFence.slice(marker.length).trim() === "";
        if (isClosing) break;
        code.push(lines[i++]);
      }
      if (i < lines.length) i++;
      blocks.push({
        type: "code",
        language: language.toLowerCase(),
        value: code.join("\n").replace(/\n+$/, ""),
      });
      continue;
    }

    if (trimmed.startsWith("$$")) {
      const closeIdx = trimmed.indexOf("$$", 2);
      if (closeIdx !== -1) {
        const mathVal = trimmed.slice(2, closeIdx).trim();
        if (mathVal) blocks.push({ type: "math", value: mathVal });
        const trailing = trimmed.slice(closeIdx + 2).trim();
        if (trailing) {
          const trailingDoc = parseMarkdownDocument(trailing);
          blocks.push(...trailingDoc.blocks);
        }
        i++;
        continue;
      }
      // Only treat an unclosed opening `$$` as a multi-line math block if a closing
      // `$$` appears before any code fence or markdown heading.
      let foundClose = -1;
      for (let j = i + 1; j < lines.length; j++) {
        const candidate = lines[j].trim();
        if (FENCE.test(lines[j]) || /^#{1,6}\s+/.test(candidate)) break;
        if (candidate.endsWith("$$")) {
          foundClose = j;
          break;
        }
      }
      if (foundClose !== -1) {
        const math: string[] = [trimmed.slice(2)];
        for (let j = i + 1; j < foundClose; j++) {
          math.push(lines[j]);
        }
        math.push(lines[foundClose].trim().slice(0, -2));
        blocks.push({ type: "math", value: math.join("\n").trim() });
        i = foundClose + 1;
        continue;
      }
    }

    if (/^#{1,6}\s+/.test(trimmed)) {
      const match = /^(#{1,6})\s+(.*)$/.exec(trimmed)!;
      blocks.push({ type: "heading", depth: match[1].length, text: match[2] });
      i++;
      continue;
    }
    if (HR.test(trimmed)) {
      blocks.push({ type: "thematicBreak" });
      i++;
      continue;
    }

    const header = parseMarkdownTableRow(line);
    const separator = i + 1 < lines.length ? parseMarkdownTableRow(lines[i + 1]) : null;
    if (header && isMarkdownTableSeparator(separator)) {
      const rows = [header];
      i += 2;
      while (i < lines.length) {
        const row = parseMarkdownTableRow(lines[i]);
        if (!row || isMarkdownTableSeparator(row)) break;
        rows.push(row);
        i++;
      }
      blocks.push({ type: "table", rows });
      continue;
    }

    if (trimmed.startsWith(">")) {
      const quote: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        quote.push(lines[i++].trim().replace(/^>\s?/, ""));
      }
      blocks.push({
        type: "blockquote",
        lines: quote,
        blocks: parseMarkdownDocument(quote.join("\n")).blocks,
      });
      continue;
    }

    const firstList = parseListItem(line);
    if (firstList) {
      const items: Array<{
        marker: string;
        text: string;
        indent: number;
        checked: boolean;
        task: boolean;
      }> = [];
      const ordered = firstList.kind === "ordered";
      while (i < lines.length) {
        const item = parseListItem(lines[i]);
        if (!item) break;
        // Empty markers occur in streamed AI output when content is emitted separately.
        if (item.content.trim()) {
          items.push({
            marker: item.marker,
            text: item.content,
            indent: item.indent,
            checked: item.checked,
            task: item.kind === "task",
          });
        }
        i++;
      }
      if (items.length > 0) blocks.push({ type: "list", ordered, items });
      continue;
    }

    const paragraph = [trimmed];
    i++;
    while (i < lines.length && !isBlockStart(lines[i])) {
      const row = parseMarkdownTableRow(lines[i]);
      const nextSeparator = i + 1 < lines.length ? parseMarkdownTableRow(lines[i + 1]) : null;
      if (row && isMarkdownTableSeparator(nextSeparator)) break;
      paragraph.push(lines[i].trim());
      i++;
    }
    blocks.push({ type: "paragraph", lines: paragraph });
  }

  return { source, blocks };
}
