import React, { useEffect, useState, useMemo } from "react";
import { GilaniApiClient } from "../api/client";
import { AuthContext, type UserProfile } from "./auth-context-def";
import { ENV } from "../config/env";

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("gilani_token"));
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const api = useMemo(() => {
    return new GilaniApiClient({
      baseUrl: ENV.API_BASE_URL,
      getAccessToken: () => token,
    });
  }, [token]);

  useEffect(() => {
    async function loadUser() {
      if (!token) {
        setUser(null);
        setLoading(false);
        return;
      }

      try {
        const res = await api.getMe();
        if (res) {
          const profile = res as unknown as UserProfile;
          setUser(profile);
        } else {
          setUser(null);
          setToken(null);
          localStorage.removeItem("gilani_token");
        }
      } catch {
        setUser(null);
        setToken(null);
        localStorage.removeItem("gilani_token");
      } finally {
        setLoading(false);
      }
    }

    loadUser();
  }, [token, api]);

  const loginWithOtp = async (destination: string, type: "email" | "phone") => {
    const payload = type === "email" ? { email: destination, type } : { phone: destination, type };
    const res = await fetch(`${ENV.API_BASE_URL}/v1/auth/request-otp`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      throw new Error("Failed to send OTP code");
    }
  };

  const verifyOtp = async (destination: string, otp: string, type: "email" | "phone") => {
    const payload =
      type === "email" ? { email: destination, otp, type } : { phone: destination, otp, type };
    const res = await fetch(`${ENV.API_BASE_URL}/v1/auth/verify-otp`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      throw new Error("Invalid or expired OTP code");
    }
    const data = await res.json();
    if (data && data.access_token) {
      const accessToken = data.access_token;
      setToken(accessToken);
      localStorage.setItem("gilani_token", accessToken);
    }
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    localStorage.removeItem("gilani_token");
  };

  return (
    <AuthContext.Provider value={{ user, loading, token, loginWithOtp, verifyOtp, logout, api }}>
      {children}
    </AuthContext.Provider>
  );
};
