import { createContext } from "react";
import type { GilaniApiClient, RateLimitAction, RateLimitStatusResponse } from "../api/client";

export interface UserProfile {
  id: string;
  user_id?: string;
  email: string | null;
  phone?: string | null;
  display_name?: string | null;
  full_name?: string;
  curriculum?: string | null;
  grade_level?: string | null;
  onboarding_completed?: boolean;
  /** Authoritative role resolved by the API (never trust client-side overrides) */
  role: "student" | "teacher" | "admin";
  roles?: string[];
}

export interface AuthContextType {
  user: UserProfile | null;
  loading: boolean;
  token: string | null;
  isNewUser: boolean;
  signupMethod: "email" | "sms" | null;
  clearNewUserFlag: () => void;
  loginWithOtp: (destination: string, type: "email" | "phone") => Promise<void>;
  verifyOtp: (destination: string, otp: string, type: "email" | "phone") => Promise<void>;
  setSessionToken: (accessToken: string) => void;
  refreshUser: () => Promise<void>;
  /** Sign out / clear session */
  signOut: () => void;
  /** @deprecated use signOut */
  logout: () => void;
  api: GilaniApiClient;
  rateLimitStatus: RateLimitStatusResponse | null;
  aiRateLimited: boolean;
  isQuotaExhausted: (action: RateLimitAction) => boolean;
}

export const AuthContext = createContext<AuthContextType | undefined>(undefined);
