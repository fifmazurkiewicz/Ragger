/** Parser i stałe SSE (fetch + ReadableStream; zgodny z kontraktem R0). */

export type SseFrame = { event: string; data: string; id?: string };

/** Maks. prób ponownego połączenia przed przejściem na polling (frontend-spec §4.2). */
export const MAX_SSE_RECONNECT_ATTEMPTS = 5;

/** Delays ms dla backoff (jitter dokładany w `sseReconnectDelayMs`). */
export const SSE_RECONNECT_BASE_MS = [1000, 2000, 4000, 8000] as const;

/** @deprecated Użyj MAX_SSE_RECONNECT_ATTEMPTS — zachowane dla starych importów testów. */
export const MAX_SSE_CONNECTING_ATTEMPTS = MAX_SSE_RECONNECT_ATTEMPTS;

export function sseReconnectDelayMs(attempt: number): number {
  const idx = Math.min(Math.max(attempt, 1), SSE_RECONNECT_BASE_MS.length) - 1;
  const base = SSE_RECONNECT_BASE_MS[idx]!;
  const jitter = Math.floor(Math.random() * 250);
  return base + jitter;
}

export function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  if (signal?.aborted) {
    return Promise.reject(new DOMException("Aborted", "AbortError"));
  }
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => resolve(), ms);
    const onAbort = () => {
      clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    };
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

export function parseSseBlock(block: string): SseFrame | null {
  const normalized = block.replace(/\r\n/g, "\n");
  const trimmed = normalized.trim();
  if (!trimmed || trimmed.startsWith(":")) return null;

  let event = "message";
  let id: string | undefined;
  const dataLines: string[] = [];
  for (const line of normalized.split("\n")) {
    if (line.startsWith(":")) continue;
    if (line.startsWith("event:")) {
      event = line.slice(6).trimStart();
    } else if (line.startsWith("id:")) {
      id = line.slice(3).trimStart();
    } else if (line.startsWith("data:")) {
      const rest = line.slice(5);
      dataLines.push(rest.startsWith(" ") ? rest.slice(1) : rest);
    }
  }
  if (!dataLines.length) return null;
  return { event, data: dataLines.join("\n"), ...(id ? { id } : {}) };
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
    buffer += decoder.decode();
    const tail = parseSseBlock(buffer);
    if (tail) yield tail;
  } finally {
    reader.releaseLock();
  }
}
