import * as SecureStore from "expo-secure-store";

const TOKEN_KEY = "gilani_access_token";
const REFRESH_TOKEN_KEY = "gilani_refresh_token";
const OAUTH_VERIFIER_KEY = "gilani_oauth_code_verifier";
const WELCOME_KEY = "gilani_seen_welcome";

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

export async function getStoredToken(): Promise<string | null> {
  try {
    return await SecureStore.getItemAsync(TOKEN_KEY);
  } catch {
    return null;
  }
}

export async function setStoredToken(token: string): Promise<void> {
  await SecureStore.setItemAsync(TOKEN_KEY, token);
}

export async function getStoredRefreshToken(): Promise<string | null> {
  try {
    return await SecureStore.getItemAsync(REFRESH_TOKEN_KEY);
  } catch {
    return null;
  }
}

export async function setStoredSession(accessToken: string, refreshToken: string): Promise<void> {
  await SecureStore.setItemAsync(TOKEN_KEY, accessToken);
  await SecureStore.setItemAsync(REFRESH_TOKEN_KEY, refreshToken);
}

export async function setStoredOAuthCodeVerifier(verifier: string): Promise<void> {
  await SecureStore.setItemAsync(OAUTH_VERIFIER_KEY, verifier);
}

export async function getStoredOAuthCodeVerifier(): Promise<string | null> {
  try {
    return await SecureStore.getItemAsync(OAUTH_VERIFIER_KEY);
  } catch {
    return null;
  }
}

export async function clearStoredOAuthCodeVerifier(): Promise<void> {
  try {
    await SecureStore.deleteItemAsync(OAUTH_VERIFIER_KEY);
  } catch {
    // Ignore cleanup errors.
  }
}

export async function clearStoredToken(): Promise<void> {
  try {
    await Promise.all([
      SecureStore.deleteItemAsync(TOKEN_KEY),
      SecureStore.deleteItemAsync(REFRESH_TOKEN_KEY),
      SecureStore.deleteItemAsync(OAUTH_VERIFIER_KEY),
    ]);
  } catch {
    // Ignore cleanup errors.
  }
}
