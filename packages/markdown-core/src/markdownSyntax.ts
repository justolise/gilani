export type InlineMarkdownToken = {
  type: "text" | "link" | "bold" | "italic" | "strike" | "code";
  text: string;
  href?: string;
};

export type MarkdownListItem = {
  kind: "bullet" | "ordered" | "task";
  marker: string;
  content: string;
  indent: number;
  checked: boolean;
};

const INLINE_PATTERN =
  /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|<(https?:\/\/[^>\s]+)>|(https?:\/\/[^\s<]+)|(www\.[^\s<]+)|~~([\s\S]+?)~~|\*\*([\s\S]+?)\*\*|__([\s\S]+?)__|`([^`\n]+)`|\*([^*\n]+)\*|(?<![A-Za-z0-9])_([^_\n]+)_(?![A-Za-z0-9])/g;

function trimUrlPunctuation(value: string): { url: string; trailing: string } {
  const match = /[.,!?;:]+$/.exec(value);
  if (!match) return { url: value, trailing: "" };
  return { url: value.slice(0, -match[0].length), trailing: match[0] };
}

/** Shared inline tokenizer for the CommonMark/GFM subset rendered by both clients. */
export function parseInlineMarkdown(input: string): InlineMarkdownToken[] {
  const tokens: InlineMarkdownToken[] = [];
  let cursor = 0;
  INLINE_PATTERN.lastIndex = 0;

  for (let match = INLINE_PATTERN.exec(input); match; match = INLINE_PATTERN.exec(input)) {
    if (match.index > cursor) tokens.push({ type: "text", text: input.slice(cursor, match.index) });
    const [
      ,
      label,
      markdownUrl,
      angleUrl,
      bareUrl,
      wwwUrl,
      strike,
      boldA,
      boldB,
      code,
      italicA,
      italicB,
    ] = match;
    if (markdownUrl) tokens.push({ type: "link", text: label, href: markdownUrl });
    else if (angleUrl || bareUrl || wwwUrl) {
      const rawUrl = angleUrl ?? bareUrl ?? wwwUrl;
      const { url, trailing } = trimUrlPunctuation(rawUrl);
      const href = url.startsWith("www.") ? "https://" + url : url;
      if (url) tokens.push({ type: "link", text: url, href });
      if (trailing) tokens.push({ type: "text", text: trailing });
    } else if (strike !== undefined) tokens.push({ type: "strike", text: strike });
    else if (boldA !== undefined || boldB !== undefined)
      tokens.push({ type: "bold", text: boldA ?? boldB ?? "" });
    else if (code !== undefined) tokens.push({ type: "code", text: code });
    else if (italicA !== undefined || italicB !== undefined)
      tokens.push({ type: "italic", text: italicA ?? italicB ?? "" });
    cursor = INLINE_PATTERN.lastIndex;
  }
  if (cursor < input.length) tokens.push({ type: "text", text: input.slice(cursor) });
  return tokens;
}

/** Parse GFM task items and CommonMark ordered, unordered, and nested list markers. */
export function parseListItem(line: string): MarkdownListItem | null {
  const match = /^(\s*)([-*+]|\d+[.)])(?:\s+(?:\[([ xX])\]\s*)?(.*)|\s*)$/.exec(line);
  if (!match) return null;
  const [, indentation, marker, taskState] = match;
  const content = match[4] ?? "";
  return {
    kind: taskState !== undefined ? "task" : /^\d/.test(marker) ? "ordered" : "bullet",
    marker,
    content,
    indent: indentation.length,
    checked: taskState?.toLowerCase() === "x",
  };
}

/** Split a GFM table row while preserving escaped pipes and code spans. */
export function parseMarkdownTableRow(line: string): string[] | null {
  if (typeof line !== "string" || !line.includes("|")) return null;
  let source = line.trim();
  if (source.startsWith("|")) source = source.slice(1);
  if (source.endsWith("|") && !source.endsWith("\\|")) source = source.slice(0, -1);
  const cells: string[] = [];
  let cell = "";
  let escaped = false;
  let codeTicks = 0;
  for (let index = 0; index < source.length; index += 1) {
    const character = source[index];
    if (character === "\\" && !escaped) {
      escaped = true;
      cell += character;
      continue;
    }
    if (character === "\x60" && !escaped) {
      let count = 1;
      while (source[index + count] === "\x60") count += 1;
      codeTicks = codeTicks === 0 ? count : codeTicks === count ? 0 : codeTicks;
      cell += "\x60".repeat(count);
      index += count - 1;
      continue;
    }
    if (character === "|" && !escaped && codeTicks === 0) {
      cells.push(cell.replace(/\\\|/g, "|").trim());
      cell = "";
    } else cell += character;
    escaped = false;
  }
  cells.push(cell.replace(/\\\|/g, "|").trim());
  return cells.length > 1 ? cells : null;
}

export function isMarkdownTableSeparator(cells: string[] | null): boolean {
  return (
    Array.isArray(cells) &&
    cells.length >= 2 &&
    cells.every((cell) => /^:?-{3,}:?$/.test(cell.trim()))
  );
}
