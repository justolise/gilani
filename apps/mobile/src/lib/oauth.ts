import * as Linking from "expo-linking";

export interface OAuthSession {
  access_token: string;
  refresh_token: string | null;
  expires_in: number | null;
}

function getCallbackParams(url: string): URLSearchParams {
  const hashIndex = url.indexOf("#");
  const queryIndex = url.indexOf("?");
  const hashParams =
    hashIndex >= 0 ? new URLSearchParams(url.slice(hashIndex + 1).split("#")[0]) : null;
  const queryParams =
    queryIndex >= 0
      ? new URLSearchParams(url.slice(queryIndex + 1, hashIndex >= 0 ? hashIndex : undefined))
      : null;

  // PKCE authorization codes arrive in the query; legacy implicit sessions use the fragment.
  if (
    hashParams &&
    (hashParams.has("access_token") || hashParams.has("code") || hashParams.has("error"))
  ) {
    return hashParams;
  }
  if (
    queryParams &&
    (queryParams.has("access_token") || queryParams.has("code") || queryParams.has("error"))
  ) {
    return queryParams;
  }

  const parsed = Linking.parse(url);
  const values = parsed.queryParams ?? {};
  const normalized = new URLSearchParams();
  for (const key of [
    "access_token",
    "refresh_token",
    "expires_in",
    "code",
    "state",
    "error",
    "error_description",
  ]) {
    const value = values[key];
    if (typeof value === "string") normalized.set(key, value);
  }
  return normalized;
}

export function extractOAuthSessionFromUrl(url: string): OAuthSession | null {
  if (!url) return null;
  const params = getCallbackParams(url);
  const accessToken = params.get("access_token");
  if (!accessToken) return null;

  const expiresInRaw = params.get("expires_in");
  const expiresIn = expiresInRaw ? Number(expiresInRaw) : null;

  return {
    access_token: accessToken,
    refresh_token: params.get("refresh_token"),
    expires_in: Number.isFinite(expiresIn) && expiresIn! > 0 ? expiresIn : null,
  };
}

export function extractAccessTokenFromUrl(url: string): string | null {
  return extractOAuthSessionFromUrl(url)?.access_token ?? null;
}

export interface OAuthCallback {
  code: string | null;
  state: string | null;
  error: string | null;
}

export function extractOAuthCallbackFromUrl(url: string): OAuthCallback {
  if (!url) return { code: null, state: null, error: null };
  const params = getCallbackParams(url);
  return {
    code: params.get("code"),
    state: params.get("state"),
    error: params.get("error_description") || params.get("error"),
  };
}

export function extractOAuthErrorFromUrl(url: string): string | null {
  if (!url) return null;
  const params = getCallbackParams(url);
  return params.get("error_description") || params.get("error");
}
