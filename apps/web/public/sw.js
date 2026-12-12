/* GilaniAI Web Push service worker. */
self.addEventListener("push", (event) => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch {
    payload = { body: event.data ? event.data.text() : "" };
  }

  const title = typeof payload.title === "string" ? payload.title : "GilaniAI";
  const options = {
    body: typeof payload.body === "string" ? payload.body : "You have a new update.",
    icon: "/icons/icon-192.png",
    badge: "/icons/icon-192.png",
    data: { url: typeof payload.url === "string" ? payload.url : "/app" },
  };

  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const requestedUrl = event.notification.data && event.notification.data.url;
  let targetUrl = new URL("/app", self.location.origin).href;

  if (typeof requestedUrl === "string") {
    try {
      const candidate = new URL(requestedUrl, self.location.origin);
      if (candidate.origin === self.location.origin) targetUrl = candidate.href;
    } catch {
      // Keep the safe same-origin fallback.
    }
  }

  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
      for (const client of windows) {
        if (client.url.startsWith(self.location.origin) && "focus" in client) {
          if ("navigate" in client) {
            return client.navigate(targetUrl).then((navigatedClient) => navigatedClient.focus());
          }
          return client.focus();
        }
      }
      return self.clients.openWindow(targetUrl);
    }),
  );
});
