export function isPersistedMessageId(id) {
  return !id.startsWith("user-") && !id.startsWith("assistant-");
}

export function isCurrentStreamEvent(requestId, currentRequestId, streamThreadId, activeThreadId) {
  return (
    requestId === currentRequestId && streamThreadId !== null && streamThreadId === activeThreadId
  );
}

export function mergeOlderMessages(olderMessages, currentMessages) {
  const merged = new Map();
  for (const message of olderMessages) merged.set(message.id, message);
  for (const message of currentMessages) merged.set(message.id, message);
  return [...merged.values()];
}

export function reconcileLoadedMessages(serverMessages, pendingUserMessage) {
  const messages = [...serverMessages];
  let pendingPersisted = false;

  if (pendingUserMessage) {
    const lastUser = [...messages].reverse().find((message) => message.role === "user");
    pendingPersisted = Boolean(
      lastUser &&
      lastUser.id !== pendingUserMessage.previousLastUserId &&
      lastUser.content === pendingUserMessage.message.content,
    );
    if (!pendingPersisted) {
      messages.push({
        ...pendingUserMessage.message,
        status: "failed",
        errorText: "Your message could not be confirmed as saved. Retry to send it again.",
      });
    }
  }

  const lastMessage = messages[messages.length - 1];
  if (lastMessage?.role === "user") {
    messages.push({
      id: `assistant-retry-${lastMessage.id}`,
      role: "assistant",
      content: "",
      status: "interrupted",
      errorText: "Your previous response did not finish. Tap retry to try again.",
    });
  } else if (lastMessage?.role === "assistant" && lastMessage.status === "streaming") {
    messages[messages.length - 1] = {
      ...lastMessage,
      status: "interrupted",
      errorText: "This response was interrupted. Your partial answer is saved.",
    };
  }

  return { messages, pendingPersisted };
}
