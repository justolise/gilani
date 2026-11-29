import React from "react";
import { Bot, User } from "lucide-react";
import { StreamingMarkdown } from "./StreamingMarkdown";

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
}

interface MessageBubbleProps {
  message: Message;
  isStreaming?: boolean;
}

export const MessageBubble: React.FC<MessageBubbleProps> = ({ message, isStreaming = false }) => {
  const isUser = message.role === "user";

  return (
    <div className={`flex gap-3 max-w-3xl ${isUser ? "ml-auto flex-row-reverse" : "mr-auto"}`}>
      <div
        className={`size-8 rounded-xl flex items-center justify-center shrink-0 shadow-xs ${
          isUser
            ? "bg-[var(--primary)] text-[var(--primary-foreground)]"
            : "bg-[var(--secondary)] text-[var(--foreground)] border border-[var(--border)]"
        }`}
      >
        {isUser ? <User className="size-4" /> : <Bot className="size-4" />}
      </div>
      <div
        className={`rounded-2xl px-4 py-3 text-sm leading-relaxed ${
          isUser
            ? "bg-[var(--primary)] text-[var(--primary-foreground)] rounded-tr-xs shadow-xs"
            : "bg-[var(--card)] text-[var(--foreground)] rounded-tl-xs border border-[var(--border)] shadow-xs"
        }`}
      >
        <StreamingMarkdown content={message.content} isStreaming={isStreaming && !isUser} />
      </div>
    </div>
  );
};
