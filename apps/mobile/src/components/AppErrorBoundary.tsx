import React from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

interface AppErrorBoundaryProps {
  children: React.ReactNode;
  colors: ThemeColors;
}

interface AppErrorBoundaryState {
  hasError: boolean;
}

class ErrorBoundary extends React.Component<AppErrorBoundaryProps, AppErrorBoundaryState> {
  state: AppErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): AppErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    // Keep diagnostics local; do not log tokens, request headers or user content.
    console.error("GilaniAI mobile render error:", error.message, info.componentStack);
  }

  private retry = () => {
    this.setState({ hasError: false });
  };

  render() {
    if (this.state.hasError) {
      const { colors } = this.props;
      return (
        <View style={[styles.container, { backgroundColor: colors.bg }]}>
          <Text accessibilityRole="header" style={[styles.title, { color: colors.text }]}>
            Something went wrong
          </Text>
          <Text style={[styles.description, { color: colors.textSecondary }]}>
            The screen could not be displayed. Retry to reload the app interface.
          </Text>
          <Pressable
            accessibilityRole="button"
            onPress={this.retry}
            style={[styles.button, { backgroundColor: colors.primary }]}
          >
            <Text style={[styles.buttonText, { color: colors.white }]}>Try again</Text>
          </Pressable>
        </View>
      );
    }
    return this.props.children;
  }
}

export function AppErrorBoundary({ children }: { children: React.ReactNode }) {
  const { colors } = useTheme();
  return <ErrorBoundary colors={colors}>{children}</ErrorBoundary>;
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    justifyContent: "center",
    alignItems: "center",
    padding: 28,
    gap: 14,
  },
  title: { fontSize: 20, fontWeight: "800" },
  description: {
    fontSize: 14,
    lineHeight: 21,
    textAlign: "center",
  },
  button: {
    minWidth: 150,
    alignItems: "center",
    borderRadius: 12,
    paddingVertical: 12,
    paddingHorizontal: 22,
  },
  buttonText: { fontWeight: "700" },
});
