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
import { EDUCATION_LEVELS, inferLevelFromCurriculum } from "../lib/education.mjs";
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
  const [levelId, setLevelId] = useState(() => inferLevelFromCurriculum("KCSE", "Form 4"));
  const [curriculum, setCurriculum] = useState("KCSE");
  const [customCurriculum, setCustomCurriculum] = useState("");
  const [gradeLevel, setGradeLevel] = useState("Form 4");
  const [customGradeLevel, setCustomGradeLevel] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectedLevel = useMemo(
    () => EDUCATION_LEVELS.find((level) => level.id === levelId) ?? EDUCATION_LEVELS[2],
    [levelId],
  );

  const handleLevelChange = (nextLevelId: string) => {
    const nextLevel = EDUCATION_LEVELS.find((level) => level.id === nextLevelId);
    if (!nextLevel) return;
    setLevelId(nextLevelId);
    setCurriculum(nextLevel.curricula[0]?.id ?? "");
    setCustomCurriculum("");
    setGradeLevel(nextLevel.classSuggestions[0] ?? "");
    setCustomGradeLevel("");
  };

  const handleSubmit = async () => {
    if (displayName.trim().length < 2) {
      setError("Please enter a name with at least 2 characters.");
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
      const finalCurriculum =
        curriculum === "__custom__" ? customCurriculum.trim() || "General" : curriculum;
      const finalGradeLevel =
        gradeLevel === "__custom__" ? customGradeLevel.trim() : gradeLevel.trim();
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

          <Text style={styles.label}>Education Level</Text>
          <View style={styles.row}>
            {EDUCATION_LEVELS.map((level) => (
              <Pressable
                key={level.id}
                onPress={() => handleLevelChange(level.id)}
                style={[styles.chip, levelId === level.id && styles.chipActive]}
              >
                <Text style={[styles.chipText, levelId === level.id && styles.chipTextActive]}>
                  {level.label}
                </Text>
              </Pressable>
            ))}
          </View>

          <Text style={styles.label}>Curriculum, Exam Board, or Programme</Text>
          <View style={styles.row}>
            {selectedLevel.curricula.map((option) => (
              <Pressable
                key={option.id}
                onPress={() => setCurriculum(option.id)}
                style={[styles.chip, curriculum === option.id && styles.chipActive]}
              >
                <Text style={[styles.chipText, curriculum === option.id && styles.chipTextActive]}>
                  {option.label}
                </Text>
              </Pressable>
            ))}
            <Pressable
              onPress={() => setCurriculum("__custom__")}
              style={[styles.chip, curriculum === "__custom__" && styles.chipActive]}
            >
              <Text style={[styles.chipText, curriculum === "__custom__" && styles.chipTextActive]}>
                Other / Custom
              </Text>
            </Pressable>
          </View>
          {curriculum === "__custom__" ? (
            <TextInput
              value={customCurriculum}
              onChangeText={setCustomCurriculum}
              placeholder="Enter your curriculum or institution"
              placeholderTextColor={colors.textMuted}
              style={styles.input}
            />
          ) : null}

          <Text style={styles.label}>Grade / Form / Year</Text>
          <View style={styles.row}>
            {selectedLevel.classSuggestions.map((suggestion) => (
              <Pressable
                key={suggestion}
                onPress={() => {
                  setGradeLevel(suggestion);
                  setCustomGradeLevel("");
                }}
                style={[styles.chip, gradeLevel === suggestion && styles.chipActive]}
              >
                <Text style={[styles.chipText, gradeLevel === suggestion && styles.chipTextActive]}>
                  {suggestion}
                </Text>
              </Pressable>
            ))}
            <Pressable
              onPress={() => setGradeLevel("__custom__")}
              style={[styles.chip, gradeLevel === "__custom__" && styles.chipActive]}
            >
              <Text style={[styles.chipText, gradeLevel === "__custom__" && styles.chipTextActive]}>
                Other
              </Text>
            </Pressable>
          </View>
          {gradeLevel === "__custom__" ? (
            <TextInput
              value={customGradeLevel}
              onChangeText={setCustomGradeLevel}
              placeholder={selectedLevel.classPlaceholder}
              placeholderTextColor={colors.textMuted}
              style={styles.input}
            />
          ) : null}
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
