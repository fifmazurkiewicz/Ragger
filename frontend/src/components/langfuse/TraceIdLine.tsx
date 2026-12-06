import { langfuseTraceUrl } from "../../lib/langfuseTraceLink";

export function TraceIdLine({
  traceId,
  className = "mt-2 font-mono text-xs text-slate-500",
  wrapCode = false,
}: {
  traceId: string;
  className?: string;
  wrapCode?: boolean;
}) {
  const href = langfuseTraceUrl(traceId);
  const idLabel = wrapCode ? <code>{traceId}</code> : traceId;
  return (
    <p className={className}>
      trace_id: {idLabel}
      {href ? (
        <>
          {" · "}
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            className="font-sans text-slate-700 underline decoration-slate-300 underline-offset-2 hover:text-slate-900"
          >
            Otwórz w Langfuse
          </a>
        </>
      ) : null}
    </p>
  );
}
