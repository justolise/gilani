import * as SecureStore from "expo-secure-store";

const SESSION_KEY = "gilani_auth_session";
const LEGACY_TOKEN_KEY = "gilani_access_token";
const WELCOME_KEY = "gilani_seen_welcome";
const OAUTH_FLOW_KEY = "gilani_oauth_flow";

export interface StoredAuthSession {
  accessToken: string;
  refreshToken: string | null;
  expiresAt: number | null;
}

export interface StoredOAuthFlow {
  state: string;
  flowSecret: string;
}

export async function setStoredOAuthFlow(state: string, flowSecret: string): Promise<void> {
  await SecureStore.setItemAsync(OAUTH_FLOW_KEY, JSON.stringify({ state, flowSecret }));
}

export async function getStoredOAuthFlow(): Promise<StoredOAuthFlow | null> {
  try {
    const raw = await SecureStore.getItemAsync(OAUTH_FLOW_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<StoredOAuthFlow>;
    if (
      typeof parsed.state !== "string" ||
      typeof parsed.flowSecret !== "string" ||
      !parsed.state ||
      !parsed.flowSecret
    ) {
      return null;
    }
    return { state: parsed.state, flowSecret: parsed.flowSecret };
  } catch {
    return null;
  }
}

export async function clearStoredOAuthFlow(): Promise<void> {
  try {
    await SecureStore.deleteItemAsync(OAUTH_FLOW_KEY);
  } catch {
    // Ignore cleanup errors.
  }
}

export async function getHasSeenWelcome(): Promise<boolean> {
  try {
    return (await SecureStore.getItemAsync(WELCOME_KEY)) === "1";
  } catch {
    return false;
  }
}

export async function setHasSeenWelcome(): Promise<void> {
  try {
    await SecureStore.setItemAsync(WELCOME_KEY, "1");
  } catch {
    // Ignore storage errors.
  }
}

export async function getStoredSession(): Promise<StoredAuthSession | null> {
  try {
    const raw = await SecureStore.getItemAsync(SESSION_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<StoredAuthSession>;
      if (typeof parsed.accessToken === "string" && parsed.accessToken.length > 0) {
        return {
          accessToken: parsed.accessToken,
          refreshToken:
            typeof parsed.refreshToken === "string" && parsed.refreshToken.length > 0
              ? parsed.refreshToken
              : null,
          expiresAt: typeof parsed.expiresAt === "number" ? parsed.expiresAt : null,
        };
      }
    }

    // Migrate sessions created by older app versions.
    const legacyToken = await SecureStore.getItemAsync(LEGACY_TOKEN_KEY);
    if (!legacyToken) return null;
    return { accessToken: legacyToken, refreshToken: null, expiresAt: null };
  } catch {
    return null;
  }
}

export async function getStoredToken(): Promise<string | null> {
  return (await getStoredSession())?.accessToken ?? null;
}

export async function setStoredSession(
  accessToken: string,
  refreshToken?: string | null,
  expiresInSeconds?: number,
): Promise<void> {
  const session: StoredAuthSession = {
    accessToken,
    refreshToken: refreshToken || null,
    expiresAt:
      typeof expiresInSeconds === "number" && expiresInSeconds > 0
        ? Date.now() + expiresInSeconds * 1000
        : null,
  };
  await SecureStore.setItemAsync(SESSION_KEY, JSON.stringify(session));
  // Keep the legacy key in sync for rollback compatibility with older OTA bundles.
  await SecureStore.setItemAsync(LEGACY_TOKEN_KEY, accessToken);
}

export async function setStoredToken(token: string): Promise<void> {
  await setStoredSession(token);
}

export async function clearStoredSession(): Promise<void> {
  try {
    await Promise.all([
      SecureStore.deleteItemAsync(SESSION_KEY),
      SecureStore.deleteItemAsync(LEGACY_TOKEN_KEY),
    ]);
  } catch {
    // Ignore cleanup errors.
  }
}

export async function clearStoredToken(): Promise<void> {
  await clearStoredSession();
}
