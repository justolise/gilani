import React, { useState } from "react";
import {
  ActivityIndicator,
  Image,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import * as Linking from "expo-linking";
import * as WebBrowser from "expo-web-browser";
import { Ionicons } from "@expo/vector-icons";
import appIcon from "../../assets/icon.png";
import studentStudyingImg from "../../assets/student-studying.jpg";
import { mobileApi } from "../api/client";
import { SITE_LINKS } from "../config/siteLinks";
import { COLORS } from "../theme/colors";

interface LoginScreenProps {
  onAuthenticated: (accessToken: string, isNewUser?: boolean) => Promise<void>;
}

export function LoginScreen({ onAuthenticated }: LoginScreenProps) {
  const [channel, setChannel] = useState<"email" | "sms">("email");
  const [destination, setDestination] = useState("");
  const [otp, setOtp] = useState("");
  const [step, setStep] = useState<"destination" | "otp">("destination");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSendOtp = async () => {
    const trimmed = destination.trim();
    if (!trimmed) {
      setError(
        channel === "email"
          ? "Enter your email address."
          : "Enter your phone number (e.g. +254712345678).",
      );
      return;
    }

    setLoading(true);
    setError(null);
    try {
      await mobileApi.sendOtp(trimmed, channel);
      setStep("otp");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send verification code.");
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async () => {
    const trimmed = destination.trim();
    const code = otp.trim();
    if (!code) {
      setError("Enter the verification code you received.");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const res = await mobileApi.verifyOtp(trimmed, code, channel);
      if (!res.access_token) {
        throw new Error("No access token returned by API.");
      }
      await onAuthenticated(res.access_token, res.is_new_user === true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid or expired code.");
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleSignIn = async () => {
    setLoading(true);
    setError(null);
    try {
      const redirectTo = Linking.createURL("callback");
      const { url } = await mobileApi.getGoogleOAuthUrl(redirectTo);
      const result = await WebBrowser.openAuthSessionAsync(url, redirectTo);
      if (result.type === "success" && result.url) {
        const parsed = Linking.parse(result.url);
        const tokenParam =
          (parsed.queryParams?.access_token as string | undefined) ||
          (parsed.queryParams?.token as string | undefined);
        if (tokenParam) {
          await onAuthenticated(tokenParam, false);
          return;
        }
        const hashIdx = result.url.indexOf("#");
        if (hashIdx >= 0) {
          const hashParams = new URLSearchParams(result.url.slice(hashIdx + 1));
          const hashToken = hashParams.get("access_token");
          if (hashToken) {
            await onAuthenticated(hashToken, false);
            return;
          }
        }
        setError("Google sign-in completed, but no session token was returned.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start Google sign-in.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        style={styles.flex}
      >
        <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
          <View style={styles.hero}>
            <View style={styles.brandRow}>
              <Image source={appIcon} style={styles.brandIcon} />
              <Text style={styles.brand}>GilaniAI</Text>
            </View>
            <View style={styles.heroImageWrap}>
              <Image source={studentStudyingImg} style={styles.heroImage} resizeMode="cover" />
              <View style={styles.heroOverlay}>
                <Text style={styles.heroCaption}>
                  Curriculum-grounded AI tutor for KCSE, CBC, IGCSE & University
                </Text>
              </View>
            </View>
          </View>

          <View style={styles.card}>
            <View style={styles.channelRow}>
              <Pressable
                onPress={() => {
                  setChannel("email");
                  setStep("destination");
                  setOtp("");
                  setError(null);
                }}
                style={[styles.channelTab, channel === "email" && styles.channelTabActive]}
              >
                <Text
                  style={[
                    styles.channelTabText,
                    channel === "email" && styles.channelTabTextActive,
                  ]}
                >
                  Email OTP
                </Text>
              </Pressable>
              <Pressable
                onPress={() => {
                  setChannel("sms");
                  setStep("destination");
                  setOtp("");
                  setError(null);
                }}
                style={[styles.channelTab, channel === "sms" && styles.channelTabActive]}
              >
                <Text
                  style={[styles.channelTabText, channel === "sms" && styles.channelTabTextActive]}
                >
                  Phone SMS
                </Text>
              </Pressable>
            </View>

            {error ? <Text style={styles.error}>{error}</Text> : null}

            <Text style={styles.label}>
              {channel === "email" ? "Email Address" : "Phone Number"}
            </Text>
            <TextInput
              value={destination}
              onChangeText={setDestination}
              editable={step === "destination"}
              autoCapitalize="none"
              keyboardType={channel === "email" ? "email-address" : "phone-pad"}
              placeholder={channel === "email" ? "student@school.ac.ke" : "+254712345678"}
              placeholderTextColor="#94a3b8"
              style={[styles.input, step === "otp" && styles.inputReadonly]}
            />

            {step === "otp" && (
              <>
                <Text style={styles.label}>Verification Code</Text>
                <TextInput
                  value={otp}
                  onChangeText={setOtp}
                  keyboardType="number-pad"
                  placeholder="123456"
                  placeholderTextColor="#94a3b8"
                  style={styles.input}
                />
              </>
            )}

            <Pressable
              onPress={step === "destination" ? handleSendOtp : handleVerifyOtp}
              disabled={loading}
              style={({ pressed }) => [
                styles.button,
                (pressed || loading) && styles.buttonDisabled,
              ]}
            >
              {loading ? (
                <ActivityIndicator color={COLORS.white} />
              ) : (
                <Text style={styles.buttonText}>
                  {step === "destination" ? "Send Verification Code" : "Verify & Sign In"}
                </Text>
              )}
            </Pressable>

            {step === "otp" && (
              <Pressable
                onPress={() => {
                  setStep("destination");
                  setOtp("");
                  setError(null);
                }}
                style={styles.backLink}
              >
                <Text style={styles.backLinkText}>
                  Change {channel === "email" ? "email" : "phone number"}
                </Text>
              </Pressable>
            )}

            <View style={styles.divider}>
              <View style={styles.dividerLine} />
              <Text style={styles.dividerText}>or</Text>
              <View style={styles.dividerLine} />
            </View>

            <Pressable onPress={handleGoogleSignIn} disabled={loading} style={styles.googleButton}>
              <Ionicons name="logo-google" size={18} color={COLORS.text} />
              <Text style={styles.googleButtonText}>Continue with Google</Text>
            </Pressable>
          </View>

          <View style={styles.footerLinks}>
            <Pressable onPress={() => WebBrowser.openBrowserAsync(SITE_LINKS.terms)}>
              <Text style={styles.footerLink}>Terms</Text>
            </Pressable>
            <Text style={styles.footerDot}>·</Text>
            <Pressable onPress={() => WebBrowser.openBrowserAsync(SITE_LINKS.privacy)}>
              <Text style={styles.footerLink}>Privacy</Text>
            </Pressable>
            <Text style={styles.footerDot}>·</Text>
            <Pressable onPress={() => WebBrowser.openBrowserAsync(SITE_LINKS.faq)}>
              <Text style={styles.footerLink}>FAQ</Text>
            </Pressable>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.bg },
  flex: { flex: 1 },
  scroll: {
    flexGrow: 1,
    justifyContent: "center",
    paddingHorizontal: 20,
    paddingVertical: 24,
  },
  hero: { marginBottom: 16, gap: 12 },
  brandRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
  },
  brandIcon: { width: 36, height: 36, borderRadius: 10 },
  brand: { fontSize: 26, fontWeight: "800", color: COLORS.text },
  heroImageWrap: {
    height: 168,
    borderRadius: 18,
    overflow: "hidden",
    borderWidth: 1,
    borderColor: COLORS.border,
    position: "relative",
  },
  heroImage: { width: "100%", height: "100%" },
  heroOverlay: {
    position: "absolute",
    left: 0,
    right: 0,
    bottom: 0,
    backgroundColor: "rgba(31, 25, 20, 0.65)",
    paddingHorizontal: 14,
    paddingVertical: 10,
  },
  heroCaption: {
    fontSize: 12,
    fontWeight: "600",
    color: COLORS.white,
    textAlign: "center",
  },
  card: {
    backgroundColor: COLORS.surface,
    borderRadius: 20,
    padding: 20,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  channelRow: {
    flexDirection: "row",
    backgroundColor: COLORS.surfaceMuted,
    borderRadius: 12,
    padding: 4,
    marginBottom: 12,
  },
  channelTab: {
    flex: 1,
    paddingVertical: 8,
    alignItems: "center",
    borderRadius: 10,
  },
  channelTabActive: { backgroundColor: COLORS.surface },
  channelTabText: { fontSize: 13, fontWeight: "600", color: COLORS.textMuted },
  channelTabTextActive: { color: COLORS.primary },
  error: {
    backgroundColor: COLORS.dangerSoft,
    color: COLORS.danger,
    fontSize: 12,
    padding: 10,
    borderRadius: 10,
    marginBottom: 10,
  },
  label: {
    fontSize: 12,
    fontWeight: "600",
    color: COLORS.textSecondary,
    marginBottom: 6,
    marginTop: 8,
  },
  input: {
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: COLORS.text,
    backgroundColor: COLORS.surface,
  },
  inputReadonly: { backgroundColor: COLORS.surfaceMuted, color: COLORS.textMuted },
  button: {
    marginTop: 18,
    backgroundColor: COLORS.primary,
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: "center",
  },
  buttonDisabled: { opacity: 0.7 },
  buttonText: { color: COLORS.white, fontSize: 15, fontWeight: "700" },
  backLink: { marginTop: 12, alignItems: "center" },
  backLinkText: { fontSize: 13, fontWeight: "600", color: COLORS.primary },
  divider: {
    flexDirection: "row",
    alignItems: "center",
    marginVertical: 16,
    gap: 10,
  },
  dividerLine: { flex: 1, height: 1, backgroundColor: COLORS.border },
  dividerText: { fontSize: 12, color: COLORS.textMuted },
  googleButton: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    borderRadius: 12,
    paddingVertical: 12,
    backgroundColor: COLORS.surface,
  },
  googleButtonText: { fontSize: 14, fontWeight: "600", color: COLORS.text },
  footerLinks: {
    flexDirection: "row",
    justifyContent: "center",
    alignItems: "center",
    gap: 10,
    marginTop: 20,
  },
  footerLink: { fontSize: 12, color: COLORS.textMuted },
  footerDot: { fontSize: 12, color: COLORS.textMuted },
});
