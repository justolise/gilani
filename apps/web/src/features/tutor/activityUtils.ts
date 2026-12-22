export function formatToolActivityLabel(toolName: unknown): string | null {
  if (typeof toolName !== "string" || !/^[A-Za-z0-9_-]{1,64}$/.test(toolName)) return null;
  const displayName = toolName
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/[_-]+/g, " ")
    .trim();
  return displayName ? `Using ${displayName}…` : null;
}
