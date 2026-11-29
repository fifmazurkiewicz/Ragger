/** Minimalny parser ramek SSE (POST /v1/search przez fetch). */

export type SseFrame = { event: string; data: string };

function parseSseBlock(block: string): SseFrame | null {
  const normalized = block.replace(/\r\n/g, "\n");
  const trimmed = normalized.trim();
  if (!trimmed || trimmed.startsWith(":")) return null;

  let event = "message";
  const dataLines: string[] = [];
  for (const line of normalized.split("\n")) {
    if (line.startsWith("event:")) {
      event = line.slice(6).trimStart();
    } else if (line.startsWith("data:")) {
      const rest = line.slice(5);
      dataLines.push(rest.startsWith(" ") ? rest.slice(1) : rest);
    }
  }
  if (!dataLines.length) return null;
  return { event, data: dataLines.join("\n") };
}

function nextFrameSplit(
  buffer: string,
): { index: number; length: number } | null {
  const lf = buffer.indexOf("\n\n");
  const crlf = buffer.indexOf("\r\n\r\n");
  if (lf < 0 && crlf < 0) return null;
  if (lf < 0) return { index: crlf, length: 4 };
  if (crlf < 0) return { index: lf, length: 2 };
  return crlf < lf ? { index: crlf, length: 4 } : { index: lf, length: 2 };
}

export async function* readSseFrames(
  stream: ReadableStream<Uint8Array>,
): AsyncGenerator<SseFrame> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let split;
      while ((split = nextFrameSplit(buffer)) !== null) {
        const block = buffer.slice(0, split.index);
        buffer = buffer.slice(split.index + split.length);
        const frame = parseSseBlock(block);
        if (frame) yield frame;
      }
    }
    const tail = parseSseBlock(buffer);
    if (tail) yield tail;
  } finally {
    reader.releaseLock();
  }
}
