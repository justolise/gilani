export class ApiClientError extends Error {
  status: number;
  code?: string;
  retryAfterSeconds?: number;
  requestId?: string;

  constructor(
    status: number,
    message: string,
    code?: string,
    retryAfterSeconds?: number,
    requestId?: string,
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.retryAfterSeconds = retryAfterSeconds;
    this.requestId = requestId;
  }
}

const TECHNICAL_PATTERNS = [
  /\bhttp\s*\d{3}\b/i,
  /\btraceback\b/i,
  /\bsql(alchemy)?\b/i,
  /\bpsycopg\b/i,
  /\bpydantic\b/i,
  /\bexception\b/i,
  /\bfailed to fetch\b/i,
  /\bnetworkerror\b/i,
  /\bload failed\b/i,
  /\bsupabase\b/i,
  /\bvalidation error\b/i,
  /\bpostgres(ql)?\b/i,
  /\b(redis|uvicorn|fastapi)\b/i,
  /\b(stack trace|internal server|gateway|connection string)\b/i,
  /(?:\/home\/|\/app\/|\.py:\d+|\.tsx?:\d+)/i,
  /\b(syntaxerror|typeerror|unexpected token|cannot read properties)\b/i,
  /\b(undefined|null reference|invalid json)\b/i,
];

export function getFriendlyErrorMessage(
  err: unknown,
  fallback = "Something went wrong. Please try again.",
): string {
  if (err instanceof ApiClientError) {
    if (err.code === "TEACHER_NOT_FOUND") {
      return "We couldn't find an active, verified teacher with that email. Check the address or leave it blank to use the teacher queue.";
    }
    switch (err.status) {
      case 0:
      case 408:
        return "The connection is taking too long. Please check your internet and try again.";
      case 400:
      case 422:
        return err.message && !TECHNICAL_PATTERNS.some((r) => r.test(err.message))
          ? err.message
          : "Please check the information you entered and try again.";
      case 401:
        return "Your session has expired. Please sign in again.";
      case 403:
        return "You don't have permission to perform this action.";
      case 404:
        return "We couldn't find what you're looking for.";
      case 409:
        return "This action conflicts with the current state. Refresh and try again.";
      case 413:
        return "That file is too large. Please choose a smaller file.";
      case 429:
        return err.retryAfterSeconds
          ? `Daily limit reached. Try again in ${Math.ceil(err.retryAfterSeconds / 60)} min or upgrade your plan.`
          : "You've reached your limit. Please wait a moment or upgrade your plan.";
      default:
        if (err.status >= 500) {
          return "We're temporarily unable to process your request. Please try again shortly.";
        }
        return fallback;
    }
  }

  if (err instanceof Error) {
    const msg = (err.message || "").trim();
    if (
      /failed to fetch|networkerror|load failed|network request failed|timeout|fetch failed/i.test(
        msg,
      )
    ) {
      return "Unable to reach GilaniAI right now. Please check your connection and try again.";
    }
    if (!msg || msg.length > 180 || TECHNICAL_PATTERNS.some((re) => re.test(msg))) {
      return fallback;
    }
    return msg;
  }

  return fallback;
}

/**
 * Stream errors may originate from providers or infrastructure. Only display short,
 * clearly user-facing messages; never surface raw backend diagnostics in the tutor.
 */
export function getFriendlyStreamErrorMessage(
  value: unknown,
  fallback = "The tutor couldn't complete this response. Please try again.",
): string {
  const message = typeof value === "string" ? value.trim() : "";
  if (
    !message ||
    message.length > 180 ||
    TECHNICAL_PATTERNS.some((pattern) => pattern.test(message))
  ) {
    return fallback;
  }
  if (/\b(limit|quota)\b/i.test(message)) {
    return "You've reached your daily tutor limit. Try again after it resets or upgrade your plan.";
  }
  if (
    /\b(api[_ -]?key|bearer|authorization|access token|refresh token|database|redis|provider|model endpoint)\b/i.test(
      message,
    )
  ) {
    return fallback;
  }
  return message;
}
