import React from "react";

export type CalloutKind =
  | "NOTE"
  | "TIP"
  | "WARNING"
  | "CAUTION"
  | "IMPORTANT"
  | "DEFINITION"
  | "EXAMPLE"
  | "SUMMARY"
  | "PRACTICE"
  | "PRACTICE_GROUP"
  | "STEP"
  | "HINT";

export { groupPracticeCallouts } from "@gilaniai/markdown-core/callouts";

export function extractNodeText(node: React.ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (!node) return "";
  if (Array.isArray(node)) return node.map(extractNodeText).filter(Boolean).join("\n");
  if (React.isValidElement<{ children?: React.ReactNode }>(node)) {
    return extractNodeText(node.props.children);
  }
  return "";
}

export function extractCalloutFromBlockquote(children: React.ReactNode): {
  type: CalloutKind | null;
  cleanedChildren: React.ReactNode;
} {
  let detected: CalloutKind | null = null;
  let replaced = false;

  const pattern =
    /^\[!(NOTE|TIP|WARNING|CAUTION|IMPORTANT|DEFINITION|EXAMPLE|SUMMARY|PRACTICE_GROUP|PRACTICE|STEP|HINT)\]\s*/i;

  const cleanedChildren = React.Children.map(children, (child) => {
    if (replaced) return child;

    if (typeof child === "string") {
      const m = child.match(pattern);
      if (m) {
        detected = m[1].toUpperCase() as CalloutKind;
        replaced = true;
        return child.replace(m[0], "");
      }
      return child;
    }

    if (React.isValidElement<{ children?: React.ReactNode }>(child)) {
      const inner = React.Children.toArray(child.props.children);
      if (inner.length > 0 && typeof inner[0] === "string") {
        const m = inner[0].match(pattern);
        if (m) {
          detected = m[1].toUpperCase() as CalloutKind;
          replaced = true;
          const nextFirst = inner[0].replace(m[0], "");
          const nextInner = nextFirst ? [nextFirst, ...inner.slice(1)] : inner.slice(1);
          return React.cloneElement(child, {}, ...nextInner);
        }
      }
    }

    return child;
  });

  return { type: detected, cleanedChildren };
}
