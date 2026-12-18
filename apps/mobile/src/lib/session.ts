import * as SecureStore from "expo-secure-store";

const TOKEN_KEY = "gilani_access_token";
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

export async function clearStoredToken(): Promise<void> {
  try {
    await SecureStore.deleteItemAsync(TOKEN_KEY);
  } catch {
    // Ignore cleanup errors.
  }
}
