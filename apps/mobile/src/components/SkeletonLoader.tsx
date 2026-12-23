import React, { useEffect, useRef } from "react";
import { Animated, StyleSheet, View } from "react-native";
import { useTheme } from "../theme/ThemeContext";

export function SkeletonCard({ lines = 3 }: { lines?: number }) {
  const { colors } = useTheme();
  const opacity = useRef(new Animated.Value(0.45)).current;

  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(opacity, { toValue: 0.9, duration: 700, useNativeDriver: true }),
        Animated.timing(opacity, { toValue: 0.45, duration: 700, useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [opacity]);

  return (
    <Animated.View
      style={[
        styles.card,
        {
          backgroundColor: colors.surface,
          borderColor: colors.border,
          opacity,
        },
      ]}
    >
      <View style={[styles.titleBar, { backgroundColor: colors.surfaceMuted }]} />
      {Array.from({ length: lines }).map((_, idx) => (
        <View
          key={idx}
          style={[
            styles.lineBar,
            {
              backgroundColor: colors.surfaceMuted,
              width: idx === lines - 1 ? "62%" : "100%",
            },
          ]}
        />
      ))}
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  card: {
    borderWidth: 1,
    borderRadius: 14,
    padding: 14,
    gap: 10,
  },
  titleBar: {
    height: 16,
    width: "55%",
    borderRadius: 8,
  },
  lineBar: {
    height: 12,
    borderRadius: 6,
  },
});
