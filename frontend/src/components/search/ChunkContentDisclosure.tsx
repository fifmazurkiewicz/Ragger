import { useId, useLayoutEffect, useRef, useState } from "react";
import { getChunkContent } from "../../api/client";
import type { ChunkContent } from "../../api/types";
import { PlainText } from "../PlainText";

const CLAMP_MAX_HEIGHT_CLASS = "max-h-[18rem]";
const CLAMP_LINES = 12;
const CLAMP_CHARS = 720;

function ClampedChunkText({ text, kind }: { text: string; kind: string }) {
  const [expanded, setExpanded] = useState(false);
  const [overflows, setOverflows] = useState(false);
  const bodyRef = useRef<HTMLDivElement>(null);
  const likelyLong =
    text.split("\n").length > CLAMP_LINES || text.length > CLAMP_CHARS;

  useLayoutEffect(() => {
    const el = bodyRef.current;
    if (!el || expanded) return;
    setOverflows(el.scrollHeight > el.clientHeight + 1);
  }, [text, expanded]);

  const showToggle = expanded || overflows || likelyLong;

  return (
    <div className="mt-1">
      <div
        ref={bodyRef}
        className={`overflow-x-auto ${
          expanded ? "" : `${CLAMP_MAX_HEIGHT_CLASS} overflow-y-hidden`
        }`}
      >
        <PlainText
          text={text}
          className={`min-w-0 whitespace-pre-wrap text-xs leading-relaxed text-slate-800 ${
            kind === "table" ? "min-w-max" : ""
          }`}
        />
      </div>
      {showToggle ? (
        <button
          type="button"
          className="mt-1 min-h-11 rounded-lg px-2 text-xs font-medium text-slate-800 underline-offset-2 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600"
          aria-expanded={expanded}
          onClick={() => setExpanded((value) => !value)}
        >
          {expanded ? "Zwiń" : "Pokaż całość"}
        </button>
      ) : null}
    </div>
  );
}

export function ChunkContentDisclosure({
  chunkId,
  scoreLabel,
  shared,
  otherRank,
}: {
  chunkId: string;
  scoreLabel: string;
  shared?: boolean;
  otherRank?: number | null;
}) {
  const panelId = useId();
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [content, setContent] = useState<ChunkContent | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  async function toggle() {
    if (open) {
      abortRef.current?.abort();
      setOpen(false);
      return;
    }
    setOpen(true);
    if (content || loading) return;
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);
    setError(null);
    try {
      const data = await getChunkContent(chunkId, controller.signal);
      if (!controller.signal.aborted) setContent(data);
    } catch (err: unknown) {
      if (controller.signal.aborted) return;
      setError(
        err instanceof Error ? err.message : "Nie udało się wczytać chunka.",
      );
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return (
    <div className={shared ? "rounded bg-sky-50/80 px-1 py-0.5" : undefined}>
      <button
        type="button"
        className="inline-flex min-h-11 max-w-full items-center gap-1 rounded px-1 font-mono text-[11px] text-slate-800 underline-offset-2 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => void toggle()}
      >
        <span className="truncate">{chunkId}</span>
        <span className="shrink-0 tabular-nums text-slate-600">
          · {scoreLabel}
        </span>
        {shared ? (
          <span className="shrink-0 rounded bg-sky-200/80 px-1 text-[10px] font-sans font-medium text-sky-950">
            wspólny
            {otherRank != null ? ` · #${otherRank}` : ""}
          </span>
        ) : otherRank == null && shared === false ? (
          <span className="shrink-0 font-sans text-[10px] text-slate-500">
            · —
          </span>
        ) : null}
      </button>
      {open ? (
        <div
          id={panelId}
          className="mt-1 rounded border border-slate-200 bg-white p-2"
          role="region"
          aria-label={`Treść chunka ${chunkId}`}
        >
          {loading ? (
            <p className="text-xs text-slate-600" role="status">
              Ładowanie treści…
            </p>
          ) : null}
          {error ? (
            <p className="text-xs text-red-700" role="alert">
              {error}
            </p>
          ) : null}
          {content ? (
            <>
              <p className="text-xs text-slate-700">
                <span className="font-medium">{content.title}</span>
                {content.section ? ` › ${content.section}` : ""}
                <span className="text-slate-500">
                  {" "}
                  {content.page != null ? `· s. ${content.page}` : null}
                  {content.page != null &&
                  content.page_end != null &&
                  content.page_end !== content.page
                    ? `–${content.page_end}`
                    : ""}
                  {content.kind === "table" ? " · tabela" : ""}
                </span>
              </p>
              <ClampedChunkText text={content.text} kind={content.kind} />
            </>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
