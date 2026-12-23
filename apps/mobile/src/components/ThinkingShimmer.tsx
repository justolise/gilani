import React, { useEffect, useRef } from "react";
import { Animated, Easing, StyleSheet, Text, View } from "react-native";
import { ThemeColors } from "../theme/colors";

interface ThinkingShimmerProps {
  label: string;
  colors: ThemeColors;
}

export function ThinkingShimmer({ label, colors }: ThinkingShimmerProps) {
  const pulse = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    const animation = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, {
          toValue: 1,
          duration: 900,
          easing: Easing.inOut(Easing.ease),
          useNativeDriver: true,
        }),
        Animated.timing(pulse, {
          toValue: 0,
          duration: 900,
          easing: Easing.inOut(Easing.ease),
          useNativeDriver: true,
        }),
      ]),
    );
    animation.start();
    return () => animation.stop();
  }, [pulse]);

  const opacity = pulse.interpolate({
    inputRange: [0, 1],
    outputRange: [0.42, 1],
  });

  return (
    <View style={styles.row} accessibilityLiveRegion="polite">
      <Animated.View
        style={[
          styles.dot,
          {
            backgroundColor: colors.primary,
            opacity,
          },
        ]}
      />
      <Animated.Text style={[styles.text, { color: colors.textSecondary, opacity }]}>
        {label}
      </Animated.Text>
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: "transparent",
  },
  dot: {
    width: 7,
    height: 7,
    borderRadius: 999,
  },
  text: {
    fontSize: 13.5,
    fontWeight: "600",
    fontStyle: "italic",
  },
});
