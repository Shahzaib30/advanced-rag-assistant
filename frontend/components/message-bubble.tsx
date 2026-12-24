import { motion } from "framer-motion";
import { useState } from "react";
import ReactMarkdown from "react-markdown";

import { linkCitations, type Source } from "@/lib/chat-stream";

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources: Source[];
  status: "streaming" | "complete" | "error";
};

const SOURCE_LINK = "#source-";

const bubbleStyles = {
  user: "border-cyan-400/20 bg-cyan-400/10 text-white shadow-[0_18px_50px_rgba(14,141,138,0.15)]",
  assistant: "border-white/10 bg-white/6 text-white/80 shadow-[0_18px_50px_rgba(0,0,0,0.2)]",
  error: "border-rose-400/30 bg-rose-400/10 text-rose-100",
};

export function MessageBubble({ message }: { message: ChatMessage }) {
  const [openSource, setOpenSource] = useState<number | null>(null);
  const isUser = message.role === "user";
  const style = message.status === "error" ? bubbleStyles.error : bubbleStyles[message.role];
  const shownSource = message.sources.find((source) => source.number === openSource);

  const toggleSource = (number: number) => setOpenSource((current) => (current === number ? null : number));

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className={`flex ${isUser ? "justify-end" : "justify-start"}`}
    >
      <div
        className={`max-w-[92%] rounded-[1.6rem] border px-4 py-3 text-sm leading-7 md:max-w-[78%] md:px-5 md:py-4 ${style}`}
      >
        {isUser ? (
          <p className="whitespace-pre-wrap break-words">{message.content}</p>
        ) : (
          <div className="space-y-2 break-words [&_ol]:list-decimal [&_ol]:pl-5 [&_strong]:text-white [&_ul]:list-disc [&_ul]:pl-5">
            {message.content ? (
              <ReactMarkdown
                // Images could be used to leak data to another site, and support answers never need them.
                disallowedElements={["img"]}
                components={{
                  a: ({ href, children }) =>
                    href?.startsWith(SOURCE_LINK) ? (
                      <button
                        type="button"
                        aria-label={`Show source ${href.slice(SOURCE_LINK.length)}`}
                        onClick={() => toggleSource(Number(href.slice(SOURCE_LINK.length)))}
                        className="mx-0.5 rounded-md bg-cyan-400/15 px-1.5 text-xs font-medium text-cyan-200 transition hover:bg-cyan-400/30"
                      >
                        {children}
                      </button>
                    ) : (
                      <a href={href} target="_blank" rel="noopener noreferrer" className="text-cyan-200 underline">
                        {children}
                      </a>
                    ),
                }}
              >
                {linkCitations(
                  message.content,
                  message.sources.map((source) => source.number),
                )}
              </ReactMarkdown>
            ) : (
              <p className="animate-pulse text-white/50">Typing...</p>
            )}
          </div>
        )}

        {message.sources.length > 0 ? (
          <div className="mt-3 border-t border-white/10 pt-3">
            <p className="mb-2 text-xs text-white/45">Sources</p>
            <div className="flex flex-wrap gap-2">
              {message.sources.map((source) => (
                <button
                  key={source.number}
                  type="button"
                  aria-expanded={openSource === source.number}
                  onClick={() => toggleSource(source.number)}
                  className={`rounded-full border px-3 py-1 text-left text-xs transition ${
                    openSource === source.number
                      ? "border-cyan-400/40 bg-cyan-400/15 text-cyan-100"
                      : "border-white/10 bg-white/5 text-white/65 hover:bg-white/10 hover:text-white"
                  }`}
                >
                  {source.number}. {source.section.split(" > ").at(-1) || source.document}
                </button>
              ))}
            </div>
            {shownSource ? (
              <blockquote className="mt-3 rounded-2xl border border-white/10 bg-black/25 p-3 text-xs leading-6 text-white/65">
                <p className="mb-1 text-white/45">
                  {shownSource.document}
                  {shownSource.page ? `, page ${shownSource.page}` : ""}
                </p>
                <p className="whitespace-pre-wrap">{shownSource.text}</p>
              </blockquote>
            ) : null}
          </div>
        ) : null}
      </div>
    </motion.div>
  );
}
