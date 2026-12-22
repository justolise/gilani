const INLINE_PATTERN =
  /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|<(https?:\/\/[^>\s]+)>|(https?:\/\/[^\s<]+)|(www\.[^\s<]+)|~~([\s\S]+?)~~|\*\*([\s\S]+?)\*\*|__([\s\S]+?)__|\x60([^\x60\n]+)\x60|\*([^*\n]+)\*|_([^_\n]+)_/g;

function trimUrlPunctuation(value) {
  const match = /[.,!?;:]+$/.exec(value);
  if (!match) return { url: value, trailing: "" };
  return { url: value.slice(0, -match[0].length), trailing: match[0] };
}

/** Tokenize the CommonMark/GFM inline features used by the web tutor renderer. */
export function parseInlineMarkdown(input) {
  const tokens = [];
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

/** Parse GFM task items and CommonMark ordered, unordered, and nested list markers. */
export function parseListItem(line) {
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

/** Split a GFM table row while preserving escaped pipes inside cells. */
export function parseMarkdownTableRow(line) {
  if (typeof line !== "string" || !line.includes("|")) return null;
  let source = line.trim();
  if (source.startsWith("|")) source = source.slice(1);
  if (source.endsWith("|") && !source.endsWith("\\|")) source = source.slice(0, -1);

  const cells = [];
  let cell = "";
  let escaped = false;
  let codeTicks = 0;
  const tick = String.fromCharCode(96);
  for (let index = 0; index < source.length; index += 1) {
    const character = source[index];
    if (character === "\\" && !escaped) {
      escaped = true;
      cell += character;
      continue;
    }
    if (character === tick && !escaped) {
      let count = 1;
      while (source[index + count] === tick) count += 1;
      codeTicks = codeTicks === 0 ? count : codeTicks === count ? 0 : codeTicks;
      cell += tick.repeat(count);
      index += count - 1;
      continue;
    }
    if (character === "|" && !escaped && codeTicks === 0) {
      cells.push(cell.replace(/\\\|/g, "|").trim());
      cell = "";
    } else {
      cell += character;
    }
    escaped = false;
  }
  cells.push(cell.replace(/\\\|/g, "|").trim());
  return cells.length > 1 ? cells : null;
}

/** Return true when every cell is a valid GFM alignment/separator marker. */
export function isMarkdownTableSeparator(cells) {
  return (
    Array.isArray(cells) &&
    cells.length >= 2 &&
    cells.every((cell) => /^:?-{3,}:?$/.test(cell.trim()))
  );
}

/**
 * Merge consecutive practice callouts into one numbered-group card.
 * Fenced code examples are left untouched.
 */
export function groupPracticeCallouts(markdown) {
  if (!markdown || !/\[!PRACTICE\]/i.test(markdown)) return markdown;

  const lines = markdown.split("\n");
  const output = [];
  let inFence = false;
  let index = 0;

  while (index < lines.length) {
    const line = lines[index];
    if (/^\s*\x60{3,}/.test(line)) {
      inFence = !inFence;
      output.push(line);
      index += 1;
      continue;
    }

    if (!inFence && /^\s*>\s*\[!PRACTICE\]/i.test(line)) {
      const blocks = [];
      let cursor = index;

      while (cursor < lines.length && /^\s*>\s*\[!PRACTICE\]/i.test(lines[cursor])) {
        const current = [];
        const first = lines[cursor].replace(/^\s*>\s*\[!PRACTICE\]\s*/i, "");
        if (first.trim()) current.push("> " + first);
        cursor += 1;
        while (cursor < lines.length && /^\s*>/.test(lines[cursor])) {
          current.push(lines[cursor]);
          cursor += 1;
        }
        if (current.length) blocks.push(current);

        let next = cursor;
        while (next < lines.length && lines[next].trim() === "") next += 1;
        if (next < lines.length && /^\s*>\s*\[!PRACTICE\]/i.test(lines[next])) {
          cursor = next;
          continue;
        }
        break;
      }

      if (blocks.length) {
        output.push("> [!PRACTICE_GROUP]");
        blocks.forEach((block, blockIndex) => {
          if (blockIndex > 0) output.push(">", "> ---", ">");
          output.push(...block);
        });
        index = cursor;
        continue;
      }
    }

    output.push(line);
    index += 1;
  }

  return output.join("\n");
}
