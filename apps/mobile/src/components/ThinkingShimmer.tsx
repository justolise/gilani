import React, { useEffect, useRef } from "react";
import { Animated } from "react-native";
import { ThemeColors } from "../theme/colors";

interface ThinkingShimmerProps {
  label: string;
  colors: ThemeColors;
}

export function ThinkingShimmer({ label, colors }: ThinkingShimmerProps) {
  const opacity = useRef(new Animated.Value(0.45)).current;

  useEffect(() => {
    const animation = Animated.loop(
      Animated.sequence([
        Animated.timing(opacity, {
          toValue: 1,
          duration: 850,
          useNativeDriver: true,
        }),
        Animated.timing(opacity, {
          toValue: 0.45,
          duration: 850,
          useNativeDriver: true,
        }),
      ]),
    );
    animation.start();
    return () => animation.stop();
  }, [opacity]);

  return (
    <Animated.Text
      accessibilityLiveRegion="polite"
      style={{ opacity, color: colors.primaryDark, fontSize: 13, fontWeight: "600" }}
    >
      {label}
    </Animated.Text>
  );
}
