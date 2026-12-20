const TRUSTED_WEB_ORIGIN = "https://gilaniai.site";
const TRUSTED_APP_SCHEME = "com.gilaniai.app:";

function isTrustedCallbackUrl(rawUrl: string): boolean {
  try {
    const url = new URL(rawUrl);
    const webCallback = url.origin === TRUSTED_WEB_ORIGIN && url.pathname === "/callback";
    const appCallback =
      url.protocol === TRUSTED_APP_SCHEME &&
      url.hostname === "callback" &&
      (url.pathname === "" || url.pathname === "/");
    return webCallback || appCallback;
  } catch {
    return false;
  }
}

export function extractAuthorizationCodeFromUrl(rawUrl: string): string | null {
  if (!rawUrl || !isTrustedCallbackUrl(rawUrl)) return null;
  try {
    return new URL(rawUrl).searchParams.get("code");
  } catch {
    return null;
  }
}

export function extractOAuthErrorFromUrl(rawUrl: string): string | null {
  if (!rawUrl || !isTrustedCallbackUrl(rawUrl)) return null;
  try {
    const params = new URL(rawUrl).searchParams;
    return params.get("error_description") || params.get("error");
  } catch {
    return null;
  }
}
