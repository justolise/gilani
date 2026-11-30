import React, { useEffect, useState, useMemo } from "react";
import { GilaniApiClient } from "../api/client";
import { AuthContext, type UserProfile } from "./auth-context-def";
import { ENV } from "../config/env";

const TOKEN_KEY = "gilani_token";

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(() => {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  });
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const api = useMemo(
    () =>
      new GilaniApiClient({
        baseUrl: ENV.API_BASE_URL,
        getAccessToken: () => token,
      }),
    [token],
  );

  const clearSession = () => {
    setToken(null);
    setUser(null);
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch {
      // Ignore
    }
  };

  useEffect(() => {
    let ignore = false;

    async function loadUser() {
      if (!token) {
        setUser(null);
        setLoading(false);
        return;
      }

      try {
        const res = await api.getMe();
        if (!ignore && res) {
          setUser(res as unknown as UserProfile);
        } else if (!ignore) {
          clearSession();
        }
      } catch {
        if (!ignore) clearSession();
      } finally {
        if (!ignore) setLoading(false);
      }
    }

    loadUser();
    return () => {
      ignore = true;
    };
  }, [token, api]);

  const loginWithOtp = async (destination: string, type: "email" | "phone"): Promise<void> => {
    const payload = type === "email" ? { email: destination, type } : { phone: destination, type };
    const res = await fetch(`${ENV.API_BASE_URL}/v1/auth/request-otp`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data?.detail?.message || "Failed to send verification code");
    }
  };

  const verifyOtp = async (
    destination: string,
    otp: string,
    type: "email" | "phone",
  ): Promise<void> => {
    const payload =
      type === "email" ? { email: destination, otp, type } : { phone: destination, otp, type };
    const res = await fetch(`${ENV.API_BASE_URL}/v1/auth/verify-otp`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data?.detail?.message || "Invalid or expired verification code");
    }
    const data = await res.json();
    if (data?.access_token) {
      const accessToken: string = data.access_token;
      setToken(accessToken);
      try {
        localStorage.setItem(TOKEN_KEY, accessToken);
      } catch {
        // Ignore
      }
    }
  };

  const signOut = () => clearSession();

  return (
    <AuthContext.Provider
      value={{ user, loading, token, loginWithOtp, verifyOtp, signOut, logout: signOut, api }}
    >
      {children}
    </AuthContext.Provider>
  );
};
