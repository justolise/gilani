import React, { useEffect, useMemo, useRef, useState } from "react";
import katex from "katex";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import "katex/contrib/mhchem";
import {
  MARKDOWN_KATEX_OPTIONS,
  parseMarkdownDocument,
  prepareMarkdownContent,
  type MarkdownContentKind,
} from "@gilaniai/markdown-core";

import { ErrorBoundary } from "../../components/ErrorBoundary";
import { CalloutCard } from "./markdown/CalloutCards";
import { extractCalloutFromBlockquote } from "./markdown/calloutUtils";
import { MarkdownPre } from "./markdown/MarkdownCode";
import { repairIncompleteLatexArray } from "./markdown/latexPreprocessor";

interface StreamingMarkdownProps {
  content: string;
  isStreaming?: boolean;
  className?: string;
  disableLinks?: boolean;
  contentKind?: MarkdownContentKind;
}

const KATEX_OPTIONS = MARKDOWN_KATEX_OPTIONS;

type MathHastNode = {
  type?: string;
  tagName?: string;
  properties?: { className?: unknown; [key: string]: unknown };
  children?: MathHastNode[];
  value?: string;
};

function rehypeValidateMath() {
  return (tree: MathHastNode) => {
    const getText = (node: MathHastNode): string =>
      node.type === "text" ? (node.value ?? "") : (node.children ?? []).map(getText).join("");
    const visit = (node: MathHastNode) => {
      const classes = node.properties?.className;
      const isMathNode =
        node.type === "element" &&
        Array.isArray(classes) &&
        (classes.includes("math-display") || classes.includes("math-inline"));
      if (isMathNode) {
        const source = getText(node);
        const displayMode = classes.includes("math-display");
        const repairedSource = repairIncompleteLatexArray(source);
        const candidate = repairedSource ?? source;
        try {
          katex.renderToString(candidate, {
            ...KATEX_OPTIONS,
            throwOnError: true,
            displayMode,
          });
          if (repairedSource) {
            node.children = [{ type: "text", value: repairedSource }];
          }
        } catch {
          // Render an intentional, readable source fallback instead of leaking
          // the internal "math-render-fallback" marker as a code-language label.
          node.tagName = "pre";
          node.properties = {};
          node.children = [
            {
              type: "element",
              tagName: "code",
              properties: { className: ["math-render-fallback"] },
              children: [{ type: "text", value: source }],
            },
          ];
          return;
        }
      }
      for (const child of node.children ?? []) visit(child);
    };
    visit(tree);
  };
}

function remarkDisableIndentedCode(this: { data: () => Record<string, unknown> }) {
  const data = this.data();
  const ext = (data.micromarkExtensions as unknown[] | undefined) || [];
  ext.push({ disable: { null: ["codeIndented"] } });
  data.micromarkExtensions = ext;
}

export const StreamingMarkdown: React.FC<StreamingMarkdownProps> = React.memo(
  ({
    content,
    isStreaming = false,
    className = "",
    disableLinks = false,
    contentKind = "tutor",
  }) => {
    // Parsing Markdown + KaTeX on every token delta is expensive on low-end phones.
    // Throttle (do not debounce) updates to ~60 ms so tokens render smoothly without freezing.
    const [streamingContent, setStreamingContent] = useState(content);
    const latestContentRef = useRef(content);
    const lastFlushAtRef = useRef(0);
    const throttleTimerRef = useRef<number | null>(null);
    latestContentRef.current = content;

    useEffect(() => {
      if (!isStreaming) {
        if (throttleTimerRef.current !== null) {
          window.clearTimeout(throttleTimerRef.current);
          throttleTimerRef.current = null;
        }
        setStreamingContent(content);
        lastFlushAtRef.current = Date.now();
        return;
      }

      const now = Date.now();
      const elapsed = now - lastFlushAtRef.current;
      if (elapsed >= 60) {
        if (throttleTimerRef.current !== null) {
          window.clearTimeout(throttleTimerRef.current);
          throttleTimerRef.current = null;
        }
        lastFlushAtRef.current = now;
        setStreamingContent(content);
        return;
      }

      if (throttleTimerRef.current === null) {
        throttleTimerRef.current = window.setTimeout(() => {
          throttleTimerRef.current = null;
          lastFlushAtRef.current = Date.now();
          setStreamingContent(latestContentRef.current);
        }, 60 - elapsed);
      }
    }, [content, isStreaming]);

    useEffect(
      () => () => {
        if (throttleTimerRef.current !== null) {
          window.clearTimeout(throttleTimerRef.current);
        }
      },
      [],
    );

    const renderContent = isStreaming ? streamingContent : content;
    const processed = useMemo(() => {
      if (!renderContent) return "";
      return prepareMarkdownContent(renderContent, { streaming: isStreaming, kind: contentKind });
    }, [renderContent, isStreaming, contentKind]);
    const markdownDocument = useMemo(() => parseMarkdownDocument(processed), [processed]);

    const rehypePlugins = useMemo(
      () => [
        rehypeValidateMath,
        [
          rehypeKatex,
          {
            ...KATEX_OPTIONS,
            errorColor: isStreaming ? "transparent" : "var(--danger)",
          },
        ],
      ],
      [isStreaming],
    );

    const components = useMemo<Components>(
      () => ({
        pre: ({ children }) => <MarkdownPre isStreaming={isStreaming}>{children}</MarkdownPre>,
        table: ({ children }) => (
          <div className="markdown-table-wrap">
            <table>{children}</table>
          </div>
        ),
        blockquote: ({ children }) => {
          const { type, cleanedChildren } = extractCalloutFromBlockquote(children);
          if (type) {
            return <CalloutCard kind={type}>{cleanedChildren}</CalloutCard>;
          }
          return <blockquote>{children}</blockquote>;
        },
        a: ({ href, children }) =>
          disableLinks ? (
            <span>{children}</span>
          ) : (
            <a href={href} target="_blank" rel="noopener noreferrer">
              {children}
            </a>
          ),
      }),
      [isStreaming, disableLinks],
    );

    return (
      <ErrorBoundary inline sectionName="Formatted explanation">
        <div className={`markdown-content ${className}`}>
          <ReactMarkdown
            remarkPlugins={[remarkGfm, remarkMath, remarkDisableIndentedCode as never]}
            rehypePlugins={rehypePlugins as never}
            components={components}
          >
            {markdownDocument.source}
          </ReactMarkdown>
          {isStreaming && (
            <span className="inline-block w-1.5 h-4 ml-0.5 bg-primary animate-pulse align-middle rounded-xs" />
          )}
        </div>
      </ErrorBoundary>
    );
  },
);
