import React, { useEffect, useMemo, useState } from "react";
import { Platform, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { WebView, WebViewMessageEvent } from "react-native-webview";
import { sanitizeMermaidLabels } from "../lib/markdown/latexPreprocessor";
import { MARKDOWN_KATEX_OPTIONS } from "@gilaniai/markdown-core";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

export type DiagramKind = "math" | "inline-math" | "mermaid" | "svg" | "smiles" | "graph" | "html";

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

function safeJsonStringify(value: unknown): string {
  return JSON.stringify(value).replace(/</g, "\\u003c");
}

const SVG_TAGS = new Set([
  "svg",
  "g",
  "path",
  "rect",
  "circle",
  "ellipse",
  "line",
  "polyline",
  "polygon",
  "text",
  "tspan",
  "defs",
  "lineargradient",
  "radialgradient",
  "stop",
  "marker",
  "clippath",
  "mask",
  "title",
  "desc",
]);
const SVG_ATTRIBUTES = new Set([
  "xmlns",
  "viewbox",
  "width",
  "height",
  "x",
  "y",
  "x1",
  "x2",
  "y1",
  "y2",
  "cx",
  "cy",
  "r",
  "rx",
  "ry",
  "d",
  "points",
  "fill",
  "fill-rule",
  "stroke",
  "stroke-width",
  "stroke-linecap",
  "stroke-linejoin",
  "stroke-dasharray",
  "stroke-dashoffset",
  "opacity",
  "fill-opacity",
  "stroke-opacity",
  "transform",
  "font-size",
  "font-family",
  "font-weight",
  "text-anchor",
  "dominant-baseline",
  "offset",
  "stop-color",
  "stop-opacity",
  "gradientunits",
  "gradienttransform",
  "markerwidth",
  "markerheight",
  "refx",
  "refy",
  "orient",
  "marker-start",
  "marker-mid",
  "marker-end",
  "clip-path",
  "mask",
  "id",
  "role",
  "aria-label",
]);

/** Allowlist-only SVG sanitizer. Scripts, event handlers, styles and all URLs are discarded. */
function sanitizeSvg(raw: string): string {
  if (raw.length > 100_000 || /<!|<\?/i.test(raw)) return "";
  return raw
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/<\/?([a-zA-Z][\w:-]*)\b([^>]*)>/g, (tag, rawName: string, rawAttrs: string) => {
      const name = rawName.toLowerCase();
      if (!SVG_TAGS.has(name)) return "";
      if (tag.startsWith("</")) return `</${name}>`;
      const attributes: string[] = [];
      const pattern = /([:\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/g;
      let match: RegExpExecArray | null;
      while ((match = pattern.exec(rawAttrs)) !== null) {
        const key = match[1].toLowerCase();
        if (!SVG_ATTRIBUTES.has(key)) continue;
        const value = match[2] ?? match[3] ?? match[4] ?? "";
        if (/^(?:href|xlink:href|src|style|on[a-z]+)$/i.test(key)) continue;
        if (key === "id" && !/^[a-zA-Z0-9_.:-]{1,80}$/.test(value)) continue;
        if (key === "fill" || key === "stroke" || key === "stop-color") {
          if (
            !/^(?:none|currentColor|transparent|#[0-9a-f]{3,8}|[a-z]{1,24}|url\(#[a-zA-Z0-9_.:-]+\))$/i.test(
              value,
            )
          )
            continue;
        } else if (key === "d" || key === "points" || key === "transform") {
          if (!/^[a-zA-Z0-9.,()\s+\-]*$/.test(value)) continue;
        } else if (key !== "aria-label" && key !== "role" && key !== "font-family") {
          if (!/^[a-zA-Z0-9.,%#()\s+\-]*$/.test(value)) continue;
        }
        attributes.push(`${key}="${escapeHtml(value)}"`);
      }
      const suffix = /\/\s*>$/.test(tag) ? " />" : ">";
      return `<${name}${attributes.length ? " " + attributes.join(" ") : ""}${suffix}`;
    });
}

const HTML_TAGS = new Set([
  "div",
  "span",
  "p",
  "br",
  "strong",
  "b",
  "em",
  "i",
  "u",
  "s",
  "ul",
  "ol",
  "li",
  "table",
  "thead",
  "tbody",
  "tr",
  "th",
  "td",
  "h1",
  "h2",
  "h3",
  "h4",
  "h5",
  "h6",
  "pre",
  "code",
  "blockquote",
  "hr",
  "small",
  "sub",
  "sup",
]);

/** Keep basic educational markup, but never allow links, scripts, styles or embedded content. */
function sanitizeHtml(raw: string): string {
  if (raw.length > 100_000 || /<!|<\?/i.test(raw)) return "";
  return raw
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(
      /<(script|style|iframe|object|embed|form|input|button|link|meta|base|svg|math)[^>]*>[\s\S]*?<\/\1\s*>/gi,
      "",
    )
    .replace(
      /<(script|style|iframe|object|embed|form|input|button|link|meta|base|svg|math)\b[^>]*\/?\s*>/gi,
      "",
    )
    .replace(/<\/?([a-zA-Z][\w:-]*)\b([^>]*)>/g, (tag, rawName: string, rawAttrs: string) => {
      const name = rawName.toLowerCase();
      if (!HTML_TAGS.has(name)) return "";
      if (tag.startsWith("</")) return `</${name}>`;
      const attributes: string[] = [];
      const pattern = /([:\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/g;
      let match: RegExpExecArray | null;
      while ((match = pattern.exec(rawAttrs)) !== null) {
        const key = match[1].toLowerCase();
        const value = match[2] ?? match[3] ?? match[4] ?? "";
        if ((key === "colspan" || key === "rowspan") && /^\d{1,2}$/.test(value)) {
          attributes.push(`${key}="${value}"`);
        } else if (key === "align" && /^(left|right|center)$/i.test(value)) {
          attributes.push(`align="${value.toLowerCase()}"`);
        } else if (key === "title") {
          attributes.push(`title="${escapeHtml(value)}"`);
        }
      }
      return `<${name}${attributes.length ? " " + attributes.join(" ") : ""}>`;
    });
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
    return `<!DOCTYPE html>
<html><head><meta http-equiv="Content-Security-Policy" content="${WEBVIEW_CSP}">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<style>
  body{margin:0;padding:8px 0;background:transparent;color:${colors.text};font-family:-apple-system,BlinkMacSystemFont,sans-serif;}
  svg{width:100%;height:auto;display:block;}
  .legend{display:flex;flex-wrap:wrap;gap:10px;margin-top:6px;font-size:12px;}
  .dot{display:inline-block;width:9px;height:9px;border-radius:99px;margin-right:4px;}
</style>
</head><body>
<div id="plot"></div>
<div id="legend" class="legend"></div>
<script>
(function(){
  var raw = ${safeJsonStringify(source)};
  var spec;
  try { spec = JSON.parse(raw); } catch(e) { spec = { functions: [{ expr: raw.trim() }] }; }
  if (spec && !Array.isArray(spec.functions) && Array.isArray(spec.data)) {
    spec.functions = spec.data.map(function(d){ return { expr: d.expr || d.fn, color: d.color, label: d.label }; });
  }
  if (spec && !spec.functions && spec.expr) spec.functions = [{ expr: spec.expr }];
  var fns = spec && Array.isArray(spec.functions) ? spec.functions.slice(0, 12) : [];
  var xMin = Number((spec && spec.xAxis && spec.xAxis.domain ? spec.xAxis.domain[0] : spec.xMin) ?? -10);
  var xMax = Number((spec && spec.xAxis && spec.xAxis.domain ? spec.xAxis.domain[1] : spec.xMax) ?? 10);
  var yMin = Number((spec && spec.yAxis && spec.yAxis.domain ? spec.yAxis.domain[0] : spec.yMin) ?? -10);
  var yMax = Number((spec && spec.yAxis && spec.yAxis.domain ? spec.yAxis.domain[1] : spec.yMax) ?? 10);
  if (!isFinite(xMin)) xMin = -10;
  if (!isFinite(xMax) || xMax <= xMin) xMax = xMin + 20;
  if (!isFinite(yMin)) yMin = -10;
  if (!isFinite(yMax) || yMax <= yMin) yMax = yMin + 20;
  var W = 340, H = 240, pad = 28;
  var palette = ["#b04203","#2563eb","#059669","#7c3aed","#db2777"];
  function compile(expr){
    if (!expr) return null;
    var normalized = String(expr).replace(/\\s+/g, "").replace(/(\\d)(x)/gi, "$1*$2");
    var tokens = normalized.match(/(?:\\d+(?:\\.\\d*)?|\\.\\d+|[a-zA-Z]+|[+\\-*/^(),])/g);
    if (!tokens || tokens.join("") !== normalized) return null;
    var position = 0;
    var functions = {
      sin: Math.sin, cos: Math.cos, tan: Math.tan, sqrt: Math.sqrt,
      abs: Math.abs, log: Math.log, exp: Math.exp, pow: Math.pow,
      floor: Math.floor, ceil: Math.ceil, round: Math.round,
      min: Math.min, max: Math.max
    };
    function parseExpression() {
      var left = parseTerm();
      while (tokens[position] === "+" || tokens[position] === "-") {
        let operator = tokens[position++];
        let right = parseTerm();
        let previous = left;
        left = operator === "+"
          ? function(x){ return previous(x) + right(x); }
          : function(x){ return previous(x) - right(x); };
      }
      return left;
    }
    function parseTerm() {
      var left = parseUnary();
      while (tokens[position] === "*" || tokens[position] === "/") {
        let operator = tokens[position++];
        let right = parseUnary();
        let previous = left;
        left = operator === "*"
          ? function(x){ return previous(x) * right(x); }
          : function(x){ return previous(x) / right(x); };
      }
      return left;
    }
    function parseUnary() {
      if (tokens[position] === "+") { position++; return parseUnary(); }
      if (tokens[position] === "-") {
        position++;
        var value = parseUnary();
        return function(x){ return -value(x); };
      }
      return parsePower();
    }
    function parsePower() {
      var left = parsePrimary();
      if (tokens[position] === "^") {
        position++;
        var right = parseUnary();
        var previous = left;
        left = function(x){ return Math.pow(previous(x), right(x)); };
      }
      return left;
    }
    function parsePrimary() {
      let token = tokens[position++];
      if (token === "(") {
        var nested = parseExpression();
        if (tokens[position++] !== ")") throw new Error("Missing closing parenthesis");
        return nested;
      }
      if (/^(?:\\d+(?:\\.\\d*)?|\\.\\d+)$/.test(token || "")) {
        var number = Number(token);
        return function(){ return number; };
      }
      if (token === "x" || token === "X") return function(x){ return x; };
      token = String(token || "").toLowerCase();
      if (token === "pi") return function(){ return Math.PI; };
      if (token === "e") return function(){ return Math.E; };
      if (Object.prototype.hasOwnProperty.call(functions, token) && tokens[position] === "(") {
        position++;
        let args = [];
        if (tokens[position] !== ")") {
          args.push(parseExpression());
          while (tokens[position] === ",") { position++; args.push(parseExpression()); }
        }
        if (tokens[position++] !== ")") throw new Error("Invalid function arguments");
        return function(x){ return functions[token].apply(null, args.map(function(fn){ return fn(x); })); };
      }
      throw new Error("Unsupported graph expression");
    }
    try {
      var result = parseExpression();
      if (position !== tokens.length) return null;
      return result;
    } catch (error) {
      return null;
    }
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
    var requestedColor = String(item.color || "");
    var col = /^#[0-9a-fA-F]{3,8}$/.test(requestedColor)
      ? requestedColor
      : palette[idx % palette.length];
    var label = String(item.label || item.expr || "").replace(/[&<>"']/g, function(ch){
      return {"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch];
    });
    legHtml += '<span><span class="dot" style="background:'+col+'"></span>' + label + '</span>';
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
    html = html.replace(/\\*\\*([^*]+)\\*\\*/g, "<strong>$1</strong>");
    html = html.replace(/(^|[^*])\\*([^*]+)\\*/g, "$1<em>$2</em>");
    html = html.replace(/\`([^\`]+)\`/g, "<code>$1</code>");
    return html;
  }

  function renderWhenReady(){
    if(typeof katex === "undefined"){
      el.textContent = raw;
      return;
    }
    try {
      if(kind === "inline-math"){
        var parts = raw.split(/(\\$\\$[\\s\\S]*?\\$\\$|\\$(?!\\s)[^$\\n]+?(?<!\\s)\\$)/g);
        var out = "";
        for(var i=0;i<parts.length;i++){
          var p = parts[i];
          if(!p) continue;
          if(p.startsWith("$$") && p.endsWith("$$") && p.length > 4){
            out += katex.renderToString(p.slice(2,-2).trim(), {
              displayMode: true, throwOnError: false, strict: false, trust: false, macros: macros
            });
          } else if(p.startsWith("$") && p.endsWith("$") && p.length > 2){
            out += katex.renderToString(p.slice(1,-1).trim(), {
              displayMode: false, throwOnError: false, strict: false, trust: false, macros: macros
            });
          } else {
            out += renderInlineFormatting(p);
          }
        }
        el.innerHTML = out;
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
          var scale = Math.max(0.68, vw / sw);
          el.style.transformOrigin = "left center";
          el.style.transform = "scale(" + scale.toFixed(3) + ")";
          el.style.justifyContent = "flex-start";
        }
      }
    } catch (e) {
      el.textContent = raw;
    }
    setTimeout(function(){
      if(window.ReactNativeWebView){
        var h = Math.max(kind === "inline-math" ? 26 : 44, Math.min(420, document.getElementById("wrap").scrollHeight + 4));
        window.ReactNativeWebView.postMessage(JSON.stringify({height:h}));
      }
    }, 60);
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

export function DiagramWebCard({ kind, source, title }: DiagramWebCardProps) {
  const { colors, isDark } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const isBareMath = kind === "math" || kind === "inline-math";
  const [height, setHeight] = useState(kind === "inline-math" ? 30 : kind === "math" ? 56 : 240);
  const [renderFailed, setRenderFailed] = useState(false);

  useEffect(() => {
    setRenderFailed(false);
  }, [kind, source]);

  const handleMessage = (event: WebViewMessageEvent) => {
    try {
      const data = JSON.parse(event.nativeEvent.data) as { height?: number };
      if (typeof data.height === "number" && data.height > 20) {
        setHeight(Math.ceil(data.height));
      }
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
            {kind === "mermaid" ? prepareMermaidSource(source) : escapeHtml(source)}
          </Text>
        </ScrollView>
      </View>
    );
  }

  return (
    <View style={styles.bareMathWrap}>
      {renderFailed ? (
        <View style={styles.bareMathFallback}>
          <Text selectable style={styles.fallbackCode}>
            {source}
          </Text>
        </View>
      ) : (
        <WebView
          originWhitelist={["about:blank", "data:*"]}
          onShouldStartLoadWithRequest={(request) =>
            request.url === "about:blank" || request.url.startsWith("data:text/html")
          }
          source={{ html: buildHtml(kind, source, colors, isDark) }}
          style={{ height, backgroundColor: "transparent" }}
          scrollEnabled={!isBareMath}
          nestedScrollEnabled
          onMessage={handleMessage}
          onError={() => setRenderFailed(true)}
          onHttpError={() => setRenderFailed(true)}
          javaScriptEnabled={kind !== "svg" && kind !== "html"}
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
  });
