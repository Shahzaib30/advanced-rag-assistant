export type Source = {
  number: number;
  document: string;
  section: string;
  page: number | null;
  text: string;
};

export type ChatEvent =
  | { type: "token"; text: string }
  | { type: "sources"; sources: Source[] }
  | { type: "done" }
  | { type: "error"; message: string };

/** Reads the backend's server-sent events, however the network splits them up. */
export async function* readChatEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<ChatEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) {
      return;
    }
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      if (block.startsWith("data: ")) {
        yield JSON.parse(block.slice("data: ".length)) as ChatEvent;
      }
    }
  }
}

/** Turns "[1]" into a link to source 1, if that source exists. */
export function linkCitations(text: string, sourceNumbers: number[]): string {
  return text.replace(/\[(\d+)\](?!\()/g, (match, number: string) =>
    sourceNumbers.includes(Number(number)) ? `[${number}](#source-${number})` : match,
  );
}
