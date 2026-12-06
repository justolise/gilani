interface CapacitorAppPlugin {
  addListener?: (
    eventName: "backButton",
    listener: (event: { canGoBack: boolean }) => void,
  ) => Promise<{ remove: () => Promise<void> }> | { remove: () => void };
  exitApp?: () => Promise<void> | void;
}

interface CapacitorBridge {
  isNativePlatform?: () => boolean;
  getPlatform?: () => string;
  Plugins?: {
    App?: CapacitorAppPlugin;
  };
}

declare global {
  interface Window {
    Capacitor?: CapacitorBridge;
  }
}

/**
 * Registers hardware back-button navigation when running inside the
 * Capacitor Android shell without adding a hard runtime bundle dependency.
 */
export function registerCapacitorBackButton(): void {
  if (typeof window === "undefined") return;
  const cap = window.Capacitor;
  if (!cap?.isNativePlatform?.() || cap.getPlatform?.() !== "android") return;

  const appPlugin = cap.Plugins?.App;
  if (!appPlugin?.addListener) return;

  void Promise.resolve(
    appPlugin.addListener("backButton", ({ canGoBack }) => {
      const rootPaths = new Set(["/", "/login", "/app", "/teacher", "/admin"]);
      if (canGoBack && !rootPaths.has(window.location.pathname)) {
        window.history.back();
        return;
      }
      void appPlugin.exitApp?.();
    }),
  ).catch(() => {
    // Ignore if native bridge is unavailable
  });
}
