"use client";

import { useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import { ArrowUpRight, MessageCircleMore, RefreshCw, Zap } from "lucide-react";
import { v4 as uuidv4 } from "uuid";

import { MessageBubble, type ChatMessage } from "@/components/message-bubble";
import { BACKEND_URL } from "@/lib/api";
import { readChatEvents, type Source } from "@/lib/chat-stream";

type ConnectionStatus = "connecting" | "online" | "offline";
type HistoryMessage = { id: number; role: "user" | "assistant"; content: string; sources: Source[] | null };

const STORAGE_KEY = "chatID";
const MAX_MESSAGE_LENGTH = 2000;
const UNREACHABLE = "I could not reach the support service. Please check your connection and try again.";

const connectionLabels: Record<ConnectionStatus, string> = {
  connecting: "Connecting to backend",
  online: "System connected",
  offline: "Backend offline",
};

const quickPrompts = ["What services do you offer?", "How do I get a quote?", "Tell me about pricing."];

export default function ChatPage() {
  const [status, setStatus] = useState<ConnectionStatus>("connecting");
  const [threadId, setThreadId] = useState<string>("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [messageText, setMessageText] = useState("");
  const [isSending, setIsSending] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const connect = async () => {
      const storedId = localStorage.getItem(STORAGE_KEY);
      const sessionId = storedId ?? uuidv4();
      localStorage.setItem(STORAGE_KEY, sessionId);
      setThreadId(sessionId);

      try {
        const [health, history] = await Promise.all([
          fetch(`${BACKEND_URL}/health`),
          storedId ? fetch(`${BACKEND_URL}/chat/${storedId}/history`) : null,
        ]);
        setStatus(health.ok ? "online" : "offline");
        if (history?.ok) {
          const data = (await history.json()) as { messages: HistoryMessage[] };
          const restored = data.messages.map((message) => ({
            id: String(message.id),
            role: message.role,
            content: message.content,
            sources: message.sources ?? [],
            status: "complete" as const,
          }));
          // Keep anything the visitor sent while the history was loading.
          setMessages((current) => (current.length ? current : restored));
        }
      } catch {
        setStatus("offline");
      }
    };

    void connect();
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const resetChat = () => {
    const newThreadId = uuidv4();
    localStorage.setItem(STORAGE_KEY, newThreadId);
    setThreadId(newThreadId);
    setMessages([]);
    setMessageText("");
  };

  const updateMessage = (id: string, change: (message: ChatMessage) => Partial<ChatMessage>) => {
    setMessages((current) =>
      current.map((message) => (message.id === id ? { ...message, ...change(message) } : message)),
    );
  };

  const sendMessage = async (overrideText?: string) => {
    const text = (overrideText ?? messageText).trim();
    if (!text || isSending || !threadId) {
      return;
    }

    const replyId = uuidv4();
    setMessages((current) => [
      ...current,
      { id: uuidv4(), role: "user", content: text, sources: [], status: "complete" },
      { id: replyId, role: "assistant", content: "", sources: [], status: "streaming" },
    ]);
    setMessageText("");
    setIsSending(true);

    try {
      const response = await fetch(`${BACKEND_URL}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, session_id: threadId }),
      });
      if (response.status === 429) {
        updateMessage(replyId, () => ({
          content: "You are sending messages too quickly. Please wait a minute and try again.",
          status: "error",
        }));
        return;
      }
      if (!response.ok || !response.body) {
        throw new Error(`Unexpected response: ${response.status}`);
      }

      let finished = false;
      for await (const event of readChatEvents(response.body)) {
        if (event.type === "token") {
          updateMessage(replyId, (message) => ({ content: message.content + event.text }));
        } else if (event.type === "sources") {
          updateMessage(replyId, () => ({ sources: event.sources }));
        } else if (event.type === "error") {
          updateMessage(replyId, () => ({ content: event.message, status: "error" }));
          finished = true;
        } else {
          updateMessage(replyId, () => ({ status: "complete" }));
          finished = true;
        }
      }
      if (!finished) {
        throw new Error("The reply was cut off.");
      }
      setStatus("online");
    } catch (error) {
      console.error(error);
      updateMessage(replyId, () => ({ content: UNREACHABLE, status: "error" }));
    } finally {
      setIsSending(false);
    }
  };

  return (
    <div className="relative h-[100dvh] overflow-hidden bg-[#07070b] text-white">
      <div className="absolute left-[-8rem] top-16 h-72 w-72 rounded-full bg-cyan-400/10 blur-3xl" />
      <div className="absolute right-[-6rem] top-32 h-80 w-80 rounded-full bg-fuchsia-500/10 blur-3xl" />

      <div className="relative z-10 mx-auto flex h-full w-full max-w-[1600px] gap-5 p-3 md:p-4">
        <aside className="hidden w-[280px] shrink-0 flex-col justify-between overflow-y-auto rounded-[2rem] border border-white/10 bg-white/6 p-5 shadow-[0_30px_80px_rgba(0,0,0,0.55)] backdrop-blur-2xl lg:flex">
          <div className="space-y-6">
            <div className="flex items-center gap-3">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-500 to-fuchsia-300 text-black shadow-[0_18px_30px_rgba(34,211,238,0)]">
                <MessageCircleMore className="h-6 w-6" />
              </div>
              <div>
                <p className="text-xs uppercase tracking-[0.35em] text-white/45">Client chat</p>
                <h1 className="text-lg font-semibold text-white">Support Desk</h1>
              </div>
            </div>

            <div className="rounded-[1.5rem] border border-white/10 bg-black/20 p-4">
              <div className="mb-3 flex items-center justify-between text-[10px] uppercase tracking-[0.25em] text-white/45">
                <span className="font-medium text-white/100">Status</span>
                <span className="font-semibold text-cyan-300">{connectionLabels[status]}</span>
              </div>
              <div className="flex items-center gap-3">
                <span
                  className={`h-3 w-3 rounded-full ${
                    status === "online"
                      ? "bg-emerald-400 shadow-[0_0_14px_rgba(52,211,153,0.7)]"
                      : status === "connecting"
                        ? "bg-amber-400 shadow-[0_0_14px_rgba(251,191,36,0.6)]"
                        : "bg-rose-400 shadow-[0_0_14px_rgba(251,113,133,0.6)]"
                  }`}
                />
                <p className="text-sm text-white/70">{threadId ? `Session ${threadId.slice(0, 8)}` : "Preparing session"}</p>
              </div>
            </div>

            <div className="space-y-2 my-2">
              <p className="text-xs uppercase tracking-[0.3em] text-white/80 my-6">Quick prompts</p>
              {quickPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => sendMessage(prompt)}
                  className="flex w-full items-center justify-between rounded-2xl border border-white/10 bg-white/5 px-3.5 py-2.5 text-left text-sm text-white/70 transition hover:border-white/20 hover:bg-white/10 hover:text-white"
                >
                  <span>{prompt}</span>
                  <ArrowUpRight className="h-4 w-4 opacity-50" />
                </button>
              ))}
            </div>
          </div>

        </aside>

        <main className="flex h-full min-h-0 flex-1 flex-col rounded-[2.25rem] border border-white/10 bg-white/[0.06] shadow-[0_40px_120px_rgba(0,0,0,0.65)] backdrop-blur-3xl">
          <motion.header
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            className="flex shrink-0 items-center justify-between border-b border-white/10 px-5 py-4 md:px-8"
          >
            <div className="flex items-center gap-4">

              <div>
                <p className="text-[11px] uppercase tracking-[0.35em] text-white/40">RAG assistant</p>
                <h2 className="text-xl font-semibold text-white md:text-2xl">Business support chat</h2>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <span className="rounded-full border border-white/10 bg-black/20 px-4 py-2 text-xs text-white/60">
                {messages.length} messages
              </span>
              <button
                type="button"
                onClick={resetChat}
                className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-4 py-2 text-xs font-medium text-white/75 transition hover:bg-white/10 hover:text-white"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                New chat
              </button>
            </div>
          </motion.header>

          <div className="flex-1 min-h-0 overflow-hidden px-4 py-3 md:px-6 md:py-4">
            <div className="grid h-full min-h-0 grid-rows-[1fr_auto] gap-3 md:gap-4">
              <div className="overflow-hidden rounded-[1.75rem] border border-white/10 bg-black/18 shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]">
                <div className="h-full min-h-0 overflow-y-auto px-4 py-5 md:px-6 md:py-7">
                  {messages.length === 0 ? (
                    <div className="flex h-full min-h-[40vh] flex-col items-center justify-center text-center">
                      <div className="mb-5 flex h-20 w-20 items-center justify-center rounded-[1.75rem]  shadow-[0_0_60px_rgba(34,211,238,0.12)]">
                        <Zap className="h-9 w-9" />
                      </div>
                      <h3 className="text-2xl font-semibold text-white">Ask anything about the business</h3>
                      <p className="mt-3 max-w-xl text-sm leading-7 text-white/55">
                        The assistant is connected to the backend knowledge base. Keep the conversation focused and it will answer from the available docs.
                      </p>
                      <div className="mt-6 flex flex-wrap justify-center gap-2">
                        {quickPrompts.map((prompt) => (
                          <button
                            key={prompt}
                            type="button"
                            onClick={() => sendMessage(prompt)}
                            className="rounded-full border border-white/10 bg-white/5 px-4 py-2 text-xs text-white/70 transition hover:bg-white/10 hover:text-white"
                          >
                            {prompt}
                          </button>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-4" role="log" aria-live="polite">
                      {messages.map((message) => (
                        <MessageBubble key={message.id} message={message} />
                      ))}
                      <div ref={messagesEndRef} />
                    </div>
                  )}
                </div>
              </div>

              <div className="rounded-[1.75rem] border border-white/10 bg-black/28 p-3 shadow-[0_25px_60px_rgba(0,0,0,0.3)] backdrop-blur-2xl md:p-4">
                <div className="relative">
                  <div className="absolute -inset-1 rounded-[1.5rem]  opacity-70 blur-md" />
                  <div className="relative flex items-end gap-3 rounded-[1.5rem] border border-white/10 bg-black/20 p-3">
                    <textarea
                      value={messageText}
                      onChange={(event) => setMessageText(event.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" && !event.shiftKey) {
                          event.preventDefault();
                          void sendMessage();
                        }
                      }}
                      rows={1}
                      maxLength={MAX_MESSAGE_LENGTH}
                      aria-label="Your message"
                      placeholder="Type your message..."
                      className="max-h-36 flex-1 resize-none border-none bg-transparent px-3 py-3 text-sm text-white outline-none placeholder:text-white/25"
                    />
                    <button
                      type="button"
                      aria-label="Send message"
                      disabled={isSending || messageText.trim().length === 0}
                      onClick={() => void sendMessage()}
                      className="inline-flex h-12 w-12 items-center justify-center rounded-full bg-gradient-to-br from-cyan-200 to-fuchsia-200 text-black transition hover:scale-[1.03] disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      <ArrowUpRight className="h-5 w-5" />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}