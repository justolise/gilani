import * as Linking from "expo-linking";

export function extractAccessTokenFromUrl(url: string): string | null {
  if (!url) return null;

  const hashIdx = url.indexOf("#");
  if (hashIdx >= 0) {
    const hashParams = new URLSearchParams(url.slice(hashIdx + 1));
    const hashToken = hashParams.get("access_token");
    if (hashToken) return hashToken;
  }

  const parsed = Linking.parse(url);
  const queryToken =
    (parsed.queryParams?.access_token as string | undefined) ||
    (parsed.queryParams?.token as string | undefined);

  return queryToken || null;
}

export function extractOAuthErrorFromUrl(url: string): string | null {
  if (!url) return null;
  const hashIdx = url.indexOf("#");
  if (hashIdx >= 0) {
    const hashParams = new URLSearchParams(url.slice(hashIdx + 1));
    const desc = hashParams.get("error_description") || hashParams.get("error");
    if (desc) return desc;
  }
  const parsed = Linking.parse(url);
  return (
    (parsed.queryParams?.error_description as string | undefined) ||
    (parsed.queryParams?.error as string | undefined) ||
    null
  );
}
