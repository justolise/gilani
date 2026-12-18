import React, { useEffect, useState } from "react";
import { ActivityIndicator, BackHandler, Pressable, StyleSheet, Text, View } from "react-native";
import { StatusBar } from "expo-status-bar";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { MeProfile, mobileApi, setOnUnauthorizedHandler } from "./src/api/client";
import {
  clearStoredToken,
  getHasSeenWelcome,
  getStoredToken,
  setHasSeenWelcome,
  setStoredToken,
} from "./src/lib/session";
import { DashboardScreen } from "./src/screens/DashboardScreen";
import { LoginScreen } from "./src/screens/LoginScreen";
import { MoreScreen, MoreSection } from "./src/screens/MoreScreen";
import { OnboardingScreen } from "./src/screens/OnboardingScreen";
import { StudyScreen, StudySubTab } from "./src/screens/StudyScreen";
import { TutorScreen } from "./src/screens/TutorScreen";
import { WelcomeScreen } from "./src/screens/WelcomeScreen";
import { COLORS } from "./src/theme/colors";

type MainTab = "home" | "tutor" | "study" | "more" | "teacher";

export default function App() {
  const [token, setToken] = useState<string | null>(null);
  const [profile, setProfile] = useState<MeProfile | null>(null);
  const [needsOnboarding, setNeedsOnboarding] = useState(false);
  const [hasSeenWelcome, setSeenWelcomeState] = useState(true);
  const [initializing, setInitializing] = useState(true);
  const [tab, setTab] = useState<MainTab>("home");
  const [tabHistory, setTabHistory] = useState<MainTab[]>([]);
  const [selectedThreadId, setSelectedThreadId] = useState<string | null>(null);
  const [tutorPrefillPrompt, setTutorPrefillPrompt] = useState<string | null>(null);
  const [studySubTab, setStudySubTab] = useState<StudySubTab>("notes");
  const [moreSection, setMoreSection] = useState<MoreSection>("menu");

  const navigateToTab = (next: MainTab) => {
    setTab((current) => {
      if (current !== next) {
        setTabHistory((hist) => [...hist.slice(-10), current]);
      }
      return next;
    });
  };

  useEffect(() => {
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      if (!token || needsOnboarding) return false;
      if (tabHistory.length > 0) {
        const prev = tabHistory[tabHistory.length - 1];
        setTabHistory((hist) => hist.slice(0, -1));
        setTab(prev);
        return true;
      }
      const isTeacher = profile?.roles?.includes("teacher") || profile?.roles?.includes("admin");
      if (isTeacher && tab !== "teacher" && tab !== "home") {
        setTab("teacher");
        return true;
      }
      if (!isTeacher && tab !== "home") {
        setTab("home");
        return true;
      }
      return false;
    });
    return () => sub.remove();
  }, [token, needsOnboarding, tabHistory, tab, profile]);

  useEffect(() => {
    setOnUnauthorizedHandler(() => {
      clearStoredToken();
      setToken(null);
      setProfile(null);
      setNeedsOnboarding(false);
      setTab("home");
    });
    return () => setOnUnauthorizedHandler(null);
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      const [saved, seen] = await Promise.all([getStoredToken(), getHasSeenWelcome()]);
      if (!active) return;
      setSeenWelcomeState(seen);
      if (saved) {
        try {
          const me = await mobileApi.getMe(saved);
          if (!active) return;
          setToken(saved);
          setProfile(me);
        } catch {
          await clearStoredToken();
        }
      }
      if (active) setInitializing(false);
    })();
    return () => {
      active = false;
    };
  }, []);

  const handleAuthenticated = async (accessToken: string, isNewUser?: boolean) => {
    await setStoredToken(accessToken);
    setToken(accessToken);
    try {
      const me = await mobileApi.getMe(accessToken);
      setProfile(me);
      setNeedsOnboarding(Boolean(isNewUser || !me.display_name));
    } catch {
      setNeedsOnboarding(Boolean(isNewUser));
    }
  };

  const handleSignOut = async () => {
    if (token) {
      await mobileApi.logout(token).catch(() => {});
    }
    await clearStoredToken();
    setToken(null);
    setProfile(null);
    setNeedsOnboarding(false);
    setTab("home");
  };

  const handleAskTutorWithPrompt = (prompt: string) => {
    setSelectedThreadId(null);
    setTutorPrefillPrompt(prompt);
    navigateToTab("tutor");
  };

  return (
    <SafeAreaProvider>
      <StatusBar style="dark" />
      {initializing ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={COLORS.primary} />
        </View>
      ) : !token ? (
        !hasSeenWelcome ? (
          <WelcomeScreen
            onDone={() => {
              setSeenWelcomeState(true);
              void setHasSeenWelcome();
            }}
          />
        ) : (
          <LoginScreen onAuthenticated={handleAuthenticated} />
        )
      ) : needsOnboarding ? (
        <OnboardingScreen
          accessToken={token}
          initialName={profile?.display_name}
          onCompleted={(updated) => {
            setProfile(updated);
            setNeedsOnboarding(false);
          }}
        />
      ) : (
        <SafeAreaView style={styles.safe} edges={["top", "bottom"]}>
          <View style={styles.body}>
            {!profile?.roles?.includes("teacher") &&
              !profile?.roles?.includes("admin") &&
              tab === "home" && (
                <DashboardScreen
                  accessToken={token}
                  profile={profile}
                  onOpenTutor={(threadId) => {
                    setSelectedThreadId(threadId ?? null);
                    navigateToTab("tutor");
                  }}
                  onOpenStudyTab={(sub) => {
                    setStudySubTab(sub);
                    navigateToTab("study");
                  }}
                  onOpenMoreTab={(sec) => {
                    setMoreSection(sec);
                    navigateToTab("more");
                  }}
                />
              )}
            {!profile?.roles?.includes("teacher") &&
              !profile?.roles?.includes("admin") &&
              tab === "tutor" && (
                <TutorScreen
                  accessToken={token}
                  initialThreadId={selectedThreadId}
                  prefillPrompt={tutorPrefillPrompt}
                  onConsumedPrefill={() => setTutorPrefillPrompt(null)}
                  onOpenBilling={() => {
                    setMoreSection("billing");
                    navigateToTab("more");
                  }}
                />
              )}
            {!profile?.roles?.includes("teacher") &&
              !profile?.roles?.includes("admin") &&
              tab === "study" && (
                <StudyScreen
                  accessToken={token}
                  initialSubTab={studySubTab}
                  onAskTutor={handleAskTutorWithPrompt}
                />
              )}
            {(profile?.roles?.includes("teacher") || profile?.roles?.includes("admin")) &&
              (tab === "home" || tab === "teacher") && (
                <MoreScreen
                  accessToken={token}
                  profile={profile}
                  initialSection="teacher"
                  onProfileUpdated={setProfile}
                  onSignOut={handleSignOut}
                />
              )}
            {tab === "more" && (
              <MoreScreen
                accessToken={token}
                profile={profile}
                initialSection={moreSection}
                onProfileUpdated={setProfile}
                onSignOut={handleSignOut}
              />
            )}
          </View>

          <View style={styles.tabBar}>
            {(profile?.roles?.includes("teacher") || profile?.roles?.includes("admin")
              ? ([
                  ["teacher", "Queue", "school-outline", "school"],
                  ["more", "Account", "grid-outline", "grid"],
                ] as const)
              : ([
                  ["home", "Home", "home-outline", "home"],
                  ["tutor", "Tutor", "sparkles-outline", "sparkles"],
                  ["study", "Study", "book-outline", "book"],
                  ["more", "More", "grid-outline", "grid"],
                ] as const)
            ).map(([key, label, iconOff, iconOn]) => {
              const active = tab === key || (key === "teacher" && tab === "home");
              return (
                <Pressable
                  key={key}
                  onPress={() => {
                    if (key === "more") setMoreSection("menu");
                    navigateToTab(key);
                  }}
                  style={styles.tabItem}
                >
                  <Ionicons
                    name={active ? iconOn : iconOff}
                    size={20}
                    color={active ? COLORS.primary : COLORS.textMuted}
                  />
                  <Text style={[styles.tabLabel, active && styles.tabLabelActive]}>{label}</Text>
                </Pressable>
              );
            })}
          </View>
        </SafeAreaView>
      )}
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.surface },
  center: { flex: 1, justifyContent: "center", alignItems: "center" },
  body: { flex: 1, backgroundColor: COLORS.bg },
  tabBar: {
    flexDirection: "row",
    backgroundColor: COLORS.surface,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
    paddingVertical: 6,
  },
  tabItem: { flex: 1, alignItems: "center", gap: 2, paddingVertical: 4 },
  tabLabel: { fontSize: 11, fontWeight: "600", color: COLORS.textMuted },
  tabLabelActive: { color: COLORS.primary, fontWeight: "700" },
});
