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
  const [curriculum, setCurriculum] = useState("KNEC KCSE");
  const [gradeLevel, setGradeLevel] = useState("Form 4");
  const [ageConfirmed18Plus, setAgeConfirmed18Plus] = useState<boolean | null>(null);
  const [guardianConsent, setGuardianConsent] = useState(false);
  const [guardianName, setGuardianName] = useState("");
  const [guardianEmail, setGuardianEmail] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    if (!displayName.trim()) {
      setError("Please enter your name.");
      return;
    }
    if (ageConfirmed18Plus === null) {
      setError("Please confirm whether you are 18 or older.");
      return;
    }
    if (
      !ageConfirmed18Plus &&
      (!guardianConsent || guardianName.trim().length < 2 || !guardianEmail.includes("@"))
    ) {
      setError("Under-18 learners need parent or guardian consent, name, and email.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const profile = await mobileApi.completeProfile(accessToken, {
        display_name: displayName.trim(),
        role: "student",
        curriculum,
        grade_level: gradeLevel.trim() || undefined,
        age_confirmed_18_plus: ageConfirmed18Plus,
        guardian_consent: ageConfirmed18Plus ? false : guardianConsent,
        guardian_name: ageConfirmed18Plus ? undefined : guardianName.trim(),
        guardian_email: ageConfirmed18Plus ? undefined : guardianEmail.trim(),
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
          <Text style={styles.label}>Age and guardian consent</Text>
          <View style={styles.row}>
            <Pressable
              onPress={() => setAgeConfirmed18Plus(true)}
              style={[styles.chip, ageConfirmed18Plus && styles.chipActive]}
            >
              <Text style={[styles.chipText, ageConfirmed18Plus && styles.chipTextActive]}>
                I am 18 or older
              </Text>
            </Pressable>
            <Pressable
              onPress={() => setAgeConfirmed18Plus(false)}
              style={[styles.chip, ageConfirmed18Plus === false && styles.chipActive]}
            >
              <Text
                style={[styles.chipText, ageConfirmed18Plus === false && styles.chipTextActive]}
              >
                I am under 18
              </Text>
            </Pressable>
          </View>

          {ageConfirmed18Plus === false && (
            <>
              <Text style={styles.label}>Parent / Guardian Full Name</Text>
              <TextInput
                value={guardianName}
                onChangeText={setGuardianName}
                placeholder="e.g. Jane Wanjiku"
                placeholderTextColor={colors.textMuted}
                style={styles.input}
              />
              <Text style={styles.label}>Parent / Guardian Email</Text>
              <TextInput
                value={guardianEmail}
                onChangeText={setGuardianEmail}
                autoCapitalize="none"
                keyboardType="email-address"
                placeholder="guardian@example.com"
                placeholderTextColor={colors.textMuted}
                style={styles.input}
              />
              <Pressable
                onPress={() => setGuardianConsent((value) => !value)}
                style={styles.consentRow}
              >
                <View style={[styles.consentBox, guardianConsent && styles.consentBoxActive]}>
                  {guardianConsent ? <Text style={styles.consentCheck}>✓</Text> : null}
                </View>
                <Text style={styles.consentText}>
                  My parent or legal guardian has reviewed and consents to my use of GilaniAI under
                  the Terms of Service and Privacy Policy.
                </Text>
              </Pressable>
            </>
          )}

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
    consentRow: { flexDirection: "row", alignItems: "flex-start", gap: 10, marginTop: 8 },
    consentBox: {
      width: 20,
      height: 20,
      borderWidth: 1,
      borderColor: colors.borderStrong,
      borderRadius: 5,
      alignItems: "center",
      justifyContent: "center",
    },
    consentBoxActive: { backgroundColor: colors.primary, borderColor: colors.primary },
    consentCheck: { color: colors.white, fontSize: 13, fontWeight: "800" },
    consentText: { flex: 1, color: colors.textSecondary, fontSize: 12, lineHeight: 17 },
    button: {
      marginTop: 24,
      backgroundColor: colors.primary,
      borderRadius: 12,
      paddingVertical: 14,
      alignItems: "center",
    },
    buttonText: { color: colors.white, fontSize: 15, fontWeight: "700" },
  });
