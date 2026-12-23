import React, { Suspense, lazy, useState } from "react";
import { Check, Copy, WrapText, ListOrdered } from "lucide-react";
import katex from "katex";
import "katex/contrib/mhchem";
import { ErrorBoundary } from "../../../components/ErrorBoundary";
import { MARKDOWN_KATEX_OPTIONS, resolveMarkdownCodeBlock } from "@gilaniai/markdown-core";
import { useToast } from "../../../context/toast-context-def";
import { CalloutCard } from "./CalloutCards";
import { MermaidDiagram, SafeSvgDiagram, SmilesDiagram } from "./DiagramRenderers";
import {
  CircuitDiagramBlock,
  FlashcardsBlock,
  FreeBodyDiagramBlock,
  FunctionGraphBlock,
  GeometryBlock,
  HtmlPreviewBlock,
  InteractiveQuizBlock,
  StructuredMathOrChemCard,
} from "./EducationalBlocks";
import { sanitizeMermaidLabels } from "./latexPreprocessor";
import { validateEducationalBlock } from "./educationalBlockValidation";

const LazyHighlighter = lazy(async () => {
  const [{ Prism }, { oneDark }] = await Promise.all([
    import("react-syntax-highlighter"),
    import("react-syntax-highlighter/dist/esm/styles/prism"),
  ]);
  return {
    default: ({
      language,
      wrapLongLines,
      showLineNumbers,
      code,
    }: {
      language: string;
      wrapLongLines: boolean;
      showLineNumbers: boolean;
      code: string;
    }) => (
      <Prism
        language={language || "text"}
        style={oneDark}
        wrapLongLines={wrapLongLines}
        showLineNumbers={showLineNumbers}
        customStyle={{
          margin: 0,
          borderRadius: 0,
          padding: "0.9rem 1rem",
          fontSize: "0.8125rem",
          lineHeight: "1.6",
        }}
      >
        {code}
      </Prism>
    ),
  };
});

const MERMAID_PATTERN =
  /^\s*(graph|flowchart|sequenceDiagram|classDiagram|stateDiagram|erDiagram|gantt|pie|gitGraph|journey|quadrantChart|timeline|xychart-beta|block-beta|mindmap)\b/;

/**
 * Extract source text from ReactMarkdown's code child without stringifying
 * nested React elements (which produces the literal "[object Object]").
 */
function extractCodeText(node: React.ReactNode): string {
  return React.Children.toArray(node)
    .map((child) => {
      if (typeof child === "string" || typeof child === "number") {
        return String(child);
      }
      if (!React.isValidElement(child)) return "";

      if (child.type === "br") return "\n";

      const element = child as React.ReactElement<{ children?: React.ReactNode }>;
      return extractCodeText(element.props.children);
    })
    .join("");
}

export const MarkdownPre: React.FC<{
  children?: React.ReactNode;
  isStreaming?: boolean;
}> = ({ children, isStreaming = false }) => {
  const toast = useToast();
  const [copied, setCopied] = useState(false);
  const [wrapLines, setWrapLines] = useState(false);
  const [showNumbers, setShowNumbers] = useState(false);

  const child = React.Children.toArray(children).find(React.isValidElement) as
    React.ReactElement<{ className?: string; children?: React.ReactNode }> | undefined;
  const rawClassName = typeof child?.props?.className === "string" ? child.props.className : "";
  const rawLang = rawClassName.replace("language-", "").toLowerCase().trim();
  const langs = rawLang.split(/\s+/).filter(Boolean);
  const sharedBlockKind = resolveMarkdownCodeBlock(rawLang);
  const code = extractCodeText(child ? child.props.children : children).replace(/\n$/, "");

  if (!child) {
    return <pre className="overflow-x-auto whitespace-pre-wrap text-sm">{children}</pre>;
  }

  if (langs.includes("math-render-fallback")) {
    return (
      <div
        role="note"
        className="my-3 rounded-xl border border-border bg-surface-muted/55 px-4 py-3"
      >
        <p className="mb-2 text-xs text-muted-foreground">
          This expression could not be formatted as mathematics. The original source is preserved
          below.
        </p>
        <pre className="overflow-x-auto whitespace-pre-wrap text-sm">
          <code>{code}</code>
        </pre>
      </div>
    );
  }

  if (langs.includes("html-preview")) {
    return (
      <ErrorBoundary inline sectionName="HTML preview">
        <HtmlPreviewBlock code={code} />
      </ErrorBoundary>
    );
  }

  if (sharedBlockKind === "quiz") {
    return (
      <ErrorBoundary inline sectionName="Practice quiz">
        <InteractiveQuizBlock code={code} />
      </ErrorBoundary>
    );
  }

  if (sharedBlockKind === "flashcards") {
    return (
      <ErrorBoundary inline sectionName="Flashcards">
        <FlashcardsBlock code={code} />
      </ErrorBoundary>
    );
  }

  const validation = validateEducationalBlock(rawLang, code);
  if (validation.valid === false) {
    return (
      <div className="my-3 rounded-xl border border-border bg-surface-muted/55 px-4 py-3">
        <p className="mb-2 text-xs text-muted-foreground">
          This visual could not be rendered safely: {validation.reason} The original content is
          preserved below.
        </p>
        <pre className="overflow-x-auto whitespace-pre-wrap text-xs">
          <code>{code}</code>
        </pre>
      </div>
    );
  }

  const isMermaid = langs.includes("mermaid") || MERMAID_PATTERN.test(code);
  if (isMermaid) {
    const clean = sanitizeMermaidLabels(
      code
        .replace(/\$\\longrightarrow\$/g, "-->")
        .replace(/\$\\rightarrow\$/g, "-->")
        .replace(/\$\\to\$/g, "-->")
        .replace(/\$\\leftarrow\$/g, "<--")
        .replace(/\$\\leftrightarrow\$/g, "<-->"),
    );
    return (
      <ErrorBoundary
        inline
        sectionName="Diagram"
        fallbackContent={<pre className="whitespace-pre-wrap text-xs">{code}</pre>}
      >
        <MermaidDiagram code={clean} isStreaming={isStreaming} />
      </ErrorBoundary>
    );
  }

  if (langs.some((l) => ["smiles", "smi", "molecule", "chemistry:molecule"].includes(l))) {
    return (
      <ErrorBoundary
        inline
        sectionName="Molecular structure"
        fallbackContent={<pre className="whitespace-pre-wrap text-xs">{code}</pre>}
      >
        <SmilesDiagram smiles={code} isStreaming={isStreaming} />
      </ErrorBoundary>
    );
  }

  if (
    langs.some((l) => ["function-plot", "plot", "maths:graph"].includes(l)) ||
    (langs.includes("graph") && !MERMAID_PATTERN.test(code)) ||
    /^Function specification:\s*\{/i.test(code.trim()) ||
    (/"fn"\s*:/.test(code) && /"xAxis"\s*:/.test(code))
  ) {
    const cleanGraphCode = code.trim().startsWith("{")
      ? code
      : code.replace(/^[^{]*(\{[\s\S]*\})\s*$/, "$1");
    return (
      <ErrorBoundary
        inline
        sectionName="Function graph"
        fallbackContent={<pre className="whitespace-pre-wrap text-xs">{code}</pre>}
      >
        <FunctionGraphBlock code={cleanGraphCode} />
      </ErrorBoundary>
    );
  }

  if (langs.some((l) => ["geometry", "maths:geometry"].includes(l))) {
    return (
      <ErrorBoundary
        inline
        sectionName="Geometric diagram"
        fallbackContent={<pre className="whitespace-pre-wrap text-xs">{code}</pre>}
      >
        <GeometryBlock code={code} />
      </ErrorBoundary>
    );
  }

  if (langs.some((l) => ["fbd", "physics:fbd"].includes(l))) {
    return (
      <ErrorBoundary
        inline
        sectionName="Free body diagram"
        fallbackContent={<pre className="whitespace-pre-wrap text-xs">{code}</pre>}
      >
        <FreeBodyDiagramBlock code={code} />
      </ErrorBoundary>
    );
  }

  if (langs.some((l) => ["circuit", "physics:circuit"].includes(l))) {
    return (
      <ErrorBoundary
        inline
        sectionName="Circuit diagram"
        fallbackContent={<pre className="whitespace-pre-wrap text-xs">{code}</pre>}
      >
        <CircuitDiagramBlock code={code} />
      </ErrorBoundary>
    );
  }

  if (langs.some((l) => ["svg", "diagram"].includes(l))) {
    return (
      <ErrorBoundary
        inline
        sectionName="SVG illustration"
        fallbackContent={<pre className="whitespace-pre-wrap text-xs">{code}</pre>}
      >
        <SafeSvgDiagram code={code} />
      </ErrorBoundary>
    );
  }

  if (langs.some((l) => ["math", "latex", "tex"].includes(l))) {
    let html: string | null = null;
    try {
      html = katex.renderToString(code, {
        ...MARKDOWN_KATEX_OPTIONS,
        throwOnError: true,
        displayMode: true,
      });
    } catch {
      // Keep the original source visible when KaTeX cannot parse the expression.
    }

    if (html === null) {
      return (
        <div className="my-3 rounded-xl border border-border bg-surface-muted/55 px-4 py-3">
          <p className="mb-2 text-xs text-muted-foreground">
            This equation could not be formatted. The original expression is shown below.
          </p>
          <pre className="overflow-x-auto whitespace-pre-wrap text-sm">
            <code>{code}</code>
          </pre>
        </div>
      );
    }

    return (
      <div
        className="my-3 overflow-x-auto rounded-xl border border-border bg-surface-muted/55 px-4 py-3"
        dangerouslySetInnerHTML={{ __html: html }}
      />
    );
  }

  if (langs.some((l) => ["formula", "maths:formula"].includes(l))) {
    return <StructuredMathOrChemCard title="Formula" code={code} />;
  }
  if (langs.some((l) => ["kinematics", "physics:kinematics"].includes(l))) {
    return <StructuredMathOrChemCard title="Kinematics" code={code} />;
  }
  if (langs.some((l) => ["matrix", "maths:matrix"].includes(l))) {
    return <StructuredMathOrChemCard title="Matrix" code={code} />;
  }
  if (langs.some((l) => ["unit", "maths:unit"].includes(l))) {
    return <StructuredMathOrChemCard title="Units" code={code} />;
  }
  if (langs.some((l) => ["chemistry", "chem", "reaction", "chemistry:reaction"].includes(l))) {
    return <StructuredMathOrChemCard title="Chemical Equation" code={code} />;
  }

  // Fenced pedagogical cards
  if (rawLang === "definition") return <CalloutCard kind="DEFINITION">{code}</CalloutCard>;
  if (rawLang === "example" || rawLang === "worked-example") {
    return <CalloutCard kind="EXAMPLE">{code}</CalloutCard>;
  }
  if (rawLang === "warning" || rawLang === "common-mistake") {
    return <CalloutCard kind="WARNING">{code}</CalloutCard>;
  }
  if (rawLang === "tip" || rawLang === "study-tip") {
    return <CalloutCard kind="TIP">{code}</CalloutCard>;
  }
  if (rawLang === "summary") return <CalloutCard kind="SUMMARY">{code}</CalloutCard>;
  if (rawLang === "practice") return <CalloutCard kind="PRACTICE">{code}</CalloutCard>;

  const displayLang = langs[0] || "code";

  const handleCopy = () => {
    navigator.clipboard.writeText(code);
    setCopied(true);
    toast.success("Code copied to clipboard.");
    window.setTimeout(() => setCopied(false), 2000);
  };

  return (
    <ErrorBoundary inline sectionName="Code block">
      <div className="my-3.5 overflow-hidden rounded-xl border border-border bg-[#282c34] shadow-xs">
        <div className="flex items-center justify-between border-b border-white/10 bg-black/25 px-3.5 py-2 text-[11px] text-slate-300">
          <span className="font-mono font-semibold uppercase tracking-wider">{displayLang}</span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setWrapLines((v) => !v)}
              className={`rounded-md p-1 hover:bg-white/10 cursor-pointer ${
                wrapLines ? "text-white bg-white/10" : "text-slate-300"
              }`}
              title="Toggle line wrap"
            >
              <WrapText className="size-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setShowNumbers((v) => !v)}
              className={`rounded-md p-1 hover:bg-white/10 cursor-pointer ${
                showNumbers ? "text-white bg-white/10" : "text-slate-300"
              }`}
              title="Toggle line numbers"
            >
              <ListOrdered className="size-3.5" />
            </button>
            <button
              type="button"
              onClick={handleCopy}
              className="rounded-md p-1 hover:bg-white/10 text-slate-300 cursor-pointer"
              title="Copy code"
            >
              {copied ? (
                <Check className="size-3.5 text-emerald-400" />
              ) : (
                <Copy className="size-3.5" />
              )}
            </button>
          </div>
        </div>
        <div className="overflow-x-auto">
          <Suspense
            fallback={
              <pre className="p-4 text-xs font-mono text-slate-200 overflow-x-auto">{code}</pre>
            }
          >
            <LazyHighlighter
              language={displayLang}
              wrapLongLines={wrapLines}
              showLineNumbers={showNumbers}
              code={code}
            />
          </Suspense>
        </div>
      </div>
    </ErrorBoundary>
  );
};
