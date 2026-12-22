/**
 * Merge consecutive `> [!PRACTICE]` blockquote blocks into a single
 * `> [!PRACTICE_GROUP]` block separated by `> ---` dividers so all
 * practice questions render inside one unified, sequentially numbered card.
 */
export function groupPracticeCallouts(markdown: string): string {
  if (!markdown || !/\[!PRACTICE\]/i.test(markdown)) return markdown;

  const lines = markdown.split("\n");
  const out: string[] = [];
  let inFence = false;
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    if (/^\s*```/.test(line)) {
      inFence = !inFence;
      out.push(line);
      i += 1;
      continue;
    }

    if (!inFence && /^\s*>\s*\[!PRACTICE\]/i.test(line)) {
      const blocks: string[][] = [];
      let j = i;

      while (j < lines.length) {
        if (/^\s*>\s*\[!PRACTICE\]/i.test(lines[j])) {
          const current: string[] = [];
          const firstStripped = lines[j].replace(/^\s*>\s*\[!PRACTICE\]\s*/i, "");
          if (firstStripped.trim()) {
            current.push(`> ${firstStripped}`);
          }
          j += 1;
          while (j < lines.length && /^\s*>/.test(lines[j])) {
            current.push(lines[j]);
            j += 1;
          }
          if (current.length > 0) blocks.push(current);

          // Skip blank lines between consecutive [!PRACTICE] blocks
          let peek = j;
          while (peek < lines.length && lines[peek].trim() === "") {
            peek += 1;
          }
          if (peek < lines.length && /^\s*>\s*\[!PRACTICE\]/i.test(lines[peek])) {
            j = peek;
            continue;
          }
          break;
        } else {
          break;
        }
      }

      if (blocks.length > 0) {
        out.push("> [!PRACTICE_GROUP]");
        blocks.forEach((blk, idx) => {
          if (idx > 0) out.push(">", "> ---", ">");
          out.push(...blk);
        });
        i = j;
        continue;
      }
    }

    out.push(line);
    i += 1;
  }

  return out.join("\n");
}
