export const ENV = {
  apiBaseUrl:
    process.env.EXPO_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "https://gilani-api.onrender.com",
} as const;
