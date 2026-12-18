import React, { useRef, useState } from "react";
import { Dimensions, FlatList, Pressable, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { COLORS } from "../theme/colors";

interface WelcomeScreenProps {
  onDone: () => void;
}

const SLIDES = [
  {
    key: "tutor",
    icon: "sparkles" as const,
    title: "Curriculum-Grounded AI Tutor",
    body: "Step-by-step explanations tailored to KNEC KCSE, CBC, IGCSE, KASNEB, and University syllabi — with verified math & chemistry.",
  },
  {
    key: "notes",
    icon: "camera" as const,
    title: "Snap Past Papers & Upload Notes",
    body: "Attach photos of handwritten questions, PDFs, or Word notes and get guided solutions grounded in your study materials.",
  },
  {
    key: "mastery",
    icon: "calendar" as const,
    title: "Practice Quizzes & Study Plans",
    body: "Generate exam-style quizzes, track topic mastery, and stay on schedule with spaced-repetition revision reminders.",
  },
];

const SCREEN_WIDTH = Dimensions.get("window").width;

export function WelcomeScreen({ onDone }: WelcomeScreenProps) {
  const [index, setIndex] = useState(0);
  const listRef = useRef<FlatList<(typeof SLIDES)[number]> | null>(null);

  const handleNext = () => {
    if (index < SLIDES.length - 1) {
      const next = index + 1;
      listRef.current?.scrollToIndex({ index: next, animated: true });
      setIndex(next);
    } else {
      onDone();
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <View style={styles.topBar}>
        <Text style={styles.brand}>GilaniAI</Text>
        <Pressable onPress={onDone}>
          <Text style={styles.skipText}>Skip</Text>
        </Pressable>
      </View>

      <FlatList
        ref={listRef}
        data={SLIDES}
        keyExtractor={(s) => s.key}
        horizontal
        pagingEnabled
        showsHorizontalScrollIndicator={false}
        onMomentumScrollEnd={(e) => {
          const next = Math.round(e.nativeEvent.contentOffset.x / SCREEN_WIDTH);
          setIndex(Math.max(0, Math.min(SLIDES.length - 1, next)));
        }}
        renderItem={({ item }) => (
          <View style={[styles.slide, { width: SCREEN_WIDTH }]}>
            <View style={styles.iconCircle}>
              <Ionicons name={item.icon} size={42} color={COLORS.primary} />
            </View>
            <Text style={styles.title}>{item.title}</Text>
            <Text style={styles.body}>{item.body}</Text>
          </View>
        )}
      />

      <View style={styles.footer}>
        <View style={styles.dots}>
          {SLIDES.map((s, idx) => (
            <View key={s.key} style={[styles.dot, idx === index && styles.dotActive]} />
          ))}
        </View>

        <Pressable onPress={handleNext} style={styles.ctaBtn}>
          <Text style={styles.ctaText}>{index === SLIDES.length - 1 ? "Get Started" : "Next"}</Text>
          <Ionicons name="arrow-forward" size={18} color={COLORS.white} />
        </Pressable>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.bg },
  topBar: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 22,
    paddingVertical: 14,
  },
  brand: { fontSize: 20, fontWeight: "800", color: COLORS.text },
  skipText: { fontSize: 14, fontWeight: "600", color: COLORS.textMuted },
  slide: {
    flex: 1,
    justifyContent: "center",
    alignItems: "center",
    paddingHorizontal: 32,
    gap: 16,
  },
  iconCircle: {
    width: 92,
    height: 92,
    borderRadius: 28,
    backgroundColor: COLORS.primarySoft,
    justifyContent: "center",
    alignItems: "center",
    marginBottom: 8,
  },
  title: {
    fontSize: 24,
    fontWeight: "800",
    color: COLORS.text,
    textAlign: "center",
  },
  body: {
    fontSize: 14,
    lineHeight: 22,
    color: COLORS.textSecondary,
    textAlign: "center",
    maxWidth: 320,
  },
  footer: {
    paddingHorizontal: 24,
    paddingBottom: 28,
    gap: 20,
  },
  dots: {
    flexDirection: "row",
    justifyContent: "center",
    gap: 8,
  },
  dot: {
    width: 8,
    height: 8,
    borderRadius: 999,
    backgroundColor: COLORS.borderStrong,
  },
  dotActive: {
    width: 24,
    backgroundColor: COLORS.primary,
  },
  ctaBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    backgroundColor: COLORS.primary,
    borderRadius: 14,
    paddingVertical: 15,
  },
  ctaText: { fontSize: 16, fontWeight: "700", color: COLORS.white },
});
