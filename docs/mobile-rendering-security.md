# Mobile educational rendering security

Tutor output is untrusted input. The mobile renderer applies different controls to each block type.

## Static SVG

- SVG elements and attributes are allowlisted before rendering.
- Scripts, event handlers, stylesheets, embedded HTML, external URLs, and unsupported elements are discarded.
- Local fragment references such as `url(#marker)` are permitted only for IDs inside the sanitized SVG.
- Oversized SVG input is rejected.

## HTML preview

- Only basic educational text/table markup is retained.
- Links, images, forms, scripts, styles, embedded frames, event attributes, and unknown elements are removed.
- The HTML WebView has JavaScript disabled and a separate restrictive Content Security Policy.
- Navigation is restricted to the in-memory `about:blank` document.

## Mermaid, KaTeX and SMILES

These renderers still use pinned versions of their libraries from jsDelivr. Their script/style/font origins are restricted by Content Security Policy to the exact package/version paths used by the app. The WebView blocks external navigation, file access, mixed content, storage, popups and network connections other than those static CDN resources.

This is safer than unrestricted WebView content, but these three renderers are not yet fully offline. If the CDN is unavailable, the preview may fail and the app shows its source fallback. Bundling these libraries locally is a remaining improvement.

## Graphs and structured diagrams

- Function graphs use a small arithmetic expression parser; expressions are not evaluated with `eval` or `Function`.
- Geometry, free-body and circuit blocks use native SVG components.
- Inputs and collection sizes are bounded before rendering.
