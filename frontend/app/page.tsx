"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import { ArrowUpRight, MessageCircleMore, RefreshCw, Zap } from "lucide-react";
import { v4 as uuidv4 } from "uuid";

type ConnectionStatus = "connecting" | "online" | "offline";
type ChatRole = "user" | "assistant";

type ChatMessage = {
  id: string;
  role: ChatRole;
  content: string;
  status?: "streaming" | "complete";
};

const BACKEND_URL = process.env.NEXT_PUBLIC_BACKEND_URL ?? "http://localhost:8000";

const quickPrompts = ["What services do you offer?", "How do I get a quote?", "Tell me about pricing."];

export default function ChatPage() {
  const [status, setStatus] = useState<ConnectionStatus>("connecting");
  const [threadId, setThreadId] = useState<string>("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [messageText, setMessageText] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [errorText, setErrorText] = useState<string>("");
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const connectionLabel = useMemo(() => {
    if (status === "online") {
      return "System connected";
    }
    if (status === "offline") {
      return "Backend offline";
    }
    return "Connecting to backend";
  }, [status]);

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      const storedThreadId = localStorage.getItem("chatID");
      if (storedThreadId) {
        setThreadId(storedThreadId);
      } else {
        const newThreadId = uuidv4();
        localStorage.setItem("chatID", newThreadId);
        setThreadId(newThreadId);
      }

      const checkConnection = async () => {
        try {
          const response = await fetch(`${BACKEND_URL}/health`);
          setStatus(response.ok ? "online" : "offline");
        } catch {
          setStatus("offline");
        }
      };

      void checkConnection();
    }, 0);

    return () => window.clearTimeout(timeoutId);
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const resetChat = () => {
    const newThreadId = uuidv4();
    localStorage.setItem("chatID", newThreadId);
    setThreadId(newThreadId);
    setMessages([]);
    setMessageText("");
    setErrorText("");
  };

  const updateAssistantMessage = (messageId: string, chunk: string) => {
    setMessages((currentMessages) =>
      currentMessages.map((message) =>
        message.id === messageId
          ? { ...message, content: `${message.content}${chunk}`, status: "streaming" }
          : message,
      ),
    );
  };

  const completeAssistantMessage = (messageId: string) => {
    setMessages((currentMessages) =>
      currentMessages.map((message) =>
        message.id === messageId ? { ...message, status: "complete" } : message,
      ),
    );
  };

  const sendMessage = async (overrideText?: string) => {
    const trimmedText = (overrideText ?? messageText).trim();
    if (!trimmedText || isSending) {
      return;
    }

    const sessionId = threadId || uuidv4();
    if (!threadId) {
      localStorage.setItem("chatID", sessionId);
      setThreadId(sessionId);
    }

    const userMessage: ChatMessage = {
      id: uuidv4(),
      role: "user",
      content: trimmedText,
    };
    const assistantMessageId = uuidv4();

    setErrorText("");
    setMessages((currentMessages) => [
      ...currentMessages,
      userMessage,
      { id: assistantMessageId, role: "assistant", content: "", status: "streaming" },
    ]);
    setMessageText("");
    setIsSending(true);

    try {
      const response = await fetch(`${BACKEND_URL}/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          message: trimmedText,
          session_id: sessionId,
        }),
      });

      if (!response.ok || !response.body) {
        throw new Error("The backend did not return a streaming response.");
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) {
          break;
        }

        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() ?? "";

        for (const event of events) {
          const dataLine = event
            .split("\n")
            .find((line) => line.startsWith("data:"));

          if (!dataLine) {
            continue;
          }

          const payloadText = dataLine.replace(/^data:\s*/, "").trim();
          if (!payloadText) {
            continue;
          }

          const payload = JSON.parse(payloadText) as { text?: string; done?: boolean };
          if (payload.text) {
            updateAssistantMessage(assistantMessageId, payload.text);
          }
          if (payload.done) {
            completeAssistantMessage(assistantMessageId);
          }
        }
      }

      if (buffer.trim()) {
        const dataLine = buffer
          .split("\n")
          .find((line) => line.startsWith("data:"));
        if (dataLine) {
          const payloadText = dataLine.replace(/^data:\s*/, "").trim();
          if (payloadText) {
            const payload = JSON.parse(payloadText) as { text?: string; done?: boolean };
            if (payload.text) {
              updateAssistantMessage(assistantMessageId, payload.text);
            }
            if (payload.done) {
              completeAssistantMessage(assistantMessageId);
            }
          }
        }
      }

      completeAssistantMessage(assistantMessageId);
    } catch (error) {
      const friendlyError = error instanceof Error ? error.message : "Something went wrong while sending the message.";
      setErrorText(friendlyError);
      updateAssistantMessage(assistantMessageId, "I could not reach the backend right now. Please try again.");
      completeAssistantMessage(assistantMessageId);
    } finally {
      setIsSending(false);
    }
  };

  return (
    <div className="relative h-[100dvh] overflow-hidden bg-[#07070b] text-white">
      <div className="absolute inset-0)" />
      <div className="absolute left-[-8rem] top-16 h-72 w-72 rounded-full-400/20 blur-3xl" />
      <div className="absolute right-[-6rem] top-32 h-80 w-80 rounded-full-500/20 blur-3xl" />
      <div className="absolute bottom-0 left-1/3 h-72 w-72 rounded-full-500/20 blur-3xl" />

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
                <span className="font-semibold text-cyan-300">{connectionLabel}</span>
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

            <div className="space-y-2 my-2 geist_a71539c9-module__T19VSG__className">
              <p className="text-xs uppercase tracking-[0.3em] text-white/80 my-6">Quick prompts</p>
              {quickPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => sendMessage(prompt)}
                  className="flex w-full items-center justify-between rounded-2xl border border-white/10 bg-white/5 px-3.5 py-2.5 text-left text-sm text-white/70 transition hover:border-white/20 hover:bg-white/10 hover:text-white"
                >
                  <span className="font-small">{prompt}</span>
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
                    <div className="space-y-4">
                      {messages.map((message) => (
                        <motion.div
                          key={message.id}
                          initial={{ opacity: 0, y: 10 }}
                          animate={{ opacity: 1, y: 0 }}
                          className={`flex ${message.role === "user" ? "justify-end" : "justify-start"}`}
                        >
                          <div
                            className={`max-w-[92%] rounded-[1.6rem] border px-4 py-3 text-sm leading-7 md:max-w-[78%] md:px-5 md:py-4 ${
                              message.role === "user"
                                ? "border-cyan-400/20 bg-cyan-400/10 text-white shadow-[0_18px_50px_rgba(14,141,138,0.15)]"
                                : "border-white/10 bg-white/6 text-white/80 shadow-[0_18px_50px_rgba(0,0,0,0.2)]"
                            }`}
                          >
                            <p className="whitespace-pre-wrap">{message.content || (message.status === "streaming" ? "Typing..." : "")}</p>
                          </div>
                        </motion.div>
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
                      placeholder="Type your message..."
                      className="max-h-36 flex-1 resize-none border-none bg-transparent px-3 py-3 text-sm text-white outline-none placeholder:text-white/25"
                    />
                    <button
                      type="button"
                      disabled={isSending || messageText.trim().length === 0}
                      onClick={() => void sendMessage()}
                      className="inline-flex h-12 w-12 items-center justify-center rounded-full bg-gradient-to-br from-cyan-200 to-fuchsia-200 text-black transition hover:scale-[1.03] disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      <ArrowUpRight className="h-5 w-5" />
                    </button>
                  </div>
                </div>
                <div className="mt-2 min-h-5 text-xs text-rose-300">
                  {errorText}
                </div>
              </div>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}