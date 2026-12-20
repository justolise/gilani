import type { ChatMessageItem } from "../api/client";

export interface PendingUserMessage {
  message: ChatMessageItem;
  previousLastUserId: string | null;
}

export function isPersistedMessageId(id: string): boolean;
export function isCurrentStreamEvent(
  requestId: number,
  currentRequestId: number,
  streamThreadId: string | null,
  activeThreadId: string | null,
): boolean;
export function mergeOlderMessages(
  olderMessages: ChatMessageItem[],
  currentMessages: ChatMessageItem[],
): ChatMessageItem[];
export function reconcileLoadedMessages(
  serverMessages: ChatMessageItem[],
  pendingUserMessage: PendingUserMessage | undefined,
): { messages: ChatMessageItem[]; pendingPersisted: boolean };
