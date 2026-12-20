const configuredApiBaseUrl = process.env.EXPO_PUBLIC_API_BASE_URL?.trim();

if (!configuredApiBaseUrl) {
  throw new Error(
    "EXPO_PUBLIC_API_BASE_URL is required. Set it to the API origin for this build environment.",
  );
}

let parsedApiUrl: URL;
try {
  parsedApiUrl = new URL(configuredApiBaseUrl);
} catch {
  throw new Error("EXPO_PUBLIC_API_BASE_URL must be a valid absolute URL.");
}

if (
  parsedApiUrl.username ||
  parsedApiUrl.password ||
  parsedApiUrl.search ||
  parsedApiUrl.hash ||
  parsedApiUrl.pathname !== "/"
) {
  throw new Error(
    "EXPO_PUBLIC_API_BASE_URL must be an API origin without credentials, path, query, or hash.",
  );
}

if (parsedApiUrl.protocol !== "https:" && !__DEV__) {
  throw new Error("EXPO_PUBLIC_API_BASE_URL must use HTTPS outside local development.");
}

if (parsedApiUrl.protocol !== "https:" && parsedApiUrl.protocol !== "http:") {
  throw new Error("EXPO_PUBLIC_API_BASE_URL must use HTTP or HTTPS.");
}

export const ENV = {
  apiBaseUrl: parsedApiUrl.origin,
} as const;
