import React, { Component, useEffect, useMemo, useState } from "react";
import { Platform, ScrollView, StyleSheet, Text, View } from "react-native";
import { SvgXml } from "react-native-svg";
import { WebView, WebViewMessageEvent } from "react-native-webview";
import {
  escapeDiagramHtml,
  MARKDOWN_KATEX_OPTIONS,
  prepareMermaidSource,
  renderFunctionGraphSvg,
  sanitizeHtml,
  sanitizeSvg,
} from "@gilaniai/markdown-core";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

export type DiagramKind = "math" | "inline-math" | "mermaid" | "svg" | "smiles" | "graph" | "html";

interface DiagramWebCardProps {
  kind: DiagramKind;
  source: string;
  title?: string;
  /** Native readable fallback shown until KaTeX has rendered successfully. */
  fallbackText?: string;
  /** Optional formatted ReactNode fallback (e.g. inline markdown spans) shown before KaTeX loads. */
  fallbackNode?: React.ReactNode;
}

class SvgErrorBoundary extends Component<
  { fallback: React.ReactNode; children: React.ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false };
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  render() {
    return this.state.hasError ? this.props.fallback : this.props.children;
  }
}

function ensureSvgXmlns(rawSvg: string, currentColor?: string): string {
  const trimmed = rawSvg.trim();
  if (!trimmed || !/<svg\b/i.test(trimmed)) return "";
  let out = trimmed.replace(/<svg\b([^>]*)>/i, (_full, attrs: string) => {
    let nextAttrs = attrs;
    if (!/\bxmlns\s*=/i.test(nextAttrs)) {
      nextAttrs += ' xmlns="http://www.w3.org/2000/svg"';
    }
    if (!/\bviewbox\s*=/i.test(nextAttrs)) {
      const wMatch = /\bwidth\s*=\s*["']\s*([\d.]+)/i.exec(nextAttrs);
      const hMatch = /\bheight\s*=\s*["']\s*([\d.]+)/i.exec(nextAttrs);
      if (wMatch && hMatch) {
        nextAttrs += ` viewBox="0 0 ${wMatch[1]} ${hMatch[1]}"`;
      }
    }
    // Ensure responsive scaling & centered aspect ratio across WebView and SvgXml.
    if (!/\bpreserveaspectratio\s*=/i.test(nextAttrs)) {
      nextAttrs += ' preserveAspectRatio="xMidYMid meet"';
    }
    return `<svg${nextAttrs}>`;
  });
  if (currentColor) {
    out = out.replace(/currentColor/g, currentColor);
  }
  return out;
}

/**
 * Adapt hardcoded light-background AI SVGs so they respect dark, light, and system themes.
 * Keeps semantic accent colors (red, blue, green, orange) intact while preventing blinding
 * white boxes or invisible black labels in dark mode.
 */
function adaptSvgToTheme(svgXml: string, colors: ThemeColors, isDark: boolean): string {
  const lightBgValues = /^(?:white|#fff|#ffffff|#fafafa|#f9fafb|#f8fafc|#f5f5f5|#f1f5f9)$/i;
  const darkInkValues =
    /^(?:black|#000|#000000|#111|#111111|#111827|#0f172a|#1e293b|#1f2937|#222|#222222|#333|#333333|#334155|#374151)$/i;

  let replacedRootBg = false;
  return svgXml.replace(/<([a-zA-Z][\w:-]*)\b([^>]*)>/g, (tag, name: string, attrs: string) => {
    const tagLower = name.toLowerCase();
    // Convert the first large background <rect> with a white fill to transparent
    // so the SVG sits naturally on the assistant bubble background.
    if (tagLower === "rect" && !replacedRootBg) {
      const fillMatch = /\bfill\s*=\s*(?:"([^"]*)"|'([^']*)')/i.exec(attrs);
      const fillVal = (fillMatch?.[1] ?? fillMatch?.[2] ?? "").trim();
      const xMatch = /\bx\s*=\s*(?:"([^"]*)"|'([^']*)')/i.exec(attrs);
      const yMatch = /\by\s*=\s*(?:"([^"]*)"|'([^']*)')/i.exec(attrs);
      const xVal = Number(xMatch?.[1] ?? xMatch?.[2] ?? 0);
      const yVal = Number(yMatch?.[1] ?? yMatch?.[2] ?? 0);
      if (lightBgValues.test(fillVal) && xVal <= 10 && yVal <= 10) {
        replacedRootBg = true;
        const nextAttrs = attrs.replace(/\bfill\s*=\s*(?:"[^"]*"|'[^']*')/i, 'fill="transparent"');
        return `<${name}${nextAttrs}>`;
      }
    }

    if (!isDark) return tag;

    const nextAttrs = attrs.replace(
      /\b(fill|stroke)\s*=\s*(?:"([^"]*)"|'([^']*)')/gi,
      (attrFull, attrName: string, dqVal?: string, sqVal?: string) => {
        const val = (dqVal ?? sqVal ?? "").trim();
        if (darkInkValues.test(val)) {
          return `${attrName}="${colors.text}"`;
        }
        if (lightBgValues.test(val) && attrName.toLowerCase() === "fill") {
          return `${attrName}="${colors.surface}"`;
        }
        return attrFull;
      },
    );
    return `<${name}${nextAttrs}>`;
  });
}

/** Remove fixed pixel width/height on the root <svg> so CSS/viewBox fits the mobile screen cleanly. */
function makeSvgResponsive(svgXml: string): string {
  return svgXml.replace(/<svg\b([^>]*)>/i, (_full, attrs: string) => {
    const cleaned = attrs
      .replace(/\swidth\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi, "")
      .replace(/\sheight\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi, "");
    return `<svg${cleaned}>`;
  });
}

/** Android react-native-svg SvgXml has incomplete support for markers, gradients, and foreignObject. */
function needsWebViewForSvg(svgXml: string): boolean {
  return /<(?:marker|lineargradient|radialgradient|foreignobject|pattern|mask)\b|\bmarker-(?:start|mid|end)\s*=/i.test(
    svgXml,
  );
}

/** Strip font-family attributes that may reference desktop fonts missing on Android. */
function prepareSvgForNativeXml(svgXml: string): string {
  return svgXml.replace(/\sfont-family\s*=\s*(?:"[^"]*"|'[^']*')/gi, "");
}

function estimateSvgHeight(source: string, kind: DiagramKind): number {
  if (kind === "graph") return 292;
  if (kind === "svg") {
    const vb = /viewBox\s*=\s*["']\s*[-\d.]+\s+[-\d.]+\s+([\d.]+)\s+([\d.]+)\s*["']/i.exec(source);
    if (vb) {
      const w = Number(vb[1]);
      const h = Number(vb[2]);
      if (Number.isFinite(w) && Number.isFinite(h) && w > 0 && h > 0) {
        return Math.max(140, Math.min(560, Math.ceil((h / w) * 340) + 20));
      }
    }
    return 260;
  }
  if (kind === "inline-math") return 30;
  if (kind === "math") return 56;
  return 240;
}

function safeJsonStringify(value: unknown): string {
  return JSON.stringify(value).replace(/</g, "\\u003c");
}

const WEBVIEW_CSP =
  "default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net/; " +
  "style-src 'unsafe-inline' https://cdn.jsdelivr.net/; " +
  "font-src https://cdn.jsdelivr.net/ data:; " +
  "img-src data: blob: https://cdn.jsdelivr.net/; connect-src https://cdn.jsdelivr.net/; " +
  "object-src 'none'; base-uri 'none'; form-action 'none'; frame-src 'none'; " +
  "media-src 'none'; worker-src blob:; frame-ancestors 'none'; script-src-attr 'none'";

const HTML_CSP =
  "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src 'none'; " +
  "script-src 'none'; connect-src 'none'; object-src 'none'; base-uri 'none'; " +
  "form-action 'none'; frame-src 'none'; frame-ancestors 'none';";

function buildHtml(
  kind: DiagramKind,
  source: string,
  colors: ThemeColors,
  isDark: boolean,
): string {
  if (kind === "svg") {
    const safeSvg = adaptSvgToTheme(
      makeSvgResponsive(ensureSvgXmlns(sanitizeSvg(source), colors.text)),
      colors,
      isDark,
    );
    return `<!DOCTYPE html>
<html><head><meta http-equiv="Content-Security-Policy" content="${WEBVIEW_CSP}">
<meta name="viewport" content="width=device-width,initial-scale=1.0,maximum-scale=1.0">
<style>
  *{box-sizing:border-box;}
  html,body{margin:0;padding:0;width:100%;background:transparent;color:${colors.text};overflow:hidden;}
  #svg-wrap{width:100%;padding:6px 0;text-align:center;}
  #svg-wrap svg{width:100% !important;max-width:100% !important;height:auto !important;max-height:460px;display:block;margin:0 auto;}
</style>
</head><body><div id="svg-wrap">${safeSvg}</div>
<script>
(function(){
  function sendHeight(){
    if(!window.ReactNativeWebView) return;
    var svg = document.querySelector("#svg-wrap svg");
    var rect = svg ? svg.getBoundingClientRect() : null;
    var rawH = rect && rect.height > 0 ? rect.height + 16 : document.body.scrollHeight + 12;
    var h = Math.max(120, Math.min(520, Math.ceil(rawH)));
    window.ReactNativeWebView.postMessage(JSON.stringify({height:h, rendered:true}));
  }
  if(document.readyState === "complete"){ sendHeight(); } else { window.addEventListener("load", sendHeight); }
  setTimeout(sendHeight, 120);
  setTimeout(sendHeight, 350);
})();
</script>
</body></html>`;
  }

  if (kind === "html") {
    const safeHtml = sanitizeHtml(source);
    return `<!DOCTYPE html>
<html><head><meta http-equiv="Content-Security-Policy" content="${HTML_CSP}">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<style>body{margin:0;padding:8px 0;background:transparent;color:${colors.text};font-family:-apple-system,BlinkMacSystemFont,sans-serif;font-size:14px;line-height:1.5;}</style>
</head><body>${safeHtml}</body></html>`;
  }

  if (kind === "smiles") {
    const cleanSmiles = source.trim().split(/\s+/)[0] || "";
    return `<!DOCTYPE html>
<html><head><meta http-equiv="Content-Security-Policy" content="${WEBVIEW_CSP}">
<meta name="viewport" content="width=device-width,initial-scale=1.0,maximum-scale=1.0">
<script src="https://cdn.jsdelivr.net/npm/smiles-drawer@2.1.7/dist/smiles-drawer.min.js"></script>
<style>
  *{box-sizing:border-box;}
  html,body{margin:0;padding:6px 0;width:100%;background:transparent;color:${colors.text};text-align:center;font-family:sans-serif;overflow:hidden;}
  canvas{width:100%;max-width:340px;height:auto;display:block;margin:0 auto;}
  .err{font-family:monospace;font-size:12px;color:${colors.textMuted};}
</style>
</head><body>
<canvas id="mol" width="340" height="220"></canvas>
<div id="err" class="err"></div>
<script>
(function(){
  function drawMol(){
    try {
      var drawer = new SmilesDrawer.Drawer({
        width:340,
        height:220,
        bondThickness:1.5,
        themes:{
          dark:{C:"#f0ede8",O:"#f87171",N:"#60a5fa",F:"#4ade80",CL:"#4ade80",BR:"#fb923c",I:"#c084fc",P:"#fb923c",S:"#facc15",B:"#f9a8d4",SI:"#94a3b8",H:"#cbd5e1",BACKGROUND:"transparent"},
          light:{C:"#1c1917",O:"#dc2626",N:"#2563eb",F:"#16a34a",CL:"#16a34a",BR:"#ea580c",I:"#9333ea",P:"#ea580c",S:"#ca8a04",B:"#db2777",SI:"#475569",H:"#44403c",BACKGROUND:"transparent"}
        }
      });
      SmilesDrawer.parse(${safeJsonStringify(cleanSmiles)}, function(tree){
        drawer.draw(tree, "mol", ${isDark ? '"dark"' : '"light"'}, false);
      }, function(){
        document.getElementById("err").textContent = ${safeJsonStringify(cleanSmiles)};
      });
    } catch(e) {
      document.getElementById("err").textContent = ${safeJsonStringify(cleanSmiles)};
    }
    setTimeout(function(){
      if(window.ReactNativeWebView){
        window.ReactNativeWebView.postMessage(JSON.stringify({height:244}));
      }
    }, 150);
  }
  if(document.readyState === "complete"){ drawMol(); } else { window.addEventListener("load", drawMol); }
})();
</script></body></html>`;
  }

  if (kind === "graph") {
    const { svg, legend } = renderFunctionGraphSvg(source, {
      gridColor: isDark ? "rgba(255,255,255,0.12)" : "rgba(0,0,0,0.08)",
      axisColor: colors.textMuted,
      labelColor: colors.text,
    });
    const legendHtml = legend
      .map(
        (item) =>
          `<span style="color:${colors.text}"><span class="dot" style="background:${item.color}"></span>${escapeDiagramHtml(item.label)}</span>`,
      )
      .join("");
    return `<!DOCTYPE html>
<html><head><meta http-equiv="Content-Security-Policy" content="${HTML_CSP}">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<style>
  body{margin:0;padding:8px 0;background:transparent;color:${colors.text};font-family:-apple-system,BlinkMacSystemFont,sans-serif;}
  svg{width:100%;height:auto;display:block;}
  .legend{display:flex;flex-wrap:wrap;gap:10px;margin-top:6px;font-size:12px;}
  .dot{display:inline-block;width:9px;height:9px;border-radius:99px;margin-right:4px;}
</style>
</head><body>
<div id="plot">${svg}</div>
<div id="legend" class="legend">${legendHtml}</div>
</body></html>`;
  }

  if (kind === "mermaid") {
    const clean = prepareMermaidSource(source);
    return `<!DOCTYPE html>
<html><head><meta http-equiv="Content-Security-Policy" content="${WEBVIEW_CSP}">
<meta name="viewport" content="width=device-width,initial-scale=1.0,maximum-scale=1.0">
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.3/dist/mermaid.min.js"></script>
<style>
  *{box-sizing:border-box;}
  html,body{margin:0;padding:6px 0;width:100%;background:transparent;color:${colors.text};font-family:-apple-system,BlinkMacSystemFont,sans-serif;overflow:hidden;}
  #out{width:100%;text-align:center;}
  #out svg{width:100% !important;max-width:100% !important;height:auto !important;max-height:480px;display:block;margin:0 auto;}
  .err{font-size:12px;color:${colors.textMuted};background:${colors.surfaceMuted};padding:10px;border-radius:8px;white-space:pre-wrap;font-family:monospace;text-align:left;}
</style>
</head><body>
<div id="out"></div>
<script>
(function(){
  async function renderDiagram(){
    try {
      mermaid.initialize({startOnLoad:false,suppressErrorRendering:true,securityLevel:"strict",theme:${isDark ? '"dark"' : '"neutral"'}});
      var res = await mermaid.render("mmd_diag", ${safeJsonStringify(clean)});
      document.getElementById("out").innerHTML = res.svg;
      setTimeout(function(){
        if(window.ReactNativeWebView){
          var h = Math.max(160, Math.min(520, document.body.scrollHeight + 12));
          window.ReactNativeWebView.postMessage(JSON.stringify({height:h}));
        }
      }, 80);
    } catch (e) {
      document.getElementById("out").innerHTML = '<div class="err">' + ${safeJsonStringify(clean)}.replace(/</g,"&lt;") + '</div>';
      if(window.ReactNativeWebView){
        window.ReactNativeWebView.postMessage(JSON.stringify({height:160, error:true}));
      }
    }
  }
  if(document.readyState === "complete"){ renderDiagram(); } else { window.addEventListener("load", renderDiagram); }
})();
</script>
</body></html>`;
  }

  return `<!DOCTYPE html>
<html><head><meta http-equiv="Content-Security-Policy" content="${WEBVIEW_CSP}">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.18.10/dist/katex.min.css">
<script src="https://cdn.jsdelivr.net/npm/katex@0.18.10/dist/katex.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/katex@0.18.10/dist/contrib/mhchem.min.js"></script>
<style>
  *{box-sizing:border-box;}
  html,body{margin:0;padding:0;background:transparent;color:${colors.text};width:100%;font-family:-apple-system,BlinkMacSystemFont,sans-serif;}
  #wrap{padding:${kind === "inline-math" ? "0 3px 6px 0" : "6px 2px"};width:100%;max-width:100%;overflow-x:auto;overflow-y:hidden;scrollbar-width:none;-ms-overflow-style:none;touch-action:pan-x;}
  #wrap::-webkit-scrollbar{display:none;}
  #math{${
    kind === "inline-math"
      ? "width:100%;min-width:0;max-width:100%;font-size:15px;line-height:1.72;overflow-wrap:normal;word-break:normal;"
      : "font-size:16px;display:flex;justify-content:center;align-items:center;min-width:100%;width:max-content;"
  }}
  .katex{display:inline-block;max-width:100%;font-size:1.06em;line-height:1.25;vertical-align:middle;white-space:nowrap;overflow-x:auto;overflow-y:hidden;scrollbar-width:none;-ms-overflow-style:none;}
  .katex::-webkit-scrollbar,.katex-display::-webkit-scrollbar{display:none;}
  .katex-display{width:max-content;min-width:100%;max-width:none;margin:0.35em 0 !important;overflow:visible;padding:2px 0;}
  .katex-display > .katex{max-width:none;}
  .katex .frac-line{border-bottom-width:0.06em !important;}
  a{color:${colors.primary};text-decoration:underline;font-weight:600;}
  code{font-family:monospace;font-size:0.9em;background:${colors.surfaceMuted};padding:1px 4px;border-radius:4px;}
</style>
</head><body><div id="wrap"><div id="math"></div></div>
<script>
(function(){
  var kind = ${safeJsonStringify(kind)};
  var raw = ${safeJsonStringify(source)};
  var macros = ${safeJsonStringify(MARKDOWN_KATEX_OPTIONS.macros)};
  var el = document.getElementById("math");

  function esc(s){
    return s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
  }

  function renderInlineFormatting(text){
    var html = esc(text);
    html = html.replace(/\\[([^\\]]+)\\]\\((https?:\\/\\/[^\\s)]+)\\)/g, '<a href="$2">$1</a>');
    html = html.replace(/\\*\\*([\\s\\S]+?)\\*\\*/g, "<strong>$1</strong>");
    html = html.replace(/(^|[^*])\\*([^*\\n]+?)\\*/g, "$1<em>$2</em>");
    html = html.replace(/~~([\\s\\S]+?)~~/g, "<del>$1</del>");
    html = html.replace(/\`([^\`\\n]+)\`/g, "<code>$1</code>");
    return html;
  }

  function reportHeight(rendered){
    if(!window.ReactNativeWebView) return;
    var target = el || document.getElementById("wrap");
    var rawH = target ? Math.max(target.scrollHeight, target.getBoundingClientRect().height) : 0;
    var pad = kind === "inline-math" ? 6 : 16;
    var minH = kind === "inline-math" ? 24 : 44;
    var h = Math.max(minH, Math.min(1200, Math.ceil(rawH) + pad));
    if (Math.abs(h - lastReportedH) < 2 && !rendered) return;
    lastReportedH = h;
    window.ReactNativeWebView.postMessage(JSON.stringify({height:h, rendered:!!rendered}));
  }

  var lastReportedH = 0;
  var katexRetries = 0;

  function renderWhenReady(){
    if(typeof katex === "undefined"){
      if (katexRetries < 8) {
        katexRetries += 1;
        setTimeout(renderWhenReady, 180);
        return;
      }
      el.innerHTML = kind === "inline-math" ? renderInlineFormatting(raw.replace(/\\^°/g, "°")) : esc(raw);
      reportHeight(false);
      return;
    }
    var renderSucceeded = false;
    try {
      if(kind === "inline-math"){
        var mathHtml = [];
        var mathPattern = /(\\$\\$[\\s\\S]*?\\$\\$|\\\\\\[[\\s\\S]*?\\\\\\]|\\\\\\([\\s\\S]*?\\\\\\)|\\$(?!\\d+(?:\\.\\d+)?(?:\\s|$))[^$\\n]+?\\$|\\\\(?:d?frac|tfrac)\\{[^{}]+\\}\\{[^{}]+\\}|\\\\sqrt(?:\\[[^\\]]+\\])?\\{[^{}]+\\})/g;
        var tokenized = raw.replace(mathPattern, function(match){
          var isDisplay =
            (match.startsWith("$$") && match.endsWith("$$") && match.length > 4) ||
            (match.startsWith("\\\\[") && match.endsWith("\\\\]") && match.length > 4);
          var tex = isDisplay
            ? match.slice(2, -2).trim()
            : match.startsWith("\\\\(") && match.endsWith("\\\\)")
              ? match.slice(2, -2).trim()
              : match.startsWith("$") && match.endsWith("$")
                ? match.slice(1, -1).trim()
                : match.trim();
          var rendered = katex.renderToString(tex, {
            displayMode: isDisplay, throwOnError: false, strict: false, trust: false, macros: macros
          });
          var token = "@@KMATH_" + mathHtml.length + "@@";
          mathHtml.push(rendered);
          return token;
        });
        var formatted = renderInlineFormatting(tokenized);
        formatted = formatted.replace(/@@KMATH_(\\d+)@@/g, function(_, idx){
          return mathHtml[Number(idx)] || "";
        });
        el.innerHTML = formatted;
        // Keep long inline equations intact. Move them to their own row when
        // they would crowd the remaining text line; the outer wrapper scrolls horizontally.
        var wrapW = Math.max(120, (document.getElementById("wrap") || el).clientWidth - 6);
        var inlineNodes = el.querySelectorAll(".katex");
        for (var ki = 0; ki < inlineNodes.length; ki++) {
          var kn = inlineNodes[ki];
          if (kn.closest(".katex-display")) continue;
          var kr = kn.getBoundingClientRect();
          if (kr.width > wrapW * 0.92) {
            kn.style.display = "block";
            kn.style.width = "max-content";
            kn.style.maxWidth = "none";
            kn.style.margin = "4px 0";
            kn.style.textAlign = "left";
          }
        }
      } else {
        katex.render(raw, el, {
          displayMode: true,
          throwOnError: false,
          strict: false,
          trust: false,
          macros: macros
        });
        var vw = window.innerWidth - 8;
        var sw = el.scrollWidth;
        if (sw > vw && vw > 0) {
          var scale = Math.max(0.52, vw / sw);
          el.style.transformOrigin = "left center";
          el.style.transform = "scale(" + scale.toFixed(3) + ")";
          el.style.justifyContent = "flex-start";
        }
      }
      renderSucceeded = true;
    } catch (e) {
      el.textContent = raw;
    }
    reportHeight(renderSucceeded);
    setTimeout(function(){ reportHeight(renderSucceeded); }, 120);
    setTimeout(function(){ reportHeight(renderSucceeded); }, 400);
    if(document.fonts && document.fonts.ready){
      document.fonts.ready.then(function(){ reportHeight(renderSucceeded); }).catch(function(){});
    }
  }

  if(document.readyState === "complete"){
    renderWhenReady();
  } else {
    window.addEventListener("load", renderWhenReady);
  }
})();
</script></body></html>`;
}

const DEFAULT_TITLES: Record<DiagramKind, string> = {
  math: "",
  "inline-math": "",
  mermaid: "Diagram",
  svg: "Illustration",
  smiles: "Molecular Structure",
  graph: "Function Graph",
  html: "Interactive Preview",
};

export function DiagramWebCard({
  kind,
  source,
  title,
  fallbackText,
  fallbackNode,
}: DiagramWebCardProps) {
  const { colors, isDark } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const isBareMath = kind === "math" || kind === "inline-math";
  const [height, setHeight] = useState(() => estimateSvgHeight(source, kind));
  const [renderFailed, setRenderFailed] = useState(false);
  const [renderReady, setRenderReady] = useState(false);

  const sanitizedSvgXml = useMemo(() => {
    if (kind !== "svg") return "";
    return adaptSvgToTheme(ensureSvgXmlns(sanitizeSvg(source), colors.text), colors, isDark);
  }, [kind, source, colors, isDark]);

  const nativeGraph = useMemo(() => {
    if (kind !== "graph") return null;
    const result = renderFunctionGraphSvg(source, {
      gridColor: isDark ? "rgba(255,255,255,0.14)" : "rgba(0,0,0,0.08)",
      axisColor: colors.textMuted,
      labelColor: colors.text,
    });
    return {
      xml: ensureSvgXmlns(result.svg),
      legend: result.legend,
    };
  }, [kind, source, isDark, colors.textMuted, colors.text]);

  useEffect(() => {
    setRenderFailed(false);
    setRenderReady(false);
    setHeight(estimateSvgHeight(source, kind));
  }, [kind, source]);

  const handleMessage = (event: WebViewMessageEvent) => {
    try {
      const data = JSON.parse(event.nativeEvent.data) as { height?: number; rendered?: boolean };
      if (typeof data.height === "number" && data.height >= 20 && data.height <= 1200) {
        const next = Math.ceil(data.height);
        setHeight((prev) => (Math.abs(prev - next) >= 2 ? next : prev));
      }
      if (data.rendered === true) setRenderReady(true);
    } catch {
      // ignore non-JSON messages
    }
  };

  if (Platform.OS === "web") {
    return (
      <View style={isBareMath ? styles.bareMathFallback : styles.fallback}>
        {!isBareMath ? (
          <Text style={styles.fallbackLabel}>{title || DEFAULT_TITLES[kind]}</Text>
        ) : null}
        <ScrollView horizontal showsHorizontalScrollIndicator={false}>
          <Text selectable style={styles.fallbackCode}>
            {kind === "mermaid" ? prepareMermaidSource(source) : escapeDiagramHtml(source)}
          </Text>
        </ScrollView>
      </View>
    );
  }

  // Render sanitized SVG natively with react-native-svg when supported;
  // route marker/gradient/foreignObject SVGs to a sandboxed WebView for Android parity.
  if (kind === "svg") {
    if (!sanitizedSvgXml) {
      return (
        <View style={styles.fallback}>
          <Text style={styles.fallbackLabel}>{title || "Illustration"}</Text>
          <Text style={styles.fallbackNote}>
            This diagram could not be displayed safely on this device.
          </Text>
        </View>
      );
    }
    const svgHeight = estimateSvgHeight(sanitizedSvgXml, "svg");
    const webViewFallback = (
      <View style={styles.bareMathWrap}>
        <WebView
          key={`svg-${isDark ? "dark" : "light"}`}
          originWhitelist={["about:blank", "data:*", "*"]}
          source={{ html: buildHtml("svg", source, colors, isDark), baseUrl: "" }}
          style={{ height, width: "100%", backgroundColor: "transparent" }}
          scrollEnabled={false}
          nestedScrollEnabled={false}
          onMessage={handleMessage}
          javaScriptEnabled
          domStorageEnabled={false}
          mixedContentMode="never"
          setSupportMultipleWindows={false}
          allowFileAccess={false}
          allowFileAccessFromFileURLs={false}
          allowUniversalAccessFromFileURLs={false}
        />
      </View>
    );
    if (needsWebViewForSvg(sanitizedSvgXml)) {
      return webViewFallback;
    }
    const nativeXml = prepareSvgForNativeXml(sanitizedSvgXml);
    return (
      <View style={styles.nativeSvgWrap}>
        <SvgErrorBoundary fallback={webViewFallback}>
          <SvgXml xml={nativeXml} width="100%" height={svgHeight} />
        </SvgErrorBoundary>
      </View>
    );
  }

  // Render generated function graphs natively with react-native-svg + native legend.
  if (kind === "graph" && nativeGraph?.xml) {
    return (
      <View style={styles.nativeSvgWrap}>
        <SvgErrorBoundary
          fallback={
            <View style={styles.fallback}>
              <Text style={styles.fallbackLabel}>{title || "Function Graph"}</Text>
              <Text selectable style={styles.fallbackCode}>
                {source}
              </Text>
            </View>
          }
        >
          <SvgXml xml={nativeGraph.xml} width="100%" height={248} />
        </SvgErrorBoundary>
        {nativeGraph.legend.length > 0 ? (
          <View style={styles.graphLegend}>
            {nativeGraph.legend.map((item, idx) => (
              <View key={`${item.label}-${idx}`} style={styles.graphLegendItem}>
                <View style={[styles.graphLegendDot, { backgroundColor: item.color }]} />
                <Text style={styles.graphLegendText}>{item.label}</Text>
              </View>
            ))}
          </View>
        ) : null}
      </View>
    );
  }

  return (
    <View style={styles.bareMathWrap}>
      {isBareMath && !renderReady ? (
        fallbackNode ? (
          <View style={styles.mathFallbackWrap}>{fallbackNode}</View>
        ) : (
          <Text selectable style={styles.mathFallback}>
            {fallbackText || source}
          </Text>
        )
      ) : null}
      {renderFailed ? (
        isBareMath ? null : (
          <View style={styles.bareMathFallback}>
            <Text selectable style={styles.fallbackCode}>
              {source}
            </Text>
          </View>
        )
      ) : (
        <WebView
          key={`${kind}-${isDark ? "dark" : "light"}`}
          originWhitelist={["about:blank", "data:*"]}
          onShouldStartLoadWithRequest={(request) =>
            request.url === "about:blank" || request.url.startsWith("data:text/html")
          }
          source={{ html: buildHtml(kind, source, colors, isDark) }}
          style={{
            height,
            width: "100%",
            position: isBareMath && !renderReady ? "absolute" : "relative",
            top: isBareMath && !renderReady ? 0 : undefined,
            left: isBareMath && !renderReady ? 0 : undefined,
            backgroundColor: "transparent",
            opacity: isBareMath && !renderReady ? 0 : 0.99,
          }}
          pointerEvents={isBareMath && !renderReady ? "none" : "auto"}
          scrollEnabled={!isBareMath}
          nestedScrollEnabled
          onMessage={handleMessage}
          onError={() => {
            setRenderReady(false);
            setRenderFailed(true);
          }}
          onHttpError={() => {
            setRenderReady(false);
            setRenderFailed(true);
          }}
          javaScriptEnabled={kind !== "html"}
          javaScriptCanOpenWindowsAutomatically={false}
          domStorageEnabled={false}
          mixedContentMode="never"
          setSupportMultipleWindows={false}
          allowFileAccess={false}
          allowFileAccessFromFileURLs={false}
          allowUniversalAccessFromFileURLs={false}
        />
      )}
    </View>
  );
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    bareMathWrap: {
      backgroundColor: "transparent",
      borderWidth: 0,
      width: "100%",
      minWidth: 0,
    },
    bareMathFallback: {
      backgroundColor: "transparent",
      paddingVertical: 2,
      width: "100%",
    },
    wrap: {
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 10,
      overflow: "hidden",
      backgroundColor: colors.surface,
      marginVertical: 4,
      width: "100%",
      minWidth: 0,
    },
    bar: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
      paddingHorizontal: 10,
      paddingVertical: 5,
      backgroundColor: colors.surfaceMuted,
      borderBottomWidth: 1,
      borderBottomColor: colors.border,
    },
    barTitle: {
      fontSize: 11,
      fontWeight: "700",
      color: colors.textSecondary,
    },
    resizeLink: { fontSize: 11, fontWeight: "700", color: colors.primary },
    fallback: {
      backgroundColor: colors.surfaceMuted,
      borderRadius: 10,
      padding: 10,
      marginVertical: 4,
      width: "100%",
    },
    fallbackLabel: {
      fontSize: 11,
      fontWeight: "700",
      color: colors.textMuted,
    },
    fallbackCode: {
      fontFamily: "monospace",
      fontSize: 13.5,
      color: colors.text,
      marginTop: 4,
    },
    nativeSvgWrap: {
      width: "100%",
      paddingVertical: 6,
      backgroundColor: "transparent",
      alignItems: "center",
    },
    graphLegend: {
      flexDirection: "row",
      flexWrap: "wrap",
      gap: 10,
      marginTop: 6,
      alignSelf: "flex-start",
    },
    graphLegendItem: {
      flexDirection: "row",
      alignItems: "center",
      gap: 5,
    },
    graphLegendDot: {
      width: 9,
      height: 9,
      borderRadius: 999,
    },
    graphLegendText: {
      fontSize: 12,
      color: colors.text,
    },
    fallbackNote: {
      fontSize: 13,
      color: colors.textMuted,
      marginTop: 4,
    },
    mathFallbackWrap: {
      width: "100%",
      paddingVertical: 2,
    },
    mathFallback: {
      color: colors.text,
      fontSize: 15,
      lineHeight: 25,
      paddingVertical: 3,
      width: "100%",
    },
  });
