import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  AppState,
  BackHandler,
  Keyboard,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { StatusBar } from "expo-status-bar";
import { KeyboardProvider } from "react-native-keyboard-controller";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import * as Linking from "expo-linking";
import * as Updates from "expo-updates";
import { Ionicons } from "@expo/vector-icons";
import {
  MeProfile,
  mobileApi,
  setOnNetworkStatusHandler,
  setOnTokenRefreshedHandler,
  setOnUnauthorizedHandler,
} from "./src/api/client";
import { extractAuthorizationCodeFromUrl, extractOAuthErrorFromUrl } from "./src/lib/oauth";
import { ApiClientError, getFriendlyErrorMessage } from "./src/lib/errors";
import {
  clearStoredOAuthCodeVerifier,
  clearStoredToken,
  getHasSeenWelcome,
  getStoredOAuthCodeVerifier,
  getStoredToken,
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
import { AppErrorBoundary } from "./src/components/AppErrorBoundary";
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
  const [sessionRecovery, setSessionRecovery] = useState(false);
  const [authCallbackError, setAuthCallbackError] = useState<string | null>(null);
  const [hasSeenWelcome, setSeenWelcomeState] = useState(true);
  const [initializing, setInitializing] = useState(true);
  const [authenticating, setAuthenticating] = useState(false);
  const [tab, setTab] = useState<MainTab>("home");
  const [visitedTabs, setVisitedTabs] = useState<Set<MainTab>>(() => new Set(["home"]));
  const [tabHistory, setTabHistory] = useState<MainTab[]>([]);
  const [selectedThreadId, setSelectedThreadId] = useState<string | null>(null);
  const [tutorPrefillPrompt, setTutorPrefillPrompt] = useState<string | null>(null);
  const [studySubTab, setStudySubTab] = useState<StudySubTab>("notes");
  const [moreSection, setMoreSection] = useState<MoreSection>("menu");
  const [unreadCount, setUnreadCount] = useState(0);
  const [keyboardVisible, setKeyboardVisible] = useState(false);

  useEffect(() => {
    const sub = AppState.addEventListener("change", (nextState) => {
      if (nextState !== "active" || !token) return;
      void (async () => {
        const currentToken = (await getStoredToken()) || token;
        try {
          const me = await mobileApi.getMe(currentToken);
          setProfile(me);
          setSessionRecovery(false);
        } catch {
          // 401 without a valid refresh token triggers onUnauthorizedHandler automatically.
        }
      })();
    });
    return () => sub.remove();
  }, [token]);

  useEffect(() => {
    const showEvent = Platform.OS === "ios" ? "keyboardWillShow" : "keyboardDidShow";
    const hideEvent = Platform.OS === "ios" ? "keyboardWillHide" : "keyboardDidHide";
    const showSub = Keyboard.addListener(showEvent, () => setKeyboardVisible(true));
    const hideSub = Keyboard.addListener(hideEvent, () => setKeyboardVisible(false));
    return () => {
      showSub.remove();
      hideSub.remove();
    };
  }, []);
  const [isOffline, setIsOffline] = useState(false);

  const navigateToTab = (next: MainTab) => {
    setVisitedTabs((visited) => (visited.has(next) ? visited : new Set([...visited, next])));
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
    if (!token || needsOnboarding) {
      if (!token) setUnreadCount(0);
      return;
    }
    let active = true;
    mobileApi
      .listNotifications(token)
      .then((result) => {
        if (active) setUnreadCount(result.unread_count ?? 0);
      })
      .catch(() => {
        // The badge can recover when the notifications section loads.
      });
    return () => {
      active = false;
    };
  }, [token, needsOnboarding]);

  useEffect(() => {
    if (__DEV__ || !Updates.isEnabled) return;
    let active = true;
    (async () => {
      try {
        const result = await Updates.checkForUpdateAsync();
        if (result.isAvailable && active) {
          await Updates.fetchUpdateAsync();
          // Do not reload during startup or an OAuth callback. Expo applies this
          // update on the next normal app launch.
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
      clearStoredToken();
      setToken(null);
      setProfile(null);
      setNeedsOnboarding(false);
      setSessionRecovery(false);
      setVisitedTabs(new Set(["home"]));
      setTab("home");
    });
    setOnTokenRefreshedHandler(setToken);
    setOnNetworkStatusHandler(setIsOffline);
    return () => {
      setOnUnauthorizedHandler(null);
      setOnTokenRefreshedHandler(null);
      setOnNetworkStatusHandler(null);
    };
  }, []);

  useEffect(() => {
    const handleIncomingUrl = (url: string | null) => {
      if (!url) {
        console.warn("[OAUTH_DIAG] Callback handler received an empty URL");
        return;
      }
      let callbackPath = "unparseable URL";
      try {
        const parsedUrl = new URL(url);
        callbackPath = `${parsedUrl.protocol}//${parsedUrl.host}${parsedUrl.pathname}`;
      } catch {
        // Never print callback query parameters; they may contain OAuth credentials.
      }
      console.warn("[OAUTH_DIAG] Incoming callback:", callbackPath);

      const oauthError = extractOAuthErrorFromUrl(url);
      console.warn("[OAUTH_DIAG] OAuth error present:", Boolean(oauthError));
      if (oauthError) {
        setAuthCallbackError(oauthError);
        void clearStoredOAuthCodeVerifier();
        return;
      }
      const code = extractAuthorizationCodeFromUrl(url);
      console.warn("[OAUTH_DIAG] Authorization code present:", Boolean(code));
      if (!code) return;

      void (async () => {
        const verifier = await getStoredOAuthCodeVerifier();
        console.warn("[OAUTH_DIAG] PKCE verifier found:", Boolean(verifier));
        if (!verifier) {
          setAuthCallbackError("The Google sign-in session expired. Please start sign-in again.");
          return;
        }
        try {
          setAuthenticating(true);
          console.warn("[OAUTH_DIAG] Starting Google OAuth code exchange");
          const session = await mobileApi.exchangeGoogleOAuthCode(code, verifier);
          await clearStoredOAuthCodeVerifier();
          await handleAuthenticated(
            session.access_token,
            session.refresh_token,
            session.is_new_user,
          );
        } catch (error) {
          setAuthenticating(false);
          setAuthCallbackError(
            getFriendlyErrorMessage(error, "Google sign-in could not be completed."),
          );
        }
      })();
    };

    Linking.getInitialURL()
      .then((url) => {
        console.warn("[OAUTH_DIAG] Initial URL available:", Boolean(url));
        handleIncomingUrl(url);
      })
      .catch(() => {
        console.warn("[OAUTH_DIAG] Failed to read initial URL");
      });
    const sub = Linking.addEventListener("url", (event) => {
      console.warn("[OAUTH_DIAG] React Native URL event received");
      handleIncomingUrl(event.url);
    });
    return () => sub.remove();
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
          setToken((await getStoredToken()) || saved);
          setProfile(me);
          setNeedsOnboarding(!me.onboarding_completed || !me.display_name);
          setSessionRecovery(false);
          mobileApi
            .listNotifications(saved)
            .then((n) => {
              if (active) setUnreadCount(n.unread_count ?? 0);
            })
            .catch(() => {});
        } catch (error) {
          const transient =
            error instanceof TypeError ||
            (error instanceof ApiClientError &&
              (error.status === 0 ||
                error.status === 408 ||
                error.status === 429 ||
                error.status >= 500));
          if (transient) {
            setToken((await getStoredToken()) || saved);
            setSessionRecovery(true);
          } else {
            await clearStoredToken();
          }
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
    accessToken: string,
    refreshToken: string,
    isNewUser?: boolean,
  ) => {
    if (lastAuthTokenRef.current === accessToken) return;
    lastAuthTokenRef.current = accessToken;
    setAuthenticating(true);
    const authStartedAt = Date.now();
    try {
      const storageStartedAt = Date.now();
      await setStoredSession(accessToken, refreshToken);
      console.warn("[AUTH_DIAG] Session saved in", Date.now() - storageStartedAt, "ms");

      const profileStartedAt = Date.now();
      const me = await mobileApi.getMe(accessToken);
      console.warn("[AUTH_DIAG] Profile loaded in", Date.now() - profileStartedAt, "ms");

      setProfile(me);
      setNeedsOnboarding(Boolean(isNewUser || !me.onboarding_completed || !me.display_name));
      setSessionRecovery(false);
      setAuthCallbackError(null);
      setToken(accessToken);
      console.warn("[AUTH_DIAG] Authentication completed in", Date.now() - authStartedAt, "ms");

      mobileApi
        .listNotifications(accessToken)
        .then((n) => setUnreadCount(n.unread_count ?? 0))
        .catch(() => {});
    } catch (error) {
      const transient =
        error instanceof TypeError ||
        (error instanceof ApiClientError &&
          (error.status === 0 ||
            error.status === 408 ||
            error.status === 429 ||
            error.status >= 500));
      if (transient) {
        setToken(accessToken);
        setSessionRecovery(true);
        return;
      }
      lastAuthTokenRef.current = null;
      await clearStoredToken();
      throw error;
    } finally {
      setAuthenticating(false);
    }
  };

  const handleSignOut = async () => {
    lastAuthTokenRef.current = null;
    if (token) {
      await mobileApi.logout(token).catch(() => {});
    }
    await clearStoredToken();
    setToken(null);
    setProfile(null);
    setNeedsOnboarding(false);
    setSessionRecovery(false);
    setVisitedTabs(new Set(["home"]));
    setUnreadCount(0);
    setTab("home");
  };

  const retrySessionRecovery = async () => {
    if (!token) return;
    try {
      const me = await mobileApi.getMe(token);
      setProfile(me);
      setNeedsOnboarding(!me.onboarding_completed || !me.display_name);
      setSessionRecovery(false);
      setAuthCallbackError(null);
    } catch {
      setSessionRecovery(true);
    }
  };

  const handleAskTutorWithPrompt = (prompt: string) => {
    setSelectedThreadId(null);
    setTutorPrefillPrompt(prompt);
    navigateToTab("tutor");
  };

  const isAdmin = Boolean(profile?.roles?.includes("admin"));
  const isTeacher = Boolean(profile?.roles?.includes("teacher"));
  const isTeacherOrAdmin = isTeacher || isAdmin;
  const renderCachedPane = (
    key: MainTab,
    active: boolean,
    content: React.ReactNode,
    hasVisited = visitedTabs.has(key),
  ) =>
    hasVisited ? (
      <View key={key} style={[styles.screenPane, !active && styles.hiddenScreen]}>
        {content}
      </View>
    ) : null;

  return (
    <>
      <StatusBar style={isDark ? "light" : "dark"} />
      {initializing ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={colors.primary} />
        </View>
      ) : authenticating ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={colors.primary} />
          <Text style={styles.authenticatingText}>Loading your workspace…</Text>
          <Text style={{ fontSize: 13, color: colors.textMuted, marginTop: 4 }}>
            Preparing your study space
          </Text>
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
          <LoginScreen onAuthenticated={handleAuthenticated} initialError={authCallbackError} />
        )
      ) : sessionRecovery ? (
        <View style={styles.recovery}>
          <Text style={styles.recoveryTitle}>Connection needed</Text>
          <Text style={styles.recoveryText}>
            Your sign-in is saved, but GilaniAI could not load your profile. Check your connection
            and try again.
          </Text>
          <Pressable onPress={retrySessionRecovery} style={styles.recoveryButton}>
            <Text style={styles.recoveryButtonText}>Retry</Text>
          </Pressable>
          <Pressable onPress={handleSignOut} style={styles.recoverySecondary}>
            <Text style={styles.recoverySecondaryText}>Sign out</Text>
          </Pressable>
        </View>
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
          {isOffline ? (
            <View style={styles.offlineBanner}>
              <Ionicons name="cloud-offline-outline" size={16} color={colors.warning} />
              <Text style={styles.offlineText}>
                Connection issue — check your internet and try again.
              </Text>
              <Pressable onPress={() => setIsOffline(false)} hitSlop={8}>
                <Ionicons name="close" size={16} color={colors.textMuted} />
              </Pressable>
            </View>
          ) : null}
          <View style={styles.body}>
            {!isTeacherOrAdmin &&
              renderCachedPane(
                "home",
                tab === "home",
                <DashboardScreen
                  accessToken={token}
                  profile={profile}
                  unreadCount={unreadCount}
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
                />,
              )}
            {!isTeacherOrAdmin &&
              renderCachedPane(
                "tutor",
                tab === "tutor",
                <TutorScreen
                  accessToken={token}
                  isActive={tab === "tutor"}
                  initialThreadId={selectedThreadId}
                  prefillPrompt={tutorPrefillPrompt}
                  onConsumedPrefill={() => setTutorPrefillPrompt(null)}
                  onOpenBilling={() => {
                    setMoreSection("billing");
                    navigateToTab("more");
                  }}
                />,
              )}
            {!isTeacherOrAdmin &&
              renderCachedPane(
                "study",
                tab === "study",
                <StudyScreen
                  accessToken={token}
                  isActive={tab === "study"}
                  initialSubTab={studySubTab}
                  onAskTutor={handleAskTutorWithPrompt}
                />,
              )}
            {isAdmin &&
              renderCachedPane(
                "home",
                tab === "home" || tab === "admin",
                <AdminScreen accessToken={token} />,
              )}
            {isTeacherOrAdmin &&
              renderCachedPane(
                "teacher",
                tab === "teacher" || (!isAdmin && tab === "home"),
                <MoreScreen
                  accessToken={token}
                  profile={profile}
                  isActive={tab === "teacher" || (!isAdmin && tab === "home")}
                  initialSection="teacher"
                  onProfileUpdated={setProfile}
                  onUnreadCountChange={setUnreadCount}
                  onSignOut={handleSignOut}
                />,
                isAdmin
                  ? visitedTabs.has("teacher")
                  : visitedTabs.has("home") || visitedTabs.has("teacher"),
              )}
            {renderCachedPane(
              "more",
              tab === "more",
              <MoreScreen
                accessToken={token}
                profile={profile}
                isActive={tab === "more"}
                initialSection={moreSection}
                onProfileUpdated={setProfile}
                onUnreadCountChange={setUnreadCount}
                onSignOut={handleSignOut}
              />,
            )}
          </View>

          {!keyboardVisible ? (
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
                    accessibilityRole="tab"
                    accessibilityLabel={
                      key === "more" && unreadCount > 0
                        ? `${label}, ${unreadCount} unread notifications`
                        : label
                    }
                    accessibilityState={{ selected: active }}
                    onPress={() => {
                      if (key === "more") setMoreSection("menu");
                      navigateToTab(key);
                    }}
                    style={styles.tabItem}
                  >
                    <View style={styles.iconWrap}>
                      <Ionicons
                        name={active ? iconOn : iconOff}
                        size={18}
                        color={active ? colors.primary : colors.textMuted}
                      />
                      {key === "more" && unreadCount > 0 && <View style={styles.unreadDot} />}
                    </View>
                    <Text style={[styles.tabLabel, active && styles.tabLabelActive]}>{label}</Text>
                  </Pressable>
                );
              })}
            </View>
          ) : null}
        </SafeAreaView>
      )}
    </>
  );
}

export default function App() {
  return (
    <KeyboardProvider>
      <SafeAreaProvider>
        <ThemeProvider>
          <ToastProvider>
            <AppErrorBoundary>
              <InnerApp />
            </AppErrorBoundary>
          </ToastProvider>
        </ThemeProvider>
      </SafeAreaProvider>
    </KeyboardProvider>
  );
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    safe: { flex: 1, backgroundColor: colors.bg },
    offlineBanner: {
      flexDirection: "row",
      alignItems: "center",
      gap: 8,
      paddingHorizontal: 14,
      paddingVertical: 8,
      backgroundColor: colors.warningSoft,
      borderBottomWidth: 1,
      borderBottomColor: colors.border,
    },
    offlineText: {
      flex: 1,
      fontSize: 12.5,
      fontWeight: "600",
      color: colors.warning,
    },
    center: {
      flex: 1,
      justifyContent: "center",
      alignItems: "center",
      backgroundColor: colors.bg,
    },
    authenticatingText: {
      marginTop: 14,
      fontSize: 14,
      fontWeight: "600",
      color: colors.textSecondary,
    },
    recovery: {
      flex: 1,
      justifyContent: "center",
      alignItems: "center",
      padding: 28,
      gap: 12,
      backgroundColor: colors.bg,
    },
    recoveryTitle: { fontSize: 20, fontWeight: "800", color: colors.text },
    recoveryText: {
      fontSize: 14,
      lineHeight: 21,
      color: colors.textSecondary,
      textAlign: "center",
    },
    recoveryButton: {
      marginTop: 8,
      minWidth: 160,
      paddingVertical: 12,
      paddingHorizontal: 24,
      borderRadius: 12,
      alignItems: "center",
      backgroundColor: colors.primary,
    },
    recoveryButtonText: { color: colors.white, fontWeight: "700" },
    recoverySecondary: { padding: 10 },
    recoverySecondaryText: { color: colors.textSecondary, fontWeight: "600" },
    body: { flex: 1, backgroundColor: colors.bg },
    screenPane: { flex: 1 },
    hiddenScreen: { display: "none" },
    tabBar: {
      flexDirection: "row",
      backgroundColor: "transparent",
      borderTopWidth: 0,
      paddingVertical: 2,
    },
    tabItem: {
      flex: 1,
      minHeight: 40,
      alignItems: "center",
      justifyContent: "center",
      gap: 1,
      paddingVertical: 3,
    },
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
