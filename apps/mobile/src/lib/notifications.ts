import * as Notifications from "expo-notifications";
import { Platform } from "react-native";

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowAlert: true,
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: true,
    shouldSetBadge: false,
  }),
});

export async function requestRevisionNotificationPermission(): Promise<boolean> {
  if (Platform.OS === "web") return false;
  const existing = await Notifications.getPermissionsAsync();
  if (existing.granted) return true;
  const requested = await Notifications.requestPermissionsAsync();
  return requested.granted;
}

export async function scheduleDailyRevisionReminder(hour = 19, minute = 0): Promise<boolean> {
  try {
    const granted = await requestRevisionNotificationPermission();
    if (!granted) return false;

    const scheduled = await Notifications.getAllScheduledNotificationsAsync();
    const existingReminders = scheduled.filter(
      (notification) => notification.content.data?.kind === "gilani-revision-reminder",
    );
    await Promise.all(
      existingReminders.map((notification) =>
        Notifications.cancelScheduledNotificationAsync(notification.identifier),
      ),
    );

    await Notifications.scheduleNotificationAsync({
      content: {
        title: "Time for GilaniAI Revision",
        body: "Review your due topics and keep your study streak going.",
        data: { kind: "gilani-revision-reminder" },
      },
      trigger: {
        type: Notifications.SchedulableTriggerInputTypes.DAILY,
        hour,
        minute,
      },
    });
    return true;
  } catch {
    return false;
  }
}


export async function hasDailyRevisionReminderScheduled(): Promise<boolean> {
  try {
    const scheduled = await Notifications.getAllScheduledNotificationsAsync();
    return scheduled.some(
      (notification) => notification.content.data?.kind === "gilani-revision-reminder",
    );
  } catch {
    return false;
  }
}

export async function cancelDailyRevisionReminder(): Promise<boolean> {
  try {
    const scheduled = await Notifications.getAllScheduledNotificationsAsync();
    const reminders = scheduled.filter(
      (notification) => notification.content.data?.kind === "gilani-revision-reminder",
    );
    await Promise.all(
      reminders.map((notification) =>
        Notifications.cancelScheduledNotificationAsync(notification.identifier),
      ),
    );
    return true;
  } catch {
    return false;
  }
}
