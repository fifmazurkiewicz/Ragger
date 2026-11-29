import { expect, it } from "vitest";
import { readSseFrames } from "./sse";

async function collect(stream: ReadableStream<Uint8Array>) {
  const out: { event: string; data: string }[] = [];
  for await (const frame of readSseFrames(stream)) {
    out.push(frame);
  }
  return out;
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
  const stream = new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode(body));
      controller.close();
    },
  });
  const frames = await collect(stream);
  expect(frames).toHaveLength(2);
  expect(frames[0]?.event).toBe("stage");
  expect(JSON.parse(frames[0]!.data)).toEqual({ stage: "bm25_knn" });
});
