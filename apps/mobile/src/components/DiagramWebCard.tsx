import React, { useMemo, useState } from "react";
import { Platform, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { WebView, WebViewMessageEvent } from "react-native-webview";
import { sanitizeMermaidLabels } from "../lib/markdown/latexPreprocessor";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

export type DiagramKind = "math" | "mermaid" | "svg" | "smiles" | "graph" | "html";

interface DiagramWebCardProps {
  kind: DiagramKind;
  source: string;
  title?: string;
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/**
 * Strip dangerous tags, event handlers, and javascript: URIs from AI-generated SVG
 * before rendering inside WebView.
 */
// eslint-disable-next-line react-refresh/only-export-components
export function sanitizeSvg(raw: string): string {
  return raw
    .replace(/<script[\s\S]*?<\/script>/gi, "")
    .replace(/<foreignObject[\s\S]*?<\/foreignObject>/gi, "")
    .replace(/<(iframe|object|embed|link|meta|base)[^>]*>[\s\S]*?<\/\1>/gi, "")
    .replace(/<(iframe|object|embed|link|meta|base)[^>]*\/?>/gi, "")
    .replace(/\son[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi, "")
    .replace(/(href|xlink:href|src)\s*=\s*["']\s*javascript:[^"']*["']/gi, "");
}

function prepareMermaidSource(raw: string): string {
  return sanitizeMermaidLabels(
    raw
      .replace(/\$\\longrightarrow\$/g, "-->")
      .replace(/\$\\rightarrow\$/g, "-->")
      .replace(/\$\\to\$/g, "-->")
      .replace(/\$\\leftarrow\$/g, "<--")
      .replace(/\$\\leftrightarrow\$/g, "<-->"),
  );
}

function buildHtml(
  kind: DiagramKind,
  source: string,
  colors: ThemeColors,
  isDark: boolean,
): string {
  if (kind === "svg") {
    const safeSvg = sanitizeSvg(source);
    return `<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1.0">
<style>body{margin:0;padding:10px;background:${colors.surface};color:${colors.text};display:flex;justify-content:center;align-items:center;}svg{max-width:100%;height:auto;}</style>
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
    const safeHtml = source
      .replace(/<script[\s\S]*?<\/script>/gi, "")
      .replace(/\son[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi, "");
    return `<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1.0">
<style>body{margin:0;padding:12px;background:${colors.surface};color:${colors.text};font-family:-apple-system,BlinkMacSystemFont,sans-serif;font-size:14px;line-height:1.5;}</style>
</head><body>${safeHtml}
<script>
setTimeout(function(){
  if(window.ReactNativeWebView){
    var h = Math.max(140, Math.min(520, document.body.scrollHeight + 12));
    window.ReactNativeWebView.postMessage(JSON.stringify({height:h}));
  }
}, 120);
</script>
</body></html>`;
  }

  if (kind === "smiles") {
    const cleanSmiles = source.trim().split(/\s+/)[0] || "";
    return `<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1.0">
<script src="https://cdn.jsdelivr.net/npm/smiles-drawer@2.1.7/dist/smiles-drawer.min.js"></script>
<style>
  body{margin:0;padding:10px;background:${colors.surface};color:${colors.text};display:flex;flex-direction:column;align-items:center;justify-content:center;font-family:sans-serif;}
  canvas{max-width:100%;height:auto;}
  .err{font-family:monospace;font-size:12px;color:${colors.textMuted};}
</style>
</head><body>
<canvas id="mol" width="340" height="220"></canvas>
<div id="err" class="err"></div>
<script>
(function(){
  try {
    var drawer = new SmilesDrawer.Drawer({width:340,height:220,bondThickness:1.5});
    SmilesDrawer.parse(${JSON.stringify(cleanSmiles)}, function(tree){
      drawer.draw(tree, "mol", ${isDark ? '"dark"' : '"light"'}, false);
    }, function(){
      document.getElementById("err").textContent = ${JSON.stringify(cleanSmiles)};
    });
  } catch(e) {
    document.getElementById("err").textContent = ${JSON.stringify(cleanSmiles)};
  }
  setTimeout(function(){
    if(window.ReactNativeWebView){
      window.ReactNativeWebView.postMessage(JSON.stringify({height:244}));
    }
  }, 150);
})();
</script></body></html>`;
  }

  if (kind === "graph") {
    return `<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1.0">
<style>
  body{margin:0;padding:10px;background:${colors.surface};color:${colors.text};font-family:-apple-system,BlinkMacSystemFont,sans-serif;}
  svg{width:100%;height:auto;display:block;}
  .legend{display:flex;flex-wrap:wrap;gap:10px;margin-top:6px;font-size:12px;}
  .dot{display:inline-block;width:9px;height:9px;border-radius:99px;margin-right:4px;}
</style>
</head><body>
<div id="plot"></div>
<div id="legend" class="legend"></div>
<script>
(function(){
  var raw = ${JSON.stringify(source)};
  var spec;
  try { spec = JSON.parse(raw); } catch(e) { spec = { functions: [{ expr: raw.trim() }] }; }
  if (spec && !spec.functions && Array.isArray(spec.data)) {
    spec.functions = spec.data.map(function(d){ return { expr: d.expr || d.fn, color: d.color, label: d.label }; });
  }
  if (spec && !spec.functions && spec.expr) spec.functions = [{ expr: spec.expr }];
  var fns = (spec && spec.functions) || [];
  var xMin = (spec && spec.xAxis && spec.xAxis.domain ? spec.xAxis.domain[0] : spec.xMin) ?? -10;
  var xMax = (spec && spec.xAxis && spec.xAxis.domain ? spec.xAxis.domain[1] : spec.xMax) ?? 10;
  var yMin = (spec && spec.yAxis && spec.yAxis.domain ? spec.yAxis.domain[0] : spec.yMin) ?? -10;
  var yMax = (spec && spec.yAxis && spec.yAxis.domain ? spec.yAxis.domain[1] : spec.yMax) ?? 10;
  var W = 340, H = 240, pad = 28;
  var palette = ["#b04203","#2563eb","#059669","#7c3aed","#db2777"];
  function compile(expr){
    if(!expr) return null;
    var s = String(expr)
      .replace(/\\^/g, "**")
      .replace(/\\b(sin|cos|tan|sqrt|abs|log|exp|pow|floor|ceil|round|min|max)\\b/g, "Math.$1")
      .replace(/\\bpi\\b/gi, "Math.PI")
      .replace(/\\be\\b/g, "Math.E")
      .replace(/(\\d)(x)/gi, "$1*$2");
    if(/[^0-9xX+\\-*/().,\\sMathPIEpowsqrcntalgebfdu_]/.test(s)) return null;
    try { return new Function("x", "return (" + s + ");"); } catch(e) { return null; }
  }
  function sx(x){ return pad + ((x - xMin)/(xMax - xMin))*(W - 2*pad); }
  function sy(y){ return H - pad - ((y - yMin)/(yMax - yMin))*(H - 2*pad); }
  var svg = '<svg viewBox="0 0 '+W+' '+H+'">';
  svg += '<rect x="'+pad+'" y="'+pad+'" width="'+(W-2*pad)+'" height="'+(H-2*pad)+'" fill="none" stroke="${colors.border}" />';
  if (xMin <= 0 && xMax >= 0) {
    var x0 = sx(0);
    svg += '<line x1="'+x0+'" y1="'+pad+'" x2="'+x0+'" y2="'+(H-pad)+'" stroke="${colors.textMuted}" stroke-width="1.2"/>';
  }
  if (yMin <= 0 && yMax >= 0) {
    var y0 = sy(0);
    svg += '<line x1="'+pad+'" y1="'+y0+'" x2="'+(W-pad)+'" y2="'+y0+'" stroke="${colors.textMuted}" stroke-width="1.2"/>';
  }
  var legHtml = "";
  fns.forEach(function(item, idx){
    var fn = compile(item.expr);
    var col = item.color || palette[idx % palette.length];
    legHtml += '<span><span class="dot" style="background:'+col+'"></span>' + (item.label || item.expr) + '</span>';
    if(!fn) return;
    var d = "";
    var penDown = false;
    var steps = 160;
    for(var i=0;i<=steps;i++){
      var x = xMin + (i/steps)*(xMax - xMin);
      var y;
      try { y = fn(x); } catch(e) { y = NaN; }
      if(typeof y === "number" && isFinite(y) && y >= yMin - 5 && y <= yMax + 5){
        var px = sx(x).toFixed(1), py = sy(y).toFixed(1);
        d += (penDown ? " L " : " M ") + px + " " + py;
        penDown = true;
      } else { penDown = false; }
    }
    if(d) svg += '<path d="'+d+'" fill="none" stroke="'+col+'" stroke-width="2.2"/>';
  });
  svg += '</svg>';
  document.getElementById("plot").innerHTML = svg;
  document.getElementById("legend").innerHTML = legHtml;
  setTimeout(function(){
    if(window.ReactNativeWebView){
      var h = Math.max(220, Math.min(360, document.body.scrollHeight + 12));
      window.ReactNativeWebView.postMessage(JSON.stringify({height:h}));
    }
  }, 80);
})();
</script></body></html>`;
  }

  if (kind === "mermaid") {
    const clean = prepareMermaidSource(source);
    return `<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1.0">
<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
<style>
  body{margin:0;padding:12px;background:${colors.surface};color:${colors.text};font-family:-apple-system,BlinkMacSystemFont,sans-serif;}
  #out{display:flex;justify-content:center;overflow-x:auto;}
  #out svg{max-width:100%;height:auto;}
  .err{font-size:12px;color:${colors.textMuted};background:${colors.surfaceMuted};padding:10px;border-radius:8px;white-space:pre-wrap;font-family:monospace;}
</style>
</head><body>
<div id="out"></div>
<script>
(async function(){
  try {
    mermaid.initialize({startOnLoad:false,suppressErrorRendering:true,securityLevel:"strict",theme:${isDark ? '"dark"' : '"neutral"'}});
    var res = await mermaid.render("mmd_diag", ${JSON.stringify(clean)});
    document.getElementById("out").innerHTML = res.svg;
    setTimeout(function(){
      if(window.ReactNativeWebView){
        var h = Math.max(160, Math.min(520, document.body.scrollHeight + 12));
        window.ReactNativeWebView.postMessage(JSON.stringify({height:h}));
      }
    }, 80);
  } catch (e) {
    document.getElementById("out").innerHTML = '<div class="err">' + ${JSON.stringify(clean)}.replace(/</g,"&lt;") + '</div>';
    if(window.ReactNativeWebView){
      window.ReactNativeWebView.postMessage(JSON.stringify({height:160, error:true}));
    }
  }
})();
</script>
</body></html>`;
  }

  return `<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1.0">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
<script src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/katex@0.16.11/contrib/mhchem.min.js"></script>
<style>
  *{box-sizing:border-box;}
  html,body{margin:0;padding:0;background:${colors.surfaceMuted};color:${colors.text};width:100%;overflow-x:auto;}
  #wrap{padding:10px 12px;display:flex;justify-content:center;align-items:center;min-height:48px;width:100%;}
  #math{font-size:16px;transform-origin:center center;max-width:100%;}
  .katex-display{margin:0 !important;}
</style>
</head><body><div id="wrap"><div id="math"></div></div>
<script>
(function(){
  var el = document.getElementById("math");
  try {
    katex.render(${JSON.stringify(source)}, el, {
      displayMode: true,
      throwOnError: false,
      strict: false,
      trust: false,
      macros: {
        "\\\\vec": "\\\\overrightarrow{#1}",
        "\\\\unit": "\\\\mathrm{#1}",
        "\\\\degree": "^\\\\circ",
        "\\\\mol": "\\\\mathrm{mol}",
        "\\\\diff": "\\\\mathrm{d}",
        "\\\\pdiff": "\\\\partial",
        "\\\\N": "\\\\mathbb{N}",
        "\\\\Z": "\\\\mathbb{Z}",
        "\\\\Q": "\\\\mathbb{Q}",
        "\\\\R": "\\\\mathbb{R}",
        "\\\\C": "\\\\mathbb{C}"
      }
    });
    // Fit long chemical/math equations cleanly on mobile screens
    var vw = window.innerWidth - 24;
    var sw = el.scrollWidth;
    if (sw > vw && vw > 0) {
      var scale = Math.max(0.72, vw / sw);
      el.style.transform = "scale(" + scale.toFixed(3) + ")";
      if (sw * scale > vw) {
        document.getElementById("wrap").style.justifyContent = "flex-start";
      }
    }
  } catch (e) {
    el.textContent = ${JSON.stringify(source)};
  }
  setTimeout(function(){
    if(window.ReactNativeWebView){
      var h = Math.max(54, Math.min(340, document.getElementById("wrap").scrollHeight + 4));
      window.ReactNativeWebView.postMessage(JSON.stringify({height:h}));
    }
  }, 60);
})();
</script></body></html>`;
}

const DEFAULT_TITLES: Record<DiagramKind, string> = {
  math: "Formula / Equation",
  mermaid: "Diagram",
  svg: "Illustration",
  smiles: "Molecular Structure",
  graph: "Function Graph",
  html: "Interactive Preview",
};

export function DiagramWebCard({ kind, source, title }: DiagramWebCardProps) {
  const { colors, isDark } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const [height, setHeight] = useState(kind === "math" ? 68 : 240);

  const handleMessage = (event: WebViewMessageEvent) => {
    try {
      const data = JSON.parse(event.nativeEvent.data) as { height?: number };
      if (typeof data.height === "number" && data.height > 30) {
        setHeight(Math.ceil(data.height));
      }
    } catch {
      // ignore non-JSON messages
    }
  };

  if (Platform.OS === "web") {
    return (
      <View style={styles.fallback}>
        <Text style={styles.fallbackLabel}>{title || DEFAULT_TITLES[kind]}</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false}>
          <Text selectable style={styles.fallbackCode}>
            {kind === "mermaid" ? prepareMermaidSource(source) : escapeHtml(source)}
          </Text>
        </ScrollView>
      </View>
    );
  }

  return (
    <View style={styles.wrap}>
      <View style={styles.bar}>
        <Text style={styles.barTitle}>{title || DEFAULT_TITLES[kind]}</Text>
        {kind !== "math" && (
          <Pressable onPress={() => setHeight((h) => (h < 320 ? 380 : 240))}>
            <Text style={styles.resizeLink}>{height < 320 ? "Expand" : "Compact"}</Text>
          </Pressable>
        )}
      </View>
      <WebView
        originWhitelist={["*"]}
        source={{ html: buildHtml(kind, source, colors, isDark) }}
        style={{ height, backgroundColor: "transparent" }}
        scrollEnabled
        nestedScrollEnabled
        onMessage={handleMessage}
        javaScriptEnabled
      />
    </View>
  );
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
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
  });
