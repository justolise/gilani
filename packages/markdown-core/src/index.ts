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

export {
  hasComplexInlineLatex,
  isMarkdownCalloutType,
  MARKDOWN_CALLOUT_LABELS,
  MARKDOWN_CALLOUT_TYPES,
  MARKDOWN_CODE_LANGUAGES,
  MARKDOWN_KATEX_OPTIONS,
  MERMAID_DIAGRAM_PATTERN,
  needsRichKatexRendering,
  prepareMarkdownContent,
  resolveMarkdownCodeBlock,
  resolveMarkdownFencedCallout,
} from "./renderingConfig.ts";
export type {
  MarkdownContentKind,
  MarkdownCodeBlockKind,
  MarkdownFencedCalloutKind,
} from "./renderingConfig.ts";

export { compileMathExpression } from "./safeMathExpression.ts";
export { validateEducationalBlock } from "./educationalBlockValidation.ts";

export {
  compileGraphExpression,
  escapeDiagramHtml,
  prepareMermaidSource,
  renderFunctionGraphSvg,
  sanitizeHtml,
  sanitizeSvg,
} from "./diagramUtils.ts";
export type { FunctionGraphResult, FunctionGraphTheme } from "./diagramUtils.ts";

export {
  formatMathSymbols,
  formatTextForSpeech,
  LATEX_SYMBOL_PATTERN,
  replaceBareLatexSymbols,
} from "./mathSymbols.ts";

export { parseSharedQuizBlock, parseSharedFlashcardsBlock } from "./structuredBlocks.ts";
export type {
  SharedQuizQuestion,
  SharedQuizBlock,
  SharedFlashcard,
  SharedFlashcardsBlock,
} from "./structuredBlocks.ts";
