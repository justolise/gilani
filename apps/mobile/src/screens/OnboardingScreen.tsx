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

const CURRICULA = ["KNEC KCSE", "CBC", "IGCSE", "University", "KASNEB"];

export function OnboardingScreen({ accessToken, initialName, onCompleted }: OnboardingScreenProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);

  const [displayName, setDisplayName] = useState(initialName || "");
  const [ageConfirmed, setAgeConfirmed] = useState(false);
  const [curriculum, setCurriculum] = useState("KNEC KCSE");
  const [gradeLevel, setGradeLevel] = useState("Form 4");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    if (!displayName.trim()) {
      setError("Please enter your name.");
      return;
    }
    if (!ageConfirmed) {
      setError("You must confirm that you are at least 18 years old to continue.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const profile = await mobileApi.completeProfile(accessToken, {
        display_name: displayName.trim(),
        curriculum,
        grade_level: gradeLevel.trim() || undefined,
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

          <Text style={styles.label}>Curriculum</Text>
          <View style={styles.row}>
            {CURRICULA.map((item) => (
              <Pressable
                key={item}
                onPress={() => setCurriculum(item)}
                style={[styles.chip, curriculum === item && styles.chipActive]}
              >
                <Text style={[styles.chipText, curriculum === item && styles.chipTextActive]}>
                  {item}
                </Text>
              </Pressable>
            ))}
          </View>

          <Text style={styles.label}>Grade / Form / Year</Text>
          <TextInput
            value={gradeLevel}
            onChangeText={setGradeLevel}
            placeholder="e.g. Form 4, Grade 8, Year 2"
            placeholderTextColor={colors.textMuted}
            style={styles.input}
          />
          <Pressable
            accessibilityRole="checkbox"
            accessibilityState={{ checked: ageConfirmed }}
            onPress={() => setAgeConfirmed((value) => !value)}
            style={styles.ageConsent}
          >
            <Text style={styles.ageConsentMark}>{ageConfirmed ? "☑" : "☐"}</Text>
            <Text style={styles.ageConsentText}>I confirm that I am at least 18 years old.</Text>
          </Pressable>

          <Pressable
            onPress={handleSubmit}
            disabled={saving}
            style={[styles.button, saving && { opacity: 0.7 }]}
          >
            {saving ? (
              <ActivityIndicator color={colors.white} />
            ) : (
              <Text style={styles.buttonText}>Continue to GilaniAI</Text>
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
