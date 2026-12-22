export type InlineMarkdownToken = {
  type: "text" | "link" | "bold" | "italic" | "strike" | "code";
  text: string;
  href?: string;
};

const INLINE_PATTERN =
  /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|<(https?:\/\/[^>\s]+)>|(https?:\/\/[^\s<]+)|(www\.[^\s<]+)|~~([\s\S]+?)~~|\*\*([\s\S]+?)\*\*|__([\s\S]+?)__|\x60([^\x60\n]+)\x60|\*([^*\n]+)\*|_([^_\n]+)_/g;

function trimUrlPunctuation(value: string): { url: string; trailing: string } {
  const match = /[.,!?;:]+$/.exec(value);
  if (!match) return { url: value, trailing: "" };
  return { url: value.slice(0, -match[0].length), trailing: match[0] };
}

/** Tokenize the CommonMark/GFM inline features used by the web tutor renderer. */
export function parseInlineMarkdown(input: string): InlineMarkdownToken[] {
  const tokens: InlineMarkdownToken[] = [];
  let cursor = 0;
  INLINE_PATTERN.lastIndex = 0;

  for (let match = INLINE_PATTERN.exec(input); match; match = INLINE_PATTERN.exec(input)) {
    if (match.index > cursor) tokens.push({ type: "text", text: input.slice(cursor, match.index) });
    const [, label, markdownUrl, angleUrl, bareUrl, wwwUrl, strike, boldA, boldB, code, italicA, italicB] = match;
    if (markdownUrl) {
      tokens.push({ type: "link", text: label, href: markdownUrl });
    } else if (angleUrl || bareUrl || wwwUrl) {
      const rawUrl = angleUrl ?? bareUrl ?? wwwUrl;
      const { url, trailing } = trimUrlPunctuation(rawUrl);
      const href = url.startsWith("www.") ? "https://" + url : url;
      if (url) tokens.push({ type: "link", text: url, href });
      if (trailing) tokens.push({ type: "text", text: trailing });
    } else if (strike !== undefined) {
      tokens.push({ type: "strike", text: strike });
    } else if (boldA !== undefined || boldB !== undefined) {
      tokens.push({ type: "bold", text: boldA ?? boldB ?? "" });
    } else if (code !== undefined) {
      tokens.push({ type: "code", text: code });
    } else if (italicA !== undefined || italicB !== undefined) {
      tokens.push({ type: "italic", text: italicA ?? italicB ?? "" });
    }
    cursor = INLINE_PATTERN.lastIndex;
  }

  if (cursor < input.length) tokens.push({ type: "text", text: input.slice(cursor) });
  return tokens;
}

export type MarkdownListItem = {
  kind: "bullet" | "ordered" | "task";
  marker: string;
  content: string;
  indent: number;
  checked: boolean;
};

/** Parse GFM task items and CommonMark ordered, unordered, and nested list markers. */
export function parseListItem(line: string): MarkdownListItem | null {
  const match = /^(\s*)([-*+]|\d+[.)])\s+(?:\[([ xX])\]\s+)?(.*)$/.exec(line);
  if (!match) return null;
  const [, indentation, marker, taskState, content] = match;
  const kind = taskState !== undefined ? "task" : /^\d/.test(marker) ? "ordered" : "bullet";
  return {
    kind,
    marker,
    content,
    indent: indentation.length,
    checked: taskState?.toLowerCase() === "x",
  };
}
