import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  BackHandler,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { StatusBar } from "expo-status-bar";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import * as Linking from "expo-linking";
import * as Updates from "expo-updates";
import * as WebBrowser from "expo-web-browser";
import { Ionicons } from "@expo/vector-icons";
import {
  MeProfile,
  mobileApi,
  setOnUnauthorizedHandler,
  setSessionRefreshHandler,
} from "./src/api/client";
import { extractOAuthCallbackFromUrl, extractOAuthSessionFromUrl } from "./src/lib/oauth";
import {
  clearStoredOAuthFlow,
  clearStoredSession,
  getHasSeenWelcome,
  getStoredOAuthFlow,
  getStoredSession,
  setHasSeenWelcome,
  setStoredSession,
} from "./src/lib/session";
import { AdminScreen } from "./src/screens/AdminScreen";
import { DashboardScreen } from "./src/screens/DashboardScreen";
import { LoginScreen } from "./src/screens/LoginScreen";
import { MoreScreen, MoreSection } from "./src/screens/MoreScreen";
import { OnboardingScreen } from "./src/screens/OnboardingScreen";
import { StudyScreen, StudySubTab } from "./src/screens/StudyScreen";
import { TutorScreen } from "./src/screens/TutorScreen";
import { WelcomeScreen } from "./src/screens/WelcomeScreen";
import { ThemeColors } from "./src/theme/colors";
import { ThemeProvider, useTheme } from "./src/theme/ThemeContext";
import { ToastProvider } from "./src/context/ToastContext";

type MainTab = "home" | "tutor" | "study" | "more" | "teacher" | "admin";

function InnerApp() {
  const { colors, isDark } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);

  const [token, setToken] = useState<string | null>(null);
  const [profile, setProfile] = useState<MeProfile | null>(null);
  const [needsOnboarding, setNeedsOnboarding] = useState(false);
  const [authCallbackError, setAuthCallbackError] = useState<string | null>(null);
  const [hasSeenWelcome, setSeenWelcomeState] = useState(true);
  const [initializing, setInitializing] = useState(true);
  const [tab, setTab] = useState<MainTab>("home");
  const [tabHistory, setTabHistory] = useState<MainTab[]>([]);
  const [selectedThreadId, setSelectedThreadId] = useState<string | null>(null);
  const [tutorPrefillPrompt, setTutorPrefillPrompt] = useState<string | null>(null);
  const [studySubTab, setStudySubTab] = useState<StudySubTab>("notes");
  const [moreSection, setMoreSection] = useState<MoreSection>("menu");
  const [unreadCount, setUnreadCount] = useState(0);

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
      const isAdm = profile?.roles?.includes("admin");
      const isTch = profile?.roles?.includes("teacher");
      if (isAdm && tab !== "admin" && tab !== "home") {
        setTab("admin");
        return true;
      }
      if (!isAdm && isTch && tab !== "teacher" && tab !== "home") {
        setTab("teacher");
        return true;
      }
      if (!isAdm && !isTch && tab !== "home") {
        setTab("home");
        return true;
      }
      return false;
    });
    return () => sub.remove();
  }, [token, needsOnboarding, tabHistory, tab, profile]);

  useEffect(() => {
    if (__DEV__ || !Updates.isEnabled) return;
    let active = true;
    (async () => {
      try {
        const result = await Updates.checkForUpdateAsync();
        if (result.isAvailable && active) {
          await Updates.fetchUpdateAsync();
          if (active) {
            await Updates.reloadAsync();
          }
        }
      } catch {
        // Silently ignore offline or transient OTA check errors
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    setOnUnauthorizedHandler(() => {
      lastAuthTokenRef.current = null;
      void clearStoredSession();
      setToken(null);
      setProfile(null);
      setNeedsOnboarding(false);
      setTab("home");
    });
    return () => setOnUnauthorizedHandler(null);
  }, []);

  useEffect(() => {
    setSessionRefreshHandler(async () => {
      const stored = await getStoredSession();
      if (!stored?.refreshToken) return null;
      try {
        const refreshed = await mobileApi.refreshSession(stored.refreshToken);
        await setStoredSession(
          refreshed.access_token,
          refreshed.refresh_token,
          refreshed.expires_in ?? undefined,
        );
        setToken(refreshed.access_token);
        return refreshed.access_token;
      } catch {
        return null;
      }
    });
    return () => setSessionRefreshHandler(null);
  }, []);

  useEffect(() => {
    const dismissOAuthBrowser = () => {
      if (Platform.OS === "android") {
        WebBrowser.dismissBrowser();
      } else {
        WebBrowser.dismissAuthSession();
      }
    };

    const handleIncomingUrl = (url: string | null) => {
      if (!url) return;
      const incomingSession = extractOAuthSessionFromUrl(url);
      if (incomingSession) {
        dismissOAuthBrowser();
        void handleAuthenticated(incomingSession, false);
        return;
      }
      const callback = extractOAuthCallbackFromUrl(url);
      if (callback.code || callback.error) {
        dismissOAuthBrowser();
        void handleOAuthCallback(url);
      }
    };

    Linking.getInitialURL()
      .then(handleIncomingUrl)
      .catch(() => {});
    const sub = Linking.addEventListener("url", (event) => handleIncomingUrl(event.url));
    return () => sub.remove();
    // This listener is intentionally registered once; its handlers use stable refs and setters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      const [saved, seen] = await Promise.all([getStoredSession(), getHasSeenWelcome()]);
      if (!active) return;
      setSeenWelcomeState(seen);
      if (saved) {
        try {
          const me = await mobileApi.getMe(saved.accessToken);
          if (!active) return;
          // A 401 may have refreshed the session transparently while getMe was retried.
          const latest = await getStoredSession();
          const activeToken = latest?.accessToken ?? saved.accessToken;
          setToken(activeToken);
          setProfile(me);
          mobileApi
            .listNotifications(activeToken)
            .then((n) => {
              if (active) setUnreadCount(n.unread_count ?? 0);
            })
            .catch(() => {});
        } catch {
          await clearStoredSession();
        }
      }
      if (active) setInitializing(false);
    })();
    return () => {
      active = false;
    };
  }, []);

  const lastAuthTokenRef = useRef<string | null>(null);

  const handleAuthenticated = async (
    session: {
      access_token: string;
      refresh_token?: string | null;
      expires_in?: number | null;
      is_new_user?: boolean;
    },
    isNewUser = session.is_new_user === true,
  ) => {
    const accessToken = session.access_token;
    if (lastAuthTokenRef.current === accessToken) return;
    lastAuthTokenRef.current = accessToken;
    await clearStoredOAuthFlow();
    await setStoredSession(accessToken, session.refresh_token, session.expires_in ?? undefined);
    setToken(accessToken);
    try {
      const me = await mobileApi.getMe(accessToken);
      setProfile(me);
      setNeedsOnboarding(Boolean(isNewUser || !me.display_name));
      mobileApi
        .listNotifications(accessToken)
        .then((n) => setUnreadCount(n.unread_count ?? 0))
        .catch(() => {});
    } catch {
      setNeedsOnboarding(Boolean(isNewUser));
    }
  };

  const oauthExchangeCodeRef = useRef<string | null>(null);

  const handleOAuthCallback = async (url: string) => {
    const callback = extractOAuthCallbackFromUrl(url);
    if (callback.error) {
      await clearStoredOAuthFlow();
      setAuthCallbackError(callback.error);
      return;
    }
    if (!callback.code || !callback.state) return;
    if (oauthExchangeCodeRef.current === callback.code) return;
    oauthExchangeCodeRef.current = callback.code;

    try {
      const flow = await getStoredOAuthFlow();
      if (!flow || flow.state !== callback.state) {
        throw new Error("Google sign-in could not be verified. Please try again.");
      }
      const session = await mobileApi.exchangeGoogleOAuthCode(
        callback.code,
        callback.state,
        flow.flowSecret,
      );
      await clearStoredOAuthFlow();
      setAuthCallbackError(null);
      await handleAuthenticated(session);
    } catch (error) {
      await clearStoredOAuthFlow();
      setAuthCallbackError(
        error instanceof Error
          ? error.message
          : "Google sign-in could not be completed. Please try again.",
      );
    }
  };

  const handleSignOut = async () => {
    lastAuthTokenRef.current = null;
    if (token) {
      await mobileApi.logout(token).catch(() => {});
    }
    await clearStoredSession();
    setToken(null);
    setProfile(null);
    setNeedsOnboarding(false);
    setUnreadCount(0);
    setTab("home");
  };

  const handleAskTutorWithPrompt = (prompt: string) => {
    setSelectedThreadId(null);
    setTutorPrefillPrompt(prompt);
    navigateToTab("tutor");
  };

  const isAdmin = Boolean(profile?.roles?.includes("admin"));
  const isTeacher = Boolean(profile?.roles?.includes("teacher"));
  const isTeacherOrAdmin = isTeacher || isAdmin;

  return (
    <>
      <StatusBar style={isDark ? "light" : "dark"} />
      {initializing ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={colors.primary} />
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
          <LoginScreen
            onAuthenticated={handleAuthenticated}
            onOAuthCallback={handleOAuthCallback}
            onOAuthCancelled={clearStoredOAuthFlow}
            callbackError={authCallbackError}
          />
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
            {!isTeacherOrAdmin && tab === "home" && (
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
            {!isTeacherOrAdmin && tab === "tutor" && (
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
            {!isTeacherOrAdmin && tab === "study" && (
              <StudyScreen
                accessToken={token}
                initialSubTab={studySubTab}
                onAskTutor={handleAskTutorWithPrompt}
              />
            )}
            {isAdmin && (tab === "home" || tab === "admin") && <AdminScreen accessToken={token} />}
            {isTeacherOrAdmin && (tab === "teacher" || (!isAdmin && tab === "home")) && (
              <MoreScreen
                accessToken={token}
                profile={profile}
                initialSection="teacher"
                onProfileUpdated={setProfile}
                onUnreadCountChange={setUnreadCount}
                onSignOut={handleSignOut}
              />
            )}
            {tab === "more" && (
              <MoreScreen
                accessToken={token}
                profile={profile}
                initialSection={moreSection}
                onProfileUpdated={setProfile}
                onUnreadCountChange={setUnreadCount}
                onSignOut={handleSignOut}
              />
            )}
          </View>

          <View style={styles.tabBar}>
            {(isAdmin
              ? ([
                  ["admin", "Admin", "shield-checkmark-outline", "shield-checkmark"],
                  ["teacher", "Queue", "school-outline", "school"],
                  ["more", "Account", "grid-outline", "grid"],
                ] as const)
              : isTeacher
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
              const active =
                tab === key ||
                (isAdmin && key === "admin" && tab === "home") ||
                (!isAdmin && isTeacher && key === "teacher" && tab === "home");
              return (
                <Pressable
                  key={key}
                  onPress={() => {
                    if (key === "more") setMoreSection("menu");
                    navigateToTab(key);
                  }}
                  style={styles.tabItem}
                >
                  <View style={styles.iconWrap}>
                    <Ionicons
                      name={active ? iconOn : iconOff}
                      size={20}
                      color={active ? colors.primary : colors.textMuted}
                    />
                    {key === "more" && unreadCount > 0 && <View style={styles.unreadDot} />}
                  </View>
                  <Text style={[styles.tabLabel, active && styles.tabLabelActive]}>{label}</Text>
                </Pressable>
              );
            })}
          </View>
        </SafeAreaView>
      )}
    </>
  );
}

export default function App() {
  return (
    <SafeAreaProvider>
      <ThemeProvider>
        <ToastProvider>
          <InnerApp />
        </ToastProvider>
      </ThemeProvider>
    </SafeAreaProvider>
  );
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    safe: { flex: 1, backgroundColor: colors.surface },
    center: {
      flex: 1,
      justifyContent: "center",
      alignItems: "center",
      backgroundColor: colors.bg,
    },
    body: { flex: 1, backgroundColor: colors.bg },
    tabBar: {
      flexDirection: "row",
      backgroundColor: colors.surface,
      borderTopWidth: 1,
      borderTopColor: colors.border,
      paddingVertical: 6,
    },
    tabItem: { flex: 1, alignItems: "center", gap: 2, paddingVertical: 4 },
    iconWrap: { position: "relative" },
    unreadDot: {
      position: "absolute",
      top: -2,
      right: -4,
      width: 8,
      height: 8,
      borderRadius: 999,
      backgroundColor: colors.primary,
    },
    tabLabel: { fontSize: 11, fontWeight: "600", color: colors.textMuted },
    tabLabelActive: { color: colors.primary, fontWeight: "700" },
  });
