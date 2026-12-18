import React, { useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { MeProfile, mobileApi } from "../api/client";
import { COLORS } from "../theme/colors";

interface OnboardingScreenProps {
  accessToken: string;
  initialName?: string | null;
  onCompleted: (profile: MeProfile) => void;
}

const CURRICULA = ["KNEC KCSE", "CBC", "IGCSE", "University", "KASNEB"];

export function OnboardingScreen({ accessToken, initialName, onCompleted }: OnboardingScreenProps) {
  const [displayName, setDisplayName] = useState(initialName || "");
  const [role, setRole] = useState<"student" | "teacher">("student");
  const [curriculum, setCurriculum] = useState("KNEC KCSE");
  const [gradeLevel, setGradeLevel] = useState("Form 4");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    if (!displayName.trim()) {
      setError("Please enter your name.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const profile = await mobileApi.completeProfile(accessToken, {
        display_name: displayName.trim(),
        role,
        curriculum: role === "student" ? curriculum : undefined,
        grade_level: role === "student" ? gradeLevel.trim() || undefined : undefined,
        age_confirmed_18_plus: true,
      });
      onCompleted(profile);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save your profile.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <ScrollView contentContainerStyle={styles.container}>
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
          placeholderTextColor="#94a3b8"
          style={styles.input}
        />

        <Text style={styles.label}>I am a</Text>
        <View style={styles.row}>
          {(["student", "teacher"] as const).map((r) => (
            <Pressable
              key={r}
              onPress={() => setRole(r)}
              style={[styles.chip, role === r && styles.chipActive]}
            >
              <Text style={[styles.chipText, role === r && styles.chipTextActive]}>
                {r === "student" ? "Student" : "Teacher"}
              </Text>
            </Pressable>
          ))}
        </View>

        {role === "student" && (
          <>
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
              placeholderTextColor="#94a3b8"
              style={styles.input}
            />
          </>
        )}

        <Pressable
          onPress={handleSubmit}
          disabled={saving}
          style={[styles.button, saving && { opacity: 0.7 }]}
        >
          {saving ? (
            <ActivityIndicator color={COLORS.white} />
          ) : (
            <Text style={styles.buttonText}>Continue to GilaniAI</Text>
          )}
        </Pressable>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.bg },
  container: { padding: 20, gap: 8 },
  title: { fontSize: 24, fontWeight: "800", color: COLORS.text, marginTop: 8 },
  subtitle: { fontSize: 13, color: COLORS.textSecondary, marginBottom: 12 },
  error: {
    backgroundColor: COLORS.dangerSoft,
    color: COLORS.danger,
    padding: 10,
    borderRadius: 10,
    fontSize: 12,
  },
  label: {
    fontSize: 12,
    fontWeight: "700",
    color: COLORS.textSecondary,
    marginTop: 10,
  },
  input: {
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 14,
    color: COLORS.text,
  },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: {
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    borderRadius: 999,
    paddingHorizontal: 14,
    paddingVertical: 8,
  },
  chipActive: {
    backgroundColor: COLORS.primarySoft,
    borderColor: COLORS.primary,
  },
  chipText: { fontSize: 13, fontWeight: "600", color: COLORS.textSecondary },
  chipTextActive: { color: COLORS.primary },
  button: {
    marginTop: 24,
    backgroundColor: COLORS.primary,
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: "center",
  },
  buttonText: { color: COLORS.white, fontSize: 15, fontWeight: "700" },
});
