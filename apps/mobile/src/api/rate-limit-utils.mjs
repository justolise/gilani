const ACTIONS = ["messages", "quizzes", "planners", "notes"];

export function normalizeRateLimitStatus(payload) {
  if (!payload || typeof payload !== "object") {
    throw new TypeError("Rate limit status response must be an object.");
  }
  if (payload.available === false) {
    throw new TypeError("Rate limit status is unavailable.");
  }

  const result = {
    available: true,
    plan: typeof payload.plan === "string" ? payload.plan : "unknown",
    resets_in_seconds: Number(payload.resets_in_seconds),
  };

  if (!Number.isFinite(result.resets_in_seconds) || result.resets_in_seconds < 0) {
    throw new TypeError("Rate limit reset time is invalid.");
  }

  for (const action of ACTIONS) {
    const limit = Number(payload["daily_" + action + "_limit"]);
    const remaining = Number(payload["daily_" + action + "_remaining"]);
    if (
      !Number.isInteger(limit) ||
      !Number.isInteger(remaining) ||
      limit < 0 ||
      remaining < 0 ||
      remaining > limit
    ) {
      throw new TypeError("Rate limit values are invalid.");
    }
    result[action] = {
      used: limit - remaining,
      limit,
      remaining,
    };
  }

  return result;
}
