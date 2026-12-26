function findString(value, keys, depth = 0) {
  if (depth > 6 || value == null) return undefined;
  if (typeof value === "string" && value.trim()) return value.trim();
  if (Array.isArray(value)) {
    for (const item of value) {
      const found = findString(item, keys, depth + 1);
      if (found) return found;
    }
    return undefined;
  }
  if (typeof value !== "object") return undefined;
  for (const key of keys) {
    if (Object.prototype.hasOwnProperty.call(value, key)) {
      const found = findString(value[key], keys, depth + 1);
      if (found) return found;
    }
  }
  for (const [key, child] of Object.entries(value)) {
    if (keys.includes(key)) continue;
    const found = findString(child, keys, depth + 1);
    if (found) return found;
  }
  return undefined;
}

function findErrorMessage(value) {
  return findString(value, ["message", "detail", "error_description", "title", "error"]);
}

function findErrorCode(value) {
  return findString(value, ["code", "error_code"]);
}

export function parseApiErrorBody(raw, status, retryAfterHeader) {
  let message = raw || `Request failed (${status})`;
  let code;
  let requestId;
  try {
    const parsed = JSON.parse(raw);
    message = findErrorMessage(parsed) || message;
    code = findErrorCode(parsed);
    const errorEnvelope = parsed?.error && typeof parsed.error === "object" ? parsed.error : parsed;
    const candidateRequestId = errorEnvelope?.request_id ?? errorEnvelope?.requestId;
    requestId =
      typeof candidateRequestId === "string" && candidateRequestId.trim()
        ? candidateRequestId.trim()
        : undefined;
  } catch {
    // Preserve non-JSON response text.
  }
  const retryAfter = retryAfterHeader ? Number(retryAfterHeader) : undefined;
  return {
    message,
    code,
    retryAfter: Number.isFinite(retryAfter) ? retryAfter : undefined,
    ...(requestId ? { requestId } : {}),
  };
}

export function parseSseLine(rawLine) {
  const line = String(rawLine).trim();
  if (!line.startsWith("data:")) return null;
  const rawPayload = line.slice(5).trim();
  if (!rawPayload) return null;
  if (rawPayload === "[DONE]") return { done: true };

  try {
    const parsed = JSON.parse(rawPayload);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return null;
    const type = String(parsed.type ?? "");
    let event;

    if (type === "text-delta" && typeof parsed.textDelta === "string") {
      event = { type, textDelta: parsed.textDelta };
    } else if (type === "step-start") {
      event = { type, step: typeof parsed.step === "string" ? parsed.step : undefined };
    } else if (type === "tool-call") {
      event = {
        type,
        toolCallId: String(parsed.toolCallId ?? ""),
        toolName: String(parsed.toolName ?? "tool"),
      };
    } else if (type === "tool-result") {
      event = {
        type,
        toolCallId: String(parsed.toolCallId ?? ""),
        toolName: String(parsed.toolName ?? "tool"),
        ok: typeof parsed.ok === "boolean" ? parsed.ok : true,
      };
    } else if (type === "tool-status") {
      event = {
        type,
        toolName: typeof parsed.toolName === "string" ? parsed.toolName : undefined,
        status: typeof parsed.status === "string" ? parsed.status : undefined,
        message: typeof parsed.message === "string" ? parsed.message : undefined,
      };
    } else if (type === "activity") {
      event = {
        type,
        activityId: typeof parsed.activityId === "string" ? parsed.activityId : undefined,
        label: typeof parsed.label === "string" ? parsed.label : undefined,
        status: typeof parsed.status === "string" ? parsed.status : undefined,
      };
    } else if (type === "message-annotations" && Array.isArray(parsed.annotations)) {
      const first = parsed.annotations[0];
      if (first && typeof first === "object") {
        event = {
          type: "annotations",
          messageId: typeof first.messageId === "string" ? first.messageId : undefined,
          userMessageId: typeof first.userMessageId === "string" ? first.userMessageId : undefined,
          threadTitle: typeof first.threadTitle === "string" ? first.threadTitle : undefined,
          sources: Array.isArray(first.sources) ? first.sources : undefined,
          citationAudit:
            first.citationAudit && typeof first.citationAudit === "object"
              ? first.citationAudit
              : undefined,
        };
      }
    } else if (type === "error") {
      event = {
        type,
        errorText:
          findErrorMessage(parsed.error) ||
          findErrorMessage(parsed.errorText) ||
          (typeof parsed.error === "string" ? parsed.error : undefined) ||
          "Tutor stream failed.",
      };
    }

    return event ? { done: false, event } : null;
  } catch {
    // Ignore malformed frames and SSE comments.
    return null;
  }
}

/**
 * Return a recoverable error when the transport closes without the server's
 * explicit terminal SSE frame. A clean EOF alone is not proof of completion.
 */
export function getIncompleteStreamError(receivedDoneFrame) {
  return receivedDoneFrame
    ? null
    : "The connection closed before the tutor finished. Your partial answer is saved; retry to continue.";
}
