import { createContext } from "react";
import type { GilaniApiClient } from "../api/client";

export interface UserProfile {
  id: string;
  email: string | null;
  display_name?: string;
  curriculum?: string;
  grade_level?: string;
  roles: string[];
}

export interface AuthContextType {
  user: UserProfile | null;
  loading: boolean;
  token: string | null;
  loginWithOtp: (destination: string, type: "email" | "phone") => Promise<void>;
  verifyOtp: (destination: string, otp: string, type: "email" | "phone") => Promise<void>;
  logout: () => void;
  api: GilaniApiClient;
}

export const AuthContext = createContext<AuthContextType | undefined>(undefined);
