import { groupPracticeCallouts } from "./groupPracticeCallouts.ts";
import { preprocessLatex } from "./latexPreprocessor.ts";
import { healStreamingMarkdown } from "./streamingAutoHealer.ts";

export { groupPracticeCallouts } from "./groupPracticeCallouts.ts";
export { preprocessLatex } from "./latexPreprocessor.ts";
export { healStreamingMarkdown } from "./streamingAutoHealer.ts";

export function prepareTutorMarkdown(content: string, streaming = false): string {
  const healed = streaming ? healStreamingMarkdown(content) : content;
  return groupPracticeCallouts(preprocessLatex(healed));
}

export {
  isMarkdownTableSeparator,
  parseInlineMarkdown,
  parseListItem,
  parseMarkdownTableRow,
} from "./markdownSyntax.ts";
export type { InlineMarkdownToken, MarkdownListItem } from "./markdownSyntax.ts";

export { parseMarkdownDocument } from "./markdownDocument.ts";
export type { MarkdownBlock, MarkdownDocument } from "./markdownDocument.ts";

export { MARKDOWN_KATEX_OPTIONS, MARKDOWN_CODE_LANGUAGES, MARKDOWN_CALLOUT_TYPES, resolveMarkdownCodeBlock, resolveMarkdownFencedCallout, isMarkdownCalloutType, prepareMarkdownContent } from "./renderingConfig.ts";
export type { MarkdownContentKind, MarkdownCodeBlockKind, MarkdownFencedCalloutKind } from "./renderingConfig.ts";

export { parseSharedQuizBlock, parseSharedFlashcardsBlock } from "./structuredBlocks.ts";
export type { SharedQuizQuestion, SharedQuizBlock, SharedFlashcard, SharedFlashcardsBlock } from "./structuredBlocks.ts";
