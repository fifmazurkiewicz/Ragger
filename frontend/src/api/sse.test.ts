import { describe, expect, it } from "vitest";
import {
  parseSseBlock,
  readSseFrames,
  sseReconnectDelayMs,
} from "./sse";

async function collect(stream: ReadableStream<Uint8Array>) {
  const out: { event: string; data: string; id?: string }[] = [];
  for await (const frame of readSseFrames(stream)) {
    out.push(frame);
  }
  return out;
}

function streamFromString(body: string): ReadableStream<Uint8Array> {
  return new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode(body));
      controller.close();
    },
  });
}

it("parses SSE frames separated by blank lines", async () => {
  const body = [
    "event: stage",
    'data: {"stage":"bm25_knn"}',
    "",
    "",
    "event: result",
    'data: {"trace_id":"t"}',
    "",
    "",
  ].join("\n");
  const frames = await collect(streamFromString(body));
  expect(frames).toHaveLength(2);
  expect(frames[0]?.event).toBe("stage");
  expect(JSON.parse(frames[0]!.data)).toEqual({ stage: "bm25_knn" });
});

it("parses CRLF delimiters and joins multi-line data", async () => {
  const body = "event: stage\r\ndata: line1\r\ndata: line2\r\n\r\n";
  const frames = await collect(streamFromString(body));
  expect(frames).toHaveLength(1);
  expect(frames[0]?.data).toBe("line1\nline2");
});

it("skips comment heartbeat lines", async () => {
  const body = ": heartbeat\n\nevent: stage\ndata: {}\n\n";
  const frames = await collect(streamFromString(body));
  expect(frames).toHaveLength(1);
});

it("flushes trailing frame without final delimiter", async () => {
  const body = 'event: result\ndata: {"trace_id":"t"}';
  const frames = await collect(streamFromString(body));
  expect(frames).toHaveLength(1);
  expect(frames[0]?.event).toBe("result");
});

it("parses id field when present", async () => {
  const body = 'id: 42\nevent: status\ndata: {"status":"queued"}\n\n';
  const frames = await collect(streamFromString(body));
  expect(frames[0]?.id).toBe("42");
});

it("ignores id-only comments block", () => {
  expect(parseSseBlock(": heartbeat\n")).toBeNull();
});

it("parseSseBlock returns null for event without data", () => {
  expect(parseSseBlock("event: status\n")).toBeNull();
});

describe("sseReconnectDelayMs", () => {
  it("grows with attempt index", () => {
    expect(sseReconnectDelayMs(1)).toBeGreaterThanOrEqual(1000);
    expect(sseReconnectDelayMs(4)).toBeGreaterThanOrEqual(8000);
  });
});

it("parses frames split across chunk reads", async () => {
  const full =
    'event: stage\ndata: {"a":1}\n\nevent: result\ndata: {"b":2}\n\n';
  const stream = new ReadableStream({
    start(controller) {
      const enc = new TextEncoder();
      controller.enqueue(enc.encode(full.slice(0, 20)));
      controller.enqueue(enc.encode(full.slice(20)));
      controller.close();
    },
  });
  const frames = await collect(stream);
  expect(frames).toHaveLength(2);
});
