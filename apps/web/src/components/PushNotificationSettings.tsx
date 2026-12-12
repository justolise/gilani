import React, { useEffect, useState } from "react";
import { BellRing, BellOff } from "lucide-react";
import { Button } from "./ui";
import { useAuth } from "../context/useAuth";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import { ApiClientError, type PushSubscriptionPayload } from "../api/client";

function decodeVapidKey(value: string): Uint8Array {
  const padding = "=".repeat((4 - (value.length % 4)) % 4);
  const base64 = (value + padding).replace(/-/g, "+").replace(/_/g, "/");
  const raw = window.atob(base64);
  return Uint8Array.from(raw, (character) => character.charCodeAt(0));
}

export const PushNotificationSettings: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [supported, setSupported] = useState(true);
  const [enabled, setEnabled] = useState(false);
  const [busy, setBusy] = useState(false);
  const [statusText, setStatusText] = useState("Checking browser support…");

  useEffect(() => {
    let cancelled = false;

    async function loadSubscription() {
      const hasSupport =
        typeof window !== "undefined" &&
        "serviceWorker" in navigator &&
        "PushManager" in window &&
        "Notification" in window &&
        window.isSecureContext;

      if (!hasSupport) {
        if (!cancelled) {
          setSupported(false);
          setStatusText("Web Push requires a supported browser and a secure HTTPS connection.");
        }
        return;
      }

      try {
        const registration = await navigator.serviceWorker.getRegistration();
        const subscription = registration
          ? await registration.pushManager.getSubscription()
          : null;
        if (!cancelled) {
          setEnabled(Boolean(subscription));
          setStatusText(
            subscription
              ? "This browser is registered to receive push notifications."
              : "Push notifications are currently turned off for this browser.",
          );
        }
      } catch {
        if (!cancelled) {
          setStatusText("Push notifications are not available in this browser session.");
        }
      }
    }

    void loadSubscription();
    return () => {
      cancelled = true;
    };
  }, []);

  const enablePush = async () => {
    setBusy(true);
    try {
      if (!supported) throw new Error("Web Push is not supported in this browser.");

      const { public_key: publicKey } = await api.getPushPublicKey();
      if (!publicKey) {
        throw new Error("Push notifications are not configured on the server yet.");
      }

      const permission = await Notification.requestPermission();
      if (permission !== "granted") {
        throw new Error(
          permission === "denied"
            ? "Browser notification permission is blocked. Enable it in your browser settings."
            : "Notification permission was not granted.",
        );
      }

      const registration = await navigator.serviceWorker.register("/sw.js");
      const readyRegistration = await navigator.serviceWorker.ready;
      const activeRegistration = registration.active ? registration : readyRegistration;
      let subscription = await activeRegistration.pushManager.getSubscription();

      if (!subscription) {
        subscription = await activeRegistration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: decodeVapidKey(publicKey) as BufferSource,
        });
      }

      const json = subscription.toJSON();
      if (!json.endpoint || !json.keys?.p256dh || !json.keys?.auth) {
        await subscription.unsubscribe();
        throw new Error("The browser returned an incomplete push subscription.");
      }

      const payload: PushSubscriptionPayload = {
        endpoint: json.endpoint,
        expirationTime: json.expirationTime,
        keys: {
          p256dh: json.keys.p256dh,
          auth: json.keys.auth,
        },
      };

      try {
        await api.subscribePush(payload);
      } catch (error) {
        await subscription.unsubscribe();
        throw error;
      }

      setEnabled(true);
      setStatusText("This browser is registered to receive push notifications.");
      toast.success("Push notifications enabled for this browser.");
    } catch (error: unknown) {
      const message = error instanceof ApiClientError && error.status === 503
        ? "The running GilaniAI API does not have both VAPID keys loaded. Confirm VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY are set on the API service, then restart or redeploy that service."
        : getFriendlyErrorMessage(error, "Could not enable push notifications.");
      setStatusText(message);
      toast.error(message);
    } finally {
      setBusy(false);
    }
  };

  const disablePush = async () => {
    setBusy(true);
    try {
      const registration = await navigator.serviceWorker.ready;
      const subscription = await registration.pushManager.getSubscription();
      await api.unsubscribePush();
      if (subscription) await subscription.unsubscribe();
      setEnabled(false);
      setStatusText("Push notifications are turned off for this browser.");
      toast.success("Push notifications disabled.");
    } catch (error: unknown) {
      const message = getFriendlyErrorMessage(error, "Could not disable push notifications.");
      setStatusText(message);
      toast.error(message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
      <div className="min-w-0">
        <p className="text-xs font-semibold text-foreground">Browser push notifications</p>
        <p className="mt-1 text-xs text-foreground-muted">{statusText}</p>
      </div>
      {enabled ? (
        <Button
          variant="outline"
          size="sm"
          onClick={disablePush}
          disabled={busy || !supported}
          className="shrink-0"
        >
          <BellOff className="size-3.5" />
          {busy ? "Updating…" : "Turn off"}
        </Button>
      ) : (
        <Button
          size="sm"
          onClick={enablePush}
          disabled={busy || !supported}
          className="shrink-0"
        >
          <BellRing className="size-3.5" />
          {busy ? "Enabling…" : "Enable push"}
        </Button>
      )}
    </div>
  );
};
