import React, { useState, useEffect, useRef } from "react";
import { useAuth } from "../context/useAuth";
import { Send, Bot, Sparkles } from "lucide-react";
import { Button } from "../components/ui/Button";
import { MessageBubble, type Message as ChatMessage } from "../features/tutor/MessageBubble";
import { ENV } from "../config/env";

export const TutorPage: React.FC = () => {
  const { api, token } = useAuth();
  const [threadId, setThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    async function initThread() {
      try {
        const res = await api.listThreads();
        if (res && res.threads && res.threads.length > 0) {
          const first = res.threads[0];
          setThreadId(first.id);
          const messagesRes = await api.listMessages(first.id);
          if (messagesRes && messagesRes.messages) {
            setMessages(messagesRes.messages as unknown as ChatMessage[]);
          }
        } else {
          const newThread = await api.createThread({ title: "New Study Session" });
          if (newThread) {
            setThreadId(newThread.id);
          }
        }
      } catch (err) {
        console.error("Failed to load threads", err);
      }
    }

    initThread();
  }, [api]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || !threadId || streaming) return;

    const userText = input;
    setInput("");
    const userMsg: ChatMessage = { id: Date.now().toString(), role: "user", content: userText };
    setMessages((prev) => [...prev, userMsg]);

    const assistantMsgId = (Date.now() + 1).toString();
    setMessages((prev) => [...prev, { id: assistantMsgId, role: "assistant", content: "" }]);
    setStreaming(true);

    try {
      const resp = await fetch(`${ENV.API_BASE_URL}/v1/chat/${threadId}/message`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          messages: [{ role: "user", content: userText }],
        }),
      });

      if (!resp.ok) {
        throw new Error(`Chat request failed with HTTP ${resp.status}`);
      }

      const reader = resp.body?.getReader();
      const decoder = new TextDecoder("utf-8");
      let fullAssistantText = "";

      if (reader) {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          const chunk = decoder.decode(value, { stream: true });
          const lines = chunk.split("\n");

          for (const line of lines) {
            if (line.startsWith("0:")) {
              const rawText = line.slice(2);
              try {
                const tokenText = JSON.parse(rawText);
                fullAssistantText += tokenText;
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantMsgId ? { ...msg, content: fullAssistantText } : msg,
                  ),
                );
              } catch {
                fullAssistantText += rawText;
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantMsgId ? { ...msg, content: fullAssistantText } : msg,
                  ),
                );
              }
            }
          }
        }
      }
    } catch {
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === assistantMsgId
            ? {
                ...msg,
                content:
                  "⚠️ Sorry, an error occurred while streaming your explanation. Please check your connection or quota.",
              }
            : msg,
        ),
      );
    } finally {
      setStreaming(false);
    }
  };

  return (
    <div className="flex flex-col h-[calc(100vh-4rem)] max-w-5xl mx-auto">
      {/* Header */}
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold font-serif tracking-tight text-foreground flex items-center gap-2">
            <Sparkles className="size-5 text-primary" />
            AI Study Tutor
          </h2>
          <p className="text-xs text-muted-foreground mt-0.5">
            Real-time curriculum reasoning for KCSE, CBC, Mathematics & Sciences.
          </p>
        </div>
      </div>

      {/* Messages Stream */}
      <div className="flex-1 overflow-y-auto rounded-2xl border border-border bg-card p-5 shadow-xs space-y-4">
        {messages.length === 0 && (
          <div className="text-center py-16 text-muted-foreground space-y-2">
            <Bot className="size-12 mx-auto stroke-1 opacity-60" />
            <p className="text-sm font-medium">
              Ready when you are. What concept are you revising?
            </p>
          </div>
        )}

        {messages.map((m, idx) => {
          const isLatestAssistant =
            streaming && m.role === "assistant" && idx === messages.length - 1;
          return <MessageBubble key={m.id} message={m} isStreaming={isLatestAssistant} />;
        })}
        <div ref={messagesEndRef} />
      </div>

      {/* Chat Input */}
      <form onSubmit={handleSendMessage} className="mt-3 flex gap-2">
        <input
          type="text"
          placeholder="Ask a question or paste problem (e.g. 'Solve 3x^2 - 5x + 2 = 0 with steps')..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={streaming}
          className="flex-1 rounded-xl border border-input bg-card px-4 py-3 text-sm text-foreground placeholder-muted-foreground outline-none transition-all focus:border-primary focus:ring-2 focus:ring-ring"
        />
        placeholder-muted-foreground
        <Button type="submit" disabled={streaming || !input.trim()}>
          <Send className="size-4" />
          <span>Send</span>
        </Button>
      </form>
    </div>
  );
};
