/** UI-09 thin: `timings_ms` z odpowiedzi retrieval (answer używa JSON search). */
export function AnswerTurnTimings({
  timings,
  degraded,
}: {
  timings: Record<string, number>;
  degraded: string[];
}) {
  const entries = Object.entries(timings).filter(
    ([key, ms]) => key !== "total" && typeof ms === "number",
  );
  if (entries.length === 0 && degraded.length === 0) return null;
  return (
    <dl className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600">
      {entries.map(([key, ms]) => (
        <div key={key}>
          <dt className="inline">{key}: </dt>
          <dd className="inline font-mono">{ms} ms</dd>
        </div>
      ))}
      {degraded.length > 0 ? (
        <div className="text-amber-800">degraded: {degraded.join(", ")}</div>
      ) : null}
    </dl>
  );
}
