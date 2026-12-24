import assert from "node:assert/strict";
import { test } from "node:test";

import { linkCitations, readChatEvents } from "./chat-stream.ts";

function streamOf(...parts: Uint8Array[]) {
  return new ReadableStream<Uint8Array>({
    start(controller) {
      parts.forEach((part) => controller.enqueue(part));
      controller.close();
    },
  });
}

async function collect(stream: ReadableStream<Uint8Array>) {
  const events = [];
  for await (const event of readChatEvents(stream)) {
    events.push(event);
  }
  return events;
}

const encode = (text: string) => new TextEncoder().encode(text);

test("reads several events from one network chunk", async () => {
  const events = await collect(streamOf(encode('data: {"type":"token","text":"a"}\n\ndata: {"type":"done"}\n\n')));
  assert.deepEqual(events, [{ type: "token", text: "a" }, { type: "done" }]);
});

test("joins an event that was cut in the middle of a character", async () => {
  const bytes = encode('data: {"type":"token","text":"café"}\n\n');
  const cut = bytes.indexOf(0xc3) + 1;
  const events = await collect(streamOf(bytes.slice(0, cut), bytes.slice(cut)));
  assert.deepEqual(events, [{ type: "token", text: "café" }]);
});

test("ignores an unfinished event at the end", async () => {
  assert.deepEqual(await collect(streamOf(encode('data: {"type":"tok'))), []);
});

test("links only citations that have a source", () => {
  assert.equal(linkCitations("Free [1]. Paid [7].", [1]), "Free [1](#source-1). Paid [7].");
});

test("leaves existing markdown links alone", () => {
  assert.equal(linkCitations("[1](https://x.com)", [1]), "[1](https://x.com)");
});
