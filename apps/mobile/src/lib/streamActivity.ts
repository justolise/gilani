export type StreamActivityStatus = "waiting" | "active" | "completed" | "error";

export function formatStreamToolLabel(toolName: unknown): string | null {
  if (typeof toolName !== "string" || !/^[A-Za-z0-9_-]{1,64}$/.test(toolName)) return null;
  const displayName = toolName
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/[_-]+/g, " ")
    .trim();
  return displayName ? `Using ${displayName}…` : null;
}

export function parseStreamActivity(
  activityId: unknown,
  label: unknown,
  status: unknown,
): { id: string; label: string; status: StreamActivityStatus } | null {
  if (typeof activityId !== "string" || !activityId.trim()) return null;
  if (typeof label !== "string" || !label.trim()) return null;
  if (status !== "waiting" && status !== "active" && status !== "completed" && status !== "error") {
    return null;
  }
  return { id: activityId.slice(0, 100), label: label.trim().slice(0, 160), status };
}
