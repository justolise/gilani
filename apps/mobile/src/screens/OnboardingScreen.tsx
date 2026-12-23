import React, { useMemo, useState } from "react";
import {
  ActivityIndicator,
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
import { MeProfile, mobileApi } from "../api/client";
import { getFriendlyErrorMessage } from "../lib/errors";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

interface OnboardingScreenProps {
  accessToken: string;
  initialName?: string | null;
  onCompleted: (profile: MeProfile) => void;
}

export function OnboardingScreen({ accessToken, initialName, onCompleted }: OnboardingScreenProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);

  const [displayName, setDisplayName] = useState(initialName || "");
  const [ageConfirmed, setAgeConfirmed] = useState(false);
  const [guardianEmail, setGuardianEmail] = useState("");
  const [guardianRequestSent, setGuardianRequestSent] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [curriculum, setCurriculum] = useState("");
  const [gradeLevel, setGradeLevel] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    if (displayName.trim().length < 2) {
      setError("Please enter a name with at least 2 characters.");
      return;
    }
    if (!curriculum.trim()) {
      setError("Please enter your curriculum, exam board, or programme.");
      return;
    }
    if (!ageConfirmed && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(guardianEmail.trim())) {
      setError("Enter a parent or legal guardian email address.");
      return;
    }
    setSaving(true);
    setError(null);
    setStatusMessage(null);
    try {
      const finalCurriculum = curriculum.trim();
      const finalGradeLevel = gradeLevel.trim();
      if (!ageConfirmed) {
        const consent = await mobileApi.requestGuardianConsent(accessToken, guardianEmail.trim());
        if (consent.status === "pending") {
          setGuardianRequestSent(true);
          setStatusMessage(
            "We sent the consent details to your parent or guardian. Your account stays locked until they respond. Sign in again after approval to finish setup.",
          );
          return;
        }
      }
      const profile = await mobileApi.completeProfile(accessToken, {
        display_name: displayName.trim(),
        curriculum: finalCurriculum,
        grade_level: finalGradeLevel || undefined,
        age_confirmed_18_plus: ageConfirmed,
      });
      onCompleted(profile);
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not save your profile."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : "height"}
        style={{ flex: 1 }}
      >
        <ScrollView
          contentContainerStyle={styles.container}
          keyboardShouldPersistTaps="handled"
          automaticallyAdjustKeyboardInsets
        >
          <Text style={styles.title}>Personalize GilaniAI</Text>
          <Text style={styles.subtitle}>
            Tell us your curriculum and level so answers, quizzes, and study plans match your
            syllabus.
          </Text>

          {error ? <Text style={styles.error}>{error}</Text> : null}

          <Text style={styles.label}>Full Name</Text>
          <TextInput
            value={displayName}
            onChangeText={setDisplayName}
            placeholder="e.g. Annie Wanjiku"
            placeholderTextColor={colors.textMuted}
            style={styles.input}
          />

          <Text style={styles.label}>Curriculum, Exam Board, or Programme</Text>
          <TextInput
            value={curriculum}
            onChangeText={setCurriculum}
            placeholder="e.g. KCSE, CBC, IGCSE, BSc Computer Science, KASNEB CPA..."
            placeholderTextColor={colors.textMuted}
            maxLength={120}
            style={styles.input}
          />

          <Text style={styles.label}>Class, Year, Level, or Module (optional)</Text>
          <TextInput
            value={gradeLevel}
            onChangeText={setGradeLevel}
            placeholder="e.g. Form 4, Grade 8, Year 2, Module 3..."
            placeholderTextColor={colors.textMuted}
            maxLength={120}
            style={styles.input}
          />
          <View style={{ gap: 10 }}>
            <Pressable
              accessibilityRole="radio"
              accessibilityState={{ selected: ageConfirmed }}
              onPress={() => {
                setAgeConfirmed(true);
                setGuardianRequestSent(false);
                setStatusMessage(null);
              }}
              style={styles.ageConsent}
            >
              <Text style={styles.ageConsentMark}>{ageConfirmed ? "◉" : "○"}</Text>
              <Text style={styles.ageConsentText}>I am 18 or older.</Text>
            </Pressable>
            <Pressable
              accessibilityRole="radio"
              accessibilityState={{ selected: !ageConfirmed }}
              onPress={() => {
                setAgeConfirmed(false);
                setGuardianRequestSent(false);
                setStatusMessage(null);
              }}
              style={styles.ageConsent}
            >
              <Text style={styles.ageConsentMark}>{ageConfirmed ? "○" : "◉"}</Text>
              <Text style={styles.ageConsentText}>
                I am under 18 and need parent or legal guardian consent.
              </Text>
            </Pressable>
          </View>
          {!ageConfirmed ? (
            <View style={{ gap: 8 }}>
              <Text style={styles.label}>Parent or legal guardian email</Text>
              <TextInput
                value={guardianEmail}
                onChangeText={(value) => {
                  setGuardianEmail(value);
                  setGuardianRequestSent(false);
                  setStatusMessage(null);
                }}
                placeholder="guardian@example.com"
                placeholderTextColor={colors.textMuted}
                keyboardType="email-address"
                autoCapitalize="none"
                autoComplete="email"
                maxLength={320}
                style={styles.input}
              />
              {guardianRequestSent && statusMessage ? (
                <Text accessibilityRole="alert" style={styles.ageConsentText}>
                  {statusMessage}
                </Text>
              ) : null}
            </View>
          ) : null}

          <Pressable
            onPress={handleSubmit}
            disabled={saving}
            style={[styles.button, saving && { opacity: 0.7 }]}
          >
            {saving ? (
              <ActivityIndicator color={colors.white} />
            ) : (
              <Text style={styles.buttonText}>
                {ageConfirmed ? "Continue to GilaniAI" : "Request guardian consent"}
              </Text>
            )}
          </Pressable>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    safe: { flex: 1, backgroundColor: colors.bg },
    container: { padding: 20, gap: 8, paddingBottom: 40 },
    title: {
      fontSize: 24,
      fontWeight: "800",
      color: colors.text,
      marginTop: 8,
    },
    subtitle: {
      fontSize: 14,
      color: colors.textSecondary,
      marginBottom: 12,
    },
    error: {
      backgroundColor: colors.dangerSoft,
      color: colors.danger,
      padding: 10,
      borderRadius: 10,
      fontSize: 13,
    },
    label: {
      fontSize: 12,
      fontWeight: "700",
      color: colors.textSecondary,
      marginTop: 10,
    },
    input: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      backgroundColor: colors.surface,
      borderRadius: 12,
      paddingHorizontal: 14,
      paddingVertical: 12,
      fontSize: 15,
      color: colors.text,
    },
    row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
    ageConsent: {
      flexDirection: "row",
      alignItems: "center",
      gap: 10,
      marginTop: 18,
      paddingVertical: 8,
    },
    ageConsentMark: { fontSize: 22, color: colors.primary },
    ageConsentText: { flex: 1, fontSize: 13, color: colors.textSecondary },
    chip: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      backgroundColor: colors.surface,
      borderRadius: 999,
      paddingHorizontal: 14,
      paddingVertical: 8,
    },
    chipActive: {
      backgroundColor: colors.primarySoft,
      borderColor: colors.primary,
    },
    chipText: {
      fontSize: 13,
      fontWeight: "600",
      color: colors.textSecondary,
    },
    chipTextActive: { color: colors.primary },
    button: {
      marginTop: 24,
      backgroundColor: colors.primary,
      borderRadius: 12,
      paddingVertical: 14,
      alignItems: "center",
    },
    buttonText: { color: colors.white, fontSize: 15, fontWeight: "700" },
  });
