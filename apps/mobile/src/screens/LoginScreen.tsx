import React, { useEffect, useMemo, useRef, useState } from "react";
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
import Svg, { Path } from "react-native-svg";
import { Ionicons } from "@expo/vector-icons";
import appIcon from "../../assets/icon.png";
import studentStudyingImg from "../../assets/student-studying.jpg";
import { mobileApi } from "../api/client";
import { SITE_LINKS } from "../config/siteLinks";
import { getFriendlyErrorMessage } from "../lib/errors";
import { extractOAuthErrorFromUrl } from "../lib/oauth";
import { clearStoredOAuthFlow, setStoredOAuthFlow } from "../lib/session";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

WebBrowser.maybeCompleteAuthSession();

interface LoginScreenProps {
  onAuthenticated: (session: {
    access_token: string;
    refresh_token?: string | null;
    expires_in?: number | null;
    is_new_user?: boolean;
  }) => Promise<void>;
  onOAuthCallback: (url: string) => Promise<void>;
  onOAuthCancelled: () => Promise<void>;
  callbackError?: string | null;
}

type Channel = "email" | "sms";

interface DetectedDestination {
  channel: Channel;
  normalized: string;
}

function detectDestination(raw: string): DetectedDestination | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;

  if (trimmed.includes("@")) {
    if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
      return { channel: "email", normalized: trimmed.toLowerCase() };
    }
    return null;
  }

  const compact = trimmed.replace(/[\s()-]/g, "");
  if (/^0[17]\d{8}$/.test(compact)) {
    return { channel: "sms", normalized: `+254${compact.slice(1)}` };
  }
  if (/^254[17]\d{8}$/.test(compact)) {
    return { channel: "sms", normalized: `+${compact}` };
  }
  if (/^\+\d{8,15}$/.test(compact)) {
    return { channel: "sms", normalized: compact };
  }

  return null;
}

function ColoredGoogleLogo({ size = 18 }: { size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      <Path
        fill="#4285F4"
        d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
      />
      <Path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
      />
      <Path
        fill="#FBBC05"
        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
      />
      <Path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
      />
    </Svg>
  );
}

export function LoginScreen({
  onAuthenticated,
  onOAuthCallback,
  onOAuthCancelled,
  callbackError,
}: LoginScreenProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);

  const [destination, setDestination] = useState("");
  const [resolved, setResolved] = useState<DetectedDestination | null>(null);
  const [otp, setOtp] = useState("");
  const [step, setStep] = useState<"destination" | "otp">("destination");
  const [loading, setLoading] = useState(false);
  const [oauthLoading, setOauthLoading] = useState(false);
  const [resendCountdown, setResendCountdown] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const submittingOtpRef = useRef(false);

  useEffect(() => {
    if (resendCountdown <= 0) return;
    const timer = setTimeout(() => setResendCountdown((value) => Math.max(0, value - 1)), 1000);
    return () => clearTimeout(timer);
  }, [resendCountdown]);

  useEffect(() => {
    if (callbackError) setError(callbackError);
  }, [callbackError]);

  const liveDetected = detectDestination(destination);

  const handleSendOtp = async () => {
    const detected = detectDestination(destination);
    if (!detected) {
      setError(
        "Enter a valid email address or phone number (e.g. you@example.com or 0712 345 678).",
      );
      return;
    }

    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const response = await mobileApi.sendOtp(detected.normalized, detected.channel);
      setResolved(detected);
      setStep("otp");
      setOtp("");
      setResendCountdown(60);
      setNotice(
        response.message || "Verification request accepted. Check your inbox and spam folder.",
      );
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not send verification code."));
    } finally {
      setLoading(false);
    }
  };

  const handleResendOtp = async () => {
    if (!resolved || loading || resendCountdown > 0) return;
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const response = await mobileApi.sendOtp(resolved.normalized, resolved.channel);
      setOtp("");
      setResendCountdown(60);
      setNotice(response.message || "A new verification request was accepted.");
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not resend the verification code."));
    } finally {
      setLoading(false);
    }
  };

  const submitOtpCode = async (codeRaw: string) => {
    if (!resolved || submittingOtpRef.current) return;
    const code = codeRaw.trim();
    if (!code) {
      setError("Enter the verification code you received.");
      return;
    }

    submittingOtpRef.current = true;
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const res = await mobileApi.verifyOtp(resolved.normalized, code, resolved.channel);
      if (!res.access_token) {
        throw new Error("No access token returned by API.");
      }
      await onAuthenticated(res);
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Invalid or expired code."));
    } finally {
      submittingOtpRef.current = false;
      setLoading(false);
    }
  };

  const handleGoogleSignIn = async () => {
    setOauthLoading(true);
    setError(null);
    try {
      const callbackBridgeUrl = "https://gilaniai.site/callback";
      const appReturnUrl = Linking.createURL("callback");
      const oauth = await mobileApi.getGoogleOAuthUrl(callbackBridgeUrl);
      if (!oauth.state || !oauth.flow_secret) {
        throw new Error("Could not initialize secure Google sign-in. Please try again.");
      }
      await setStoredOAuthFlow(oauth.state, oauth.flow_secret);

      const result = await WebBrowser.openAuthSessionAsync(oauth.url, appReturnUrl);

      if (result.type === "success" && result.url) {
        const oauthErr = extractOAuthErrorFromUrl(result.url);
        if (oauthErr) {
          await clearStoredOAuthFlow();
          setError(oauthErr);
          return;
        }
        await onOAuthCallback(result.url);
      } else if (result.type === "cancel") {
        await onOAuthCancelled();
      } else if (result.type === "dismiss") {
        // Android may deliver the callback through the app-level Linking listener.
      }
    } catch (err) {
      await clearStoredOAuthFlow();
      setError(getFriendlyErrorMessage(err, "Could not start Google sign-in."));
    } finally {
      setOauthLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : "height"}
        style={styles.flex}
      >
        <ScrollView
          contentContainerStyle={styles.scroll}
          keyboardShouldPersistTaps="handled"
          automaticallyAdjustKeyboardInsets
        >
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
            <Text style={styles.cardTitle}>Sign in to GilaniAI</Text>
            <Text style={styles.cardSub}>
              Enter your email or phone number for a one-time code, or continue with Google.
            </Text>

            {error ? <Text style={styles.error}>{error}</Text> : null}
            {notice ? <Text style={styles.cardSub}>{notice}</Text> : null}

            <Text style={styles.label}>Email or Phone Number</Text>
            <View style={styles.inputRow}>
              <Ionicons
                name={liveDetected?.channel === "sms" ? "call-outline" : "mail-outline"}
                size={18}
                color={colors.textMuted}
              />
              <TextInput
                value={destination}
                onChangeText={setDestination}
                editable={step === "destination"}
                autoCapitalize="none"
                autoCorrect={false}
                keyboardType="email-address"
                placeholder="you@example.com or 0712 345 678"
                placeholderTextColor={colors.textMuted}
                style={[styles.inputFlex, step === "otp" && styles.inputReadonly]}
              />
              {liveDetected && step === "destination" ? (
                <Text style={styles.detectedBadge}>
                  {liveDetected.channel === "email" ? "Email" : "SMS"}
                </Text>
              ) : null}
            </View>

            {step === "otp" && (
              <>
                <Text style={styles.label}>Verification Code</Text>
                <TextInput
                  value={otp}
                  onChangeText={(txt) => {
                    const clean = txt.replace(/\D/g, "").slice(0, 6);
                    setOtp(clean);
                    if (clean.length === 6) {
                      void submitOtpCode(clean);
                    }
                  }}
                  keyboardType="number-pad"
                  maxLength={6}
                  placeholder="6-digit code"
                  placeholderTextColor={colors.textMuted}
                  style={styles.input}
                />
                <Text style={styles.cardSub}>
                  Check your inbox and spam folder. You can request another code after the delivery
                  cooldown.
                </Text>
                <Pressable
                  onPress={handleResendOtp}
                  disabled={loading || resendCountdown > 0}
                  style={styles.backLink}
                >
                  <Text
                    style={[
                      styles.backLinkText,
                      (loading || resendCountdown > 0) && { opacity: 0.55 },
                    ]}
                  >
                    {resendCountdown > 0
                      ? `Resend code in ${resendCountdown}s`
                      : "Didn't receive a code? Resend"}
                  </Text>
                </Pressable>
              </>
            )}

            <Pressable
              onPress={step === "destination" ? handleSendOtp : () => submitOtpCode(otp)}
              disabled={loading || oauthLoading}
              style={({ pressed }) => [
                styles.button,
                (pressed || loading) && styles.buttonDisabled,
              ]}
            >
              {loading ? (
                <ActivityIndicator color={colors.white} />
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
                  setResolved(null);
                  setError(null);
                }}
                style={styles.backLink}
              >
                <Text style={styles.backLinkText}>Use a different email or phone number</Text>
              </Pressable>
            )}

            <View style={styles.divider}>
              <View style={styles.dividerLine} />
              <Text style={styles.dividerText}>or</Text>
              <View style={styles.dividerLine} />
            </View>

            <Pressable
              onPress={handleGoogleSignIn}
              disabled={loading || oauthLoading}
              style={({ pressed }) => [
                styles.googleButton,
                (pressed || oauthLoading) && styles.buttonDisabled,
              ]}
            >
              {oauthLoading ? (
                <ActivityIndicator color={colors.text} size="small" />
              ) : (
                <ColoredGoogleLogo size={18} />
              )}
              <Text style={styles.googleButtonText}>
                {oauthLoading ? "Opening Google…" : "Continue with Google"}
              </Text>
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

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    safe: { flex: 1, backgroundColor: colors.bg },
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
    brand: { fontSize: 26, fontWeight: "800", color: colors.text },
    heroImageWrap: {
      height: 150,
      borderRadius: 18,
      overflow: "hidden",
      borderWidth: 1,
      borderColor: colors.border,
      position: "relative",
    },
    heroImage: { width: "100%", height: "100%" },
    heroOverlay: {
      position: "absolute",
      left: 0,
      right: 0,
      bottom: 0,
      backgroundColor: "rgba(31, 25, 20, 0.68)",
      paddingHorizontal: 14,
      paddingVertical: 9,
    },
    heroCaption: {
      fontSize: 12,
      fontWeight: "600",
      color: colors.white,
      textAlign: "center",
    },
    card: {
      backgroundColor: colors.surface,
      borderRadius: 20,
      padding: 20,
      borderWidth: 1,
      borderColor: colors.border,
    },
    cardTitle: { fontSize: 18, fontWeight: "800", color: colors.text },
    cardSub: {
      fontSize: 12,
      color: colors.textSecondary,
      marginTop: 4,
      marginBottom: 10,
      lineHeight: 17,
    },
    error: {
      backgroundColor: colors.dangerSoft,
      color: colors.danger,
      fontSize: 12,
      padding: 10,
      borderRadius: 10,
      marginBottom: 10,
    },
    label: {
      fontSize: 12,
      fontWeight: "600",
      color: colors.textSecondary,
      marginBottom: 6,
      marginTop: 8,
    },
    inputRow: {
      flexDirection: "row",
      alignItems: "center",
      gap: 8,
      borderWidth: 1,
      borderColor: colors.borderStrong,
      borderRadius: 12,
      paddingHorizontal: 12,
      backgroundColor: colors.bg,
    },
    inputFlex: {
      flex: 1,
      paddingVertical: 12,
      fontSize: 15,
      color: colors.text,
    },
    detectedBadge: {
      fontSize: 11,
      fontWeight: "700",
      color: colors.primary,
      backgroundColor: colors.primarySoft,
      paddingHorizontal: 8,
      paddingVertical: 3,
      borderRadius: 999,
    },
    input: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      borderRadius: 12,
      paddingHorizontal: 14,
      paddingVertical: 12,
      fontSize: 15,
      color: colors.text,
      backgroundColor: colors.bg,
    },
    inputReadonly: {
      color: colors.textMuted,
    },
    button: {
      marginTop: 18,
      backgroundColor: colors.primary,
      borderRadius: 12,
      paddingVertical: 14,
      alignItems: "center",
    },
    buttonDisabled: { opacity: 0.7 },
    buttonText: { color: colors.white, fontSize: 15, fontWeight: "700" },
    backLink: { marginTop: 12, alignItems: "center" },
    backLinkText: { fontSize: 13, fontWeight: "600", color: colors.primary },
    divider: {
      flexDirection: "row",
      alignItems: "center",
      marginVertical: 16,
      gap: 10,
    },
    dividerLine: { flex: 1, height: 1, backgroundColor: colors.border },
    dividerText: { fontSize: 12, color: colors.textMuted },
    googleButton: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "center",
      gap: 10,
      borderWidth: 1,
      borderColor: colors.borderStrong,
      borderRadius: 12,
      paddingVertical: 12,
      backgroundColor: colors.surface,
    },
    googleButtonText: { fontSize: 14, fontWeight: "600", color: colors.text },
    footerLinks: {
      flexDirection: "row",
      justifyContent: "center",
      alignItems: "center",
      gap: 10,
      marginTop: 20,
    },
    footerLink: { fontSize: 12, color: colors.textMuted },
    footerDot: { fontSize: 12, color: colors.textMuted },
  });
