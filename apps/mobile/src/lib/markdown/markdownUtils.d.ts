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
export function parseInlineMarkdown(input: string): InlineMarkdownToken[];
export function parseListItem(line: string): MarkdownListItem | null;
export function parseMarkdownTableRow(line: string): string[] | null;
export function isMarkdownTableSeparator(cells: string[] | null): boolean;
export function groupPracticeCallouts(markdown: string): string;
