import React, { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";
import { Animated, Pressable, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { useTheme } from "../theme/ThemeContext";

type ToastKind = "success" | "error" | "info";

interface ToastItem {
  id: number;
  kind: ToastKind;
  message: string;
}

interface ToastContextValue {
  success: (message: string) => void;
  error: (message: string) => void;
  info: (message: string) => void;
}

const ToastContext = createContext<ToastContextValue>({
  success: () => {},
  error: () => {},
  info: () => {},
});

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const [toast, setToast] = useState<ToastItem | null>(null);
  const opacity = useRef(new Animated.Value(0)).current;
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const nextIdRef = useRef(1);

  const hide = useCallback(() => {
    Animated.timing(opacity, {
      toValue: 0,
      duration: 160,
      useNativeDriver: true,
    }).start(() => {
      setToast(null);
    });
  }, [opacity]);

  const show = useCallback(
    (kind: ToastKind, message: string) => {
      if (!message) return;
      if (timerRef.current) clearTimeout(timerRef.current);
      const id = nextIdRef.current++;
      setToast({ id, kind, message });
      opacity.setValue(0);
      Animated.timing(opacity, {
        toValue: 1,
        duration: 180,
        useNativeDriver: true,
      }).start();
      timerRef.current = setTimeout(() => {
        hide();
      }, 2800);
    },
    [hide, opacity],
  );

  const value = useMemo<ToastContextValue>(
    () => ({
      success: (msg) => show("success", msg),
      error: (msg) => show("error", msg),
      info: (msg) => show("info", msg),
    }),
    [show],
  );

  const bgColor =
    toast?.kind === "error"
      ? colors.danger
      : toast?.kind === "info"
        ? colors.primaryDark
        : colors.success;

  const iconName =
    toast?.kind === "error"
      ? "alert-circle"
      : toast?.kind === "info"
        ? "information-circle"
        : "checkmark-circle";

  return (
    <ToastContext.Provider value={value}>
      <View style={styles.root}>
        {children}
        {toast ? (
          <Animated.View
            pointerEvents="box-none"
            style={[
              styles.container,
              {
                top: Math.max(insets.top, 12) + 8,
                opacity,
              },
            ]}
          >
            <Pressable onPress={hide} style={[styles.pill, { backgroundColor: bgColor }]}>
              <Ionicons name={iconName} size={18} color={colors.white} />
              <Text style={[styles.text, { color: colors.white }]} numberOfLines={3}>
                {toast.message}
              </Text>
            </Pressable>
          </Animated.View>
        ) : null}
      </View>
    </ToastContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useToast() {
  return useContext(ToastContext);
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  container: {
    position: "absolute",
    left: 16,
    right: 16,
    zIndex: 9999,
    alignItems: "center",
  },
  pill: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingHorizontal: 14,
    paddingVertical: 11,
    borderRadius: 14,
    shadowColor: "#000",
    shadowOpacity: 0.2,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 4 },
    elevation: 8,
    maxWidth: 460,
  },
  text: {
    fontSize: 13.5,
    fontWeight: "600",
    flexShrink: 1,
    lineHeight: 18,
  },
});
