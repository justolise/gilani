import React, { useEffect, useState, useMemo, useCallback } from "react";
import { GilaniApiClient, type RateLimitAction, type RateLimitStatusResponse } from "../api/client";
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
  const [isNewUser, setIsNewUser] = useState(false);
  const [signupMethod, setSignupMethod] = useState<"email" | "sms" | null>(null);
  const [rateLimitStatus, setRateLimitStatus] = useState<RateLimitStatusResponse | null>(null);
  const [rateLimitedActions, setRateLimitedActions] = useState<Record<RateLimitAction, boolean>>({
    messages: false,
    quizzes: false,
    planners: false,
    notes: false,
  });
  const handleRateLimit = useCallback((action: RateLimitAction) => {
    setRateLimitedActions((previous) => ({ ...previous, [action]: true }));
  }, []);
  const aiRateLimited = Object.values(rateLimitedActions).some(Boolean);

  const clearNewUserFlag = () => {
    setIsNewUser(false);
    setSignupMethod(null);
  };

  const clearSession = useCallback(() => {
    setToken(null);
    setUser(null);
    setRateLimitStatus(null);
    setRateLimitedActions({ messages: false, quizzes: false, planners: false, notes: false });
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch {
      // Ignore
    }
  }, []);

  const api = useMemo(
    () =>
      new GilaniApiClient({
        baseUrl: ENV.API_BASE_URL,
        getAccessToken: () => token,
        onRateLimit: handleRateLimit,
        onUnauthorized: clearSession,
      }),
    [token, handleRateLimit, clearSession],
  );

  const applyRateLimitStatus = useCallback((status: RateLimitStatusResponse) => {
    if (status.available === false) return;
    setRateLimitStatus(status);
    setRateLimitedActions({
      messages: status.daily_messages_remaining <= 0,
      quizzes: status.daily_quizzes_remaining <= 0,
      planners: status.daily_planners_remaining <= 0,
      notes: status.daily_notes_remaining <= 0,
    });
  }, []);

  const isQuotaExhausted = useCallback(
    (action: RateLimitAction): boolean => rateLimitedActions[action],
    [rateLimitedActions],
  );

  useEffect(() => {
    if (!token) return;
    let ignore = false;
    void api
      .getRateLimitStatus()
      .then((status) => {
        if (!ignore) applyRateLimitStatus(status);
      })
      .catch(() => {
        // Keep the current lock state if quota status cannot be loaded.
      });
    return () => {
      ignore = true;
    };
  }, [api, token, aiRateLimited, applyRateLimitStatus]);

  useEffect(() => {
    if (!aiRateLimited || !rateLimitStatus) return;
    const resetDelay = Math.max(1, rateLimitStatus.resets_in_seconds) * 1000 + 1000;
    const timeout = window.setTimeout(() => {
      void api
        .getRateLimitStatus()
        .then(applyRateLimitStatus)
        .catch(() => {
          // Keep actions disabled until the quota can be verified.
        });
    }, resetDelay);
    return () => window.clearTimeout(timeout);
  }, [aiRateLimited, rateLimitStatus, api, applyRateLimitStatus]);

  useEffect(() => {
    if (!token) return;
    const verifyOnReturn = () => {
      if (document.visibilityState === "hidden") return;
      void api.getMe().catch(() => {
        // 401 responses trigger onUnauthorized (clearSession) automatically.
      });
    };
    document.addEventListener("visibilitychange", verifyOnReturn);
    window.addEventListener("focus", verifyOnReturn);
    return () => {
      document.removeEventListener("visibilitychange", verifyOnReturn);
      window.removeEventListener("focus", verifyOnReturn);
    };
  }, [api, token]);

  const mapMeToProfile = (raw: unknown): UserProfile => {
    const rawAny = raw as {
      id?: string;
      user_id?: string;
      roles?: string[];
      role?: string;
    };
    const derivedRole: UserProfile["role"] = rawAny.roles?.includes("admin")
      ? "admin"
      : rawAny.roles?.includes("teacher")
        ? "teacher"
        : rawAny.role === "admin"
          ? "admin"
          : rawAny.role === "teacher"
            ? "teacher"
            : "student";
    return {
      ...(raw as unknown as UserProfile),
      id: rawAny.user_id || rawAny.id || "",
      role: derivedRole,
    };
  };

  const refreshUser = async (): Promise<void> => {
    if (!token) return;
    const raw = await api.getMe();
    if (raw) {
      setUser(mapMeToProfile(raw));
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
        const raw = await api.getMe();
        if (!ignore && raw) {
          setUser(mapMeToProfile(raw));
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
  }, [token, api, clearSession]);

  /**
   * Send a one-time code. `channel` is "email" (default) or "sms".
   * Handled centrally via GilaniApiClient.
   */
  const loginWithOtp = async (destination: string, channel: "email" | "phone"): Promise<void> => {
    const apiChannel = channel === "phone" ? "sms" : "email";
    await api.sendOtp(destination, apiChannel);
  };

  /**
   * Verify the one-time code and obtain an access token.
   * Handled centrally via GilaniApiClient.
   */
  const setSessionToken = (accessToken: string): void => {
    setLoading(true);
    setToken(accessToken);
    try {
      localStorage.setItem(TOKEN_KEY, accessToken);
    } catch {
      // Ignore
    }
  };

  const verifyOtp = async (
    destination: string,
    otp: string,
    channel: "email" | "phone",
  ): Promise<void> => {
    const apiChannel = channel === "phone" ? "sms" : "email";
    const data = await api.verifyOtp(destination, otp, apiChannel);
    if (data?.access_token) {
      setSessionToken(data.access_token);
      setIsNewUser(data.is_new_user === true);
      setSignupMethod(data.is_new_user === true ? apiChannel : null);
    }
  };

  const signOut = () => clearSession();

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        token,
        isNewUser,
        signupMethod,
        clearNewUserFlag,
        loginWithOtp,
        verifyOtp,
        setSessionToken,
        refreshUser,
        signOut,
        logout: signOut,
        api,
        rateLimitStatus,
        aiRateLimited,
        isQuotaExhausted,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};
