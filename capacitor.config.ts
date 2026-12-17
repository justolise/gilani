import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "com.gilaniai.app",
  appName: "GilaniAI",
  webDir: "apps/web/dist",
  server: {
    url: "https://app.gilaniai.site",
    cleartext: false,
  },
  plugins: {
    SystemBars: {
      insetsHandling: "disable",
    },
  },
};

export default config;
