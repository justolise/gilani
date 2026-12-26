/**
 * Merge consecutive `> [!PRACTICE]` blockquote blocks into a single
 * `> [!PRACTICE_GROUP]` block separated by `> ---` dividers so all
 * practice questions render inside one unified, sequentially numbered card.
 */
export function groupPracticeCallouts(markdown: string): string {
  if (
    !markdown ||
    !/\[!(?:PRACTICE|NOTE|TIP|HINT|IMPORTANT|WARNING|CAUTION|WATCHOUT|DEFINITION|EXAMPLE|FORMULA|SUMMARY|STEP)\]/i.test(
      markdown,
    )
  ) {
    return markdown;
  }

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
          // If the AI omitted the leading `> ` on the question lines immediately
          // after `> [!PRACTICE]`, absorb the following paragraph into the card
          // instead of rendering an empty PRACTICE QUESTIONS box.
          if (current.length === 0) {
            while (j < lines.length && lines[j].trim() === "") {
              j += 1;
            }
            while (
              j < lines.length &&
              lines[j].trim() !== "" &&
              !/^\s*(?:#{1,6}\s|```|---+$|\*\*\*+$|>|\[![A-Za-z_]+\])/i.test(lines[j])
            ) {
              current.push(`> ${lines[j]}`);
              j += 1;
            }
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

    // For any non-PRACTICE callout like `> [!TIP]` / `> [!WARNING]` / `> [!DEFINITION]`
    // where the AI omitted the leading `> ` on the following paragraph, absorb that paragraph
    // so the card is never rendered empty with its text orphaned outside.
    if (
      !inFence &&
      /^\s*>\s*\[!(?:NOTE|TIP|HINT|IMPORTANT|WARNING|CAUTION|WATCHOUT|DEFINITION|EXAMPLE|FORMULA|SUMMARY|STEP)\]\s*$/i.test(
        line,
      )
    ) {
      out.push(line);
      let j = i + 1;
      let hasQuotedBody = false;
      while (j < lines.length && /^\s*>/.test(lines[j])) {
        hasQuotedBody = true;
        out.push(lines[j]);
        j += 1;
      }
      if (!hasQuotedBody) {
        let peek = j;
        while (peek < lines.length && lines[peek].trim() === "") {
          peek += 1;
        }
        if (
          peek < lines.length &&
          !/^\s*(?:#{1,6}\s|```|---+$|\*\*\*+$|>|\[![A-Za-z_]+\])/i.test(lines[peek])
        ) {
          j = peek;
          while (
            j < lines.length &&
            lines[j].trim() !== "" &&
            !/^\s*(?:#{1,6}\s|```|---+$|\*\*\*+$|>|\[![A-Za-z_]+\])/i.test(lines[j])
          ) {
            out.push(`> ${lines[j]}`);
            j += 1;
          }
        }
      }
      i = j;
      continue;
    }

    out.push(line);
    i += 1;
  }

  return out.join("\n");
}
