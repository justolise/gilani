import React, { useEffect, useId, useMemo, useRef, useState } from "react";
import DOMPurify from "dompurify";
import {
  Check,
  Copy,
  Download,
  Loader2,
  Maximize2,
  RotateCcw,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { useToast } from "../../../context/toast-context-def";
import { useTheme } from "../../../context/useTheme";

let _lastMermaidTheme: "dark" | "default" | null = null;

async function getMermaid(isDark: boolean) {
  const m = (await import("mermaid")).default;
  const theme = isDark ? "dark" : "default";
  if (_lastMermaidTheme !== theme) {
    _lastMermaidTheme = theme;
    m.initialize({
      startOnLoad: false,
      suppressErrorRendering: true,
      securityLevel: "strict",
      theme,
      fontFamily: "var(--font-sans, inherit)",
    });
  }
  return m;
}

const DiagramLightbox: React.FC<{
  isOpen: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
}> = ({ isOpen, onClose, title, children }) => {
  const [zoom, setZoom] = useState(1);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = "";
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 backdrop-blur-xs p-4 sm:p-6">
      <div className="flex flex-col w-full max-w-5xl h-[85vh] rounded-2xl bg-surface border border-border shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3 border-b border-border bg-surface-muted/50">
          <span className="font-semibold text-xs sm:text-sm text-foreground">{title}</span>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))}
              className="p-1.5 rounded-lg border border-border bg-surface hover:bg-surface-muted text-foreground-muted hover:text-foreground cursor-pointer"
              title="Zoom out"
            >
              <ZoomOut className="h-4 w-4" />
            </button>
            <span className="font-mono text-xs text-foreground-muted w-11 text-center">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(3, z + 0.25))}
              className="p-1.5 rounded-lg border border-border bg-surface hover:bg-surface-muted text-foreground-muted hover:text-foreground cursor-pointer"
              title="Zoom in"
            >
              <ZoomIn className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setZoom(1)}
              className="p-1.5 rounded-lg border border-border bg-surface hover:bg-surface-muted text-foreground-muted hover:text-foreground cursor-pointer"
              title="Reset zoom"
            >
              <RotateCcw className="h-4 w-4" />
            </button>
            <div className="h-4 w-px bg-border mx-1" />
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg bg-surface-muted hover:bg-border text-foreground-muted hover:text-foreground cursor-pointer"
              title="Close (Esc)"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
        <div className="flex-1 overflow-auto p-6 flex items-center justify-center">
          <div
            style={{ transform: `scale(${zoom})`, transformOrigin: "center center" }}
            className="transition-transform duration-150 flex items-center justify-center max-w-full [&>svg]:max-w-full [&>svg]:h-auto"
          >
            {children}
          </div>
        </div>
      </div>
    </div>
  );
};

export const MermaidDiagram: React.FC<{ code: string; isStreaming?: boolean }> = ({
  code,
  isStreaming = false,
}) => {
  const { resolvedTheme } = useTheme();
  const toast = useToast();
  const isDark = resolvedTheme === "dark";
  const rawId = useId();
  const safeId = `mmd-${rawId.replace(/[^a-zA-Z0-9_-]/g, "")}`;

  const [svg, setSvg] = useState("");
  const [failed, setFailed] = useState(false);
  const [copied, setCopied] = useState(false);
  const [lightboxOpen, setLightboxOpen] = useState(false);

  useEffect(() => {
    if (isStreaming || !code.trim()) return;
    let cancelled = false;
    getMermaid(isDark)
      .then((m) => m.render(safeId, code))
      .then(({ svg: rendered }) => {
        if (!cancelled) {
          setSvg(
            DOMPurify.sanitize(rendered, {
              USE_PROFILES: { svg: true, svgFilters: true, html: true },
              ADD_TAGS: ["foreignObject"],
              HTML_INTEGRATION_POINTS: { foreignobject: true },
            }),
          );
          setFailed(false);
        }
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [code, isDark, isStreaming, safeId]);

  const handleCopy = () => {
    navigator.clipboard.writeText(code);
    setCopied(true);
    toast.success("Diagram source copied.");
    window.setTimeout(() => setCopied(false), 2000);
  };

  const handleDownload = () => {
    if (!svg) return;
    const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "diagram.svg";
    link.click();
    URL.revokeObjectURL(url);
  };

  if (isStreaming && !svg) {
    return (
      <div className="my-3 flex items-center gap-2 rounded-xl border border-border bg-surface-muted/50 px-3.5 py-3 text-xs text-foreground-muted">
        <Loader2 className="size-3.5 animate-spin text-primary" />
        <span>Rendering diagram…</span>
      </div>
    );
  }

  if (failed) {
    return (
      <div className="my-3 rounded-xl border border-border bg-surface-muted/40 p-3 text-xs space-y-1.5">
        <span className="font-semibold text-foreground-muted">Diagram source</span>
        <pre className="overflow-x-auto font-mono text-[11px] text-foreground whitespace-pre-wrap">
          {code}
        </pre>
      </div>
    );
  }

  return (
    <>
      <div className="my-3.5 overflow-hidden rounded-xl border border-border bg-surface shadow-xs">
        <div className="flex items-center justify-between border-b border-border bg-surface-muted/50 px-3.5 py-2">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-foreground-muted">
            Diagram
          </span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={handleCopy}
              className="rounded-lg p-1 text-foreground-muted hover:bg-surface hover:text-foreground cursor-pointer"
              title="Copy source"
            >
              {copied ? <Check className="size-3.5 text-success" /> : <Copy className="size-3.5" />}
            </button>
            {svg && (
              <>
                <button
                  type="button"
                  onClick={handleDownload}
                  className="rounded-lg p-1 text-foreground-muted hover:bg-surface hover:text-foreground cursor-pointer"
                  title="Download SVG"
                >
                  <Download className="size-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setLightboxOpen(true)}
                  className="rounded-lg p-1 text-foreground-muted hover:bg-surface hover:text-foreground cursor-pointer"
                  title="Expand & zoom"
                >
                  <Maximize2 className="size-3.5" />
                </button>
              </>
            )}
          </div>
        </div>
        <div
          className="overflow-x-auto p-4 flex justify-center [&>svg]:max-w-full [&>svg]:h-auto"
          dangerouslySetInnerHTML={{ __html: svg }}
        />
      </div>

      <DiagramLightbox isOpen={lightboxOpen} onClose={() => setLightboxOpen(false)} title="Diagram">
        <div dangerouslySetInnerHTML={{ __html: svg }} />
      </DiagramLightbox>
    </>
  );
};

export const SmilesDiagram: React.FC<{ smiles: string; isStreaming?: boolean }> = ({
  smiles,
  isStreaming = false,
}) => {
  const { resolvedTheme } = useTheme();
  const isDark = resolvedTheme === "dark";
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [failed, setFailed] = useState(false);

  const cleanSmiles = useMemo(() => smiles.trim().split(/\s+/)[0] || "", [smiles]);

  useEffect(() => {
    if (isStreaming || !cleanSmiles || !canvasRef.current) return;
    let cancelled = false;
    import("smiles-drawer")
      .then((mod) => {
        if (cancelled || !canvasRef.current) return;
        const SmilesDrawer = (mod.default ?? mod) as typeof mod.default;
        const drawer = new SmilesDrawer.Drawer({
          width: 360,
          height: 240,
          bondThickness: 1.5,
          themes: {
            dark: {
              C: "#f0ede8",
              O: "#f87171",
              N: "#60a5fa",
              F: "#4ade80",
              CL: "#4ade80",
              BR: "#fb923c",
              I: "#c084fc",
              P: "#fb923c",
              S: "#facc15",
              B: "#f9a8d4",
              SI: "#94a3b8",
              H: "#cbd5e1",
              BACKGROUND: "transparent",
            },
            light: {
              C: "#1c1917",
              O: "#dc2626",
              N: "#2563eb",
              F: "#16a34a",
              CL: "#16a34a",
              BR: "#ea580c",
              I: "#9333ea",
              P: "#ea580c",
              S: "#ca8a04",
              B: "#db2777",
              SI: "#475569",
              H: "#44403c",
              BACKGROUND: "transparent",
            },
          },
        });
        SmilesDrawer.parse(
          cleanSmiles,
          (tree: unknown) => {
            if (!cancelled && canvasRef.current) {
              drawer.draw(tree, canvasRef.current, isDark ? "dark" : "light", false);
              setFailed(false);
            }
          },
          () => {
            if (!cancelled) setFailed(true);
          },
        );
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [cleanSmiles, isDark, isStreaming]);

  if (isStreaming) {
    return (
      <div className="my-3 flex items-center gap-2 rounded-xl border border-border bg-surface-muted/50 px-3.5 py-3 text-xs text-foreground-muted">
        <Loader2 className="size-3.5 animate-spin text-primary" />
        <span>Rendering molecular structure…</span>
      </div>
    );
  }

  if (failed) {
    return (
      <div className="my-3 rounded-xl border border-border bg-surface-muted/50 p-3 text-xs font-mono text-foreground">
        SMILES: {cleanSmiles}
      </div>
    );
  }

  return (
    <div className="my-3.5 overflow-hidden rounded-xl border border-border bg-surface p-3 flex flex-col items-center gap-1.5">
      <canvas ref={canvasRef} width={360} height={240} className="max-w-full h-auto" />
      <span className="text-[11px] font-mono text-foreground-muted">{cleanSmiles}</span>
    </div>
  );
};

export const SafeSvgDiagram: React.FC<{ code: string }> = ({ code }) => {
  const [lightboxOpen, setLightboxOpen] = useState(false);

  const cleanSvg = useMemo(
    () =>
      DOMPurify.sanitize(code, {
        USE_PROFILES: { svg: true, svgFilters: true, html: true },
        ADD_TAGS: ["foreignObject"],
        HTML_INTEGRATION_POINTS: { foreignobject: true },
      }),
    [code],
  );

  return (
    <>
      <div className="my-3.5 overflow-hidden rounded-xl border border-border bg-surface shadow-xs">
        <div className="flex items-center justify-between border-b border-border bg-surface-muted/50 px-3.5 py-2">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-foreground-muted">
            Illustration
          </span>
          <button
            type="button"
            onClick={() => setLightboxOpen(true)}
            className="rounded-lg p-1 text-foreground-muted hover:bg-surface hover:text-foreground cursor-pointer"
            title="Expand & zoom"
          >
            <Maximize2 className="size-3.5" />
          </button>
        </div>
        <div
          className="overflow-x-auto bg-white text-slate-900 p-4 flex justify-center [&>svg]:max-w-full [&>svg]:h-auto"
          dangerouslySetInnerHTML={{ __html: cleanSvg }}
        />
      </div>
      <DiagramLightbox
        isOpen={lightboxOpen}
        onClose={() => setLightboxOpen(false)}
        title="Illustration"
      >
        <div
          className="bg-white text-slate-900 rounded-xl p-4"
          dangerouslySetInnerHTML={{ __html: cleanSvg }}
        />
      </DiagramLightbox>
    </>
  );
};
