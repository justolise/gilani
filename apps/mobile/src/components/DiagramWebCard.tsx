import React, { useEffect, useMemo, useState } from "react";
import { Platform, ScrollView, StyleSheet, Text, View } from "react-native";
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
    const safeSvg = sanitizeSvg(source);
    return `<!DOCTYPE html>
<html><head><meta http-equiv="Content-Security-Policy" content="${WEBVIEW_CSP}">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<style>body{margin:0;padding:8px 0;background:transparent;color:${colors.text};display:flex;justify-content:center;align-items:center;}svg{max-width:100%;height:auto;}</style>
</head><body>${safeSvg}
<script>
setTimeout(function(){
  if(window.ReactNativeWebView){
    var h = Math.max(120, Math.min(480, document.body.scrollHeight + 8));
    window.ReactNativeWebView.postMessage(JSON.stringify({height:h}));
  }
}, 100);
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
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<script src="https://cdn.jsdelivr.net/npm/smiles-drawer@2.1.7/dist/smiles-drawer.min.js"></script>
<style>
  body{margin:0;padding:8px 0;background:transparent;color:${colors.text};display:flex;flex-direction:column;align-items:center;justify-content:center;font-family:sans-serif;}
  canvas{max-width:100%;height:auto;}
  .err{font-family:monospace;font-size:12px;color:${colors.textMuted};}
</style>
</head><body>
<canvas id="mol" width="340" height="220"></canvas>
<div id="err" class="err"></div>
<script>
(function(){
  function drawMol(){
    try {
      var drawer = new SmilesDrawer.Drawer({width:340,height:220,bondThickness:1.5});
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
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.3/dist/mermaid.min.js"></script>
<style>
  body{margin:0;padding:8px 0;background:transparent;color:${colors.text};font-family:-apple-system,BlinkMacSystemFont,sans-serif;}
  #out{display:flex;justify-content:center;overflow-x:auto;}
  #out svg{max-width:100%;height:auto;}
  .err{font-size:12px;color:${colors.textMuted};background:${colors.surfaceMuted};padding:10px;border-radius:8px;white-space:pre-wrap;font-family:monospace;}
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
  #wrap{padding:${kind === "inline-math" ? "2px 0" : "6px 0"};width:100%;overflow-x:auto;}
  #math{${
    kind === "inline-math"
      ? "font-size:16px;line-height:1.55;word-wrap:break-word;"
      : "font-size:16px;display:flex;justify-content:center;align-items:center;min-width:100%;"
  }}
  .katex-display{margin:0.25em 0 !important;overflow-x:auto;overflow-y:hidden;padding:2px 0;}
  .katex{font-size:1.05em;}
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
    html = html.replace(/\\*\\*([\\s\\S]+?)\\*\\*/g, "<strong>$1</strong>");
    html = html.replace(/(^|[^*])\\*([^*\n]+?)\\*/g, "$1<em>$2</em>");
    html = html.replace(/~~([\\s\\S]+?)~~/g, "<del>$1</del>");
    html = html.replace(/\`([^\`\n]+)\`/g, "<code>$1</code>");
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

  function renderWhenReady(){
    if(typeof katex === "undefined"){
      el.textContent = raw;
      reportHeight(false);
      return;
    }
    var renderSucceeded = false;
    try {
      if(kind === "inline-math"){
        var mathHtml = [];
        var tokenized = raw.replace(/(\\$\\$[\\s\\S]*?\\$\\$|\\$(?!\\d+(?:\\.\\d+)?(?:\\s|$))[^$\\n]+?\\$)/g, function(match){
          var isDisplay = match.startsWith("$$") && match.endsWith("$$") && match.length > 4;
          var tex = isDisplay ? match.slice(2, -2).trim() : match.slice(1, -1).trim();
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

export function DiagramWebCard({ kind, source, title, fallbackText }: DiagramWebCardProps) {
  const { colors, isDark } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const isBareMath = kind === "math" || kind === "inline-math";
  const [height, setHeight] = useState(() => estimateSvgHeight(source, kind));
  const [renderFailed, setRenderFailed] = useState(false);
  const [renderReady, setRenderReady] = useState(false);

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

  return (
    <View style={styles.bareMathWrap}>
      {isBareMath && !renderReady ? (
        <Text selectable style={styles.mathFallback}>
          {fallbackText || source}
        </Text>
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
          javaScriptEnabled={kind !== "svg" && kind !== "html" && kind !== "graph"}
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
    mathFallback: {
      color: colors.text,
      fontSize: 15,
      lineHeight: 25,
      paddingVertical: 3,
      width: "100%",
    },
  });
