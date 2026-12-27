import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  searchDocuments,
  type SearchEndpoint,
  type SearchStreamResult,
} from "../../api/client";
import type { SearchRequest } from "../../api/types";
import { TraceIdLine } from "../../components/langfuse/TraceIdLine";
import { PlainText } from "../../components/PlainText";
import type { UploadGroupOption } from "../ingest/uploadTarget";
import { DEGRADED_LABELS } from "../search/searchLabels";

/** Wartości SimplyBota: `answer_max_docs`, `KNOWLEDGE_GROUPS`, `DECISION_THRESHOLD`. */
const SIMPLYBOT_TOP_K = 10;
const SIMPLYBOT_GROUP = "simplybot";
const SIMPLYBOT_THRESHOLD = 0.55;

const INPUT = "min-h-11 rounded-lg border border-slate-300 px-3";
const BUTTON =
  "min-h-11 rounded-lg px-4 text-sm font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600 disabled:cursor-not-allowed disabled:opacity-50";

type Column = {
  endpoint: SearchEndpoint;
  topK: number;
  result: SearchStreamResult | null;
  error: string | null;
};

function parseGroups(text: string): string[] {
  return [
    ...new Set(
      text
        .split(",")
        .map((g) => g.trim())
        .filter(Boolean),
    ),
  ];
}

export function SearchSimplyPage({ groups }: { groups: UploadGroupOption[] }) {
  const [query, setQuery] = useState("");
  const [groupsText, setGroupsText] = useState(SIMPLYBOT_GROUP);
  const [topK, setTopK] = useState(String(SIMPLYBOT_TOP_K));
  const [threshold, setThreshold] = useState(String(SIMPLYBOT_THRESHOLD));
  const [busy, setBusy] = useState(false);
  const [columns, setColumns] = useState<Column[]>([]);
  const abortRef = useRef<AbortController | null>(null);
  useEffect(() => () => abortRef.current?.abort(), []);

  const selected = parseGroups(groupsText);
  const topKValue = Number(topK);
  const thresholdValue = Number(threshold);
  const invalid = !query.trim()
    ? "Wpisz pytanie."
    : selected.length === 0
      ? "Podaj co najmniej jedną grupę."
      : !Number.isInteger(topKValue) || topKValue < 1 || topKValue > 30
        ? "top_k musi być liczbą całkowitą 1–30."
        : threshold.trim() === "" ||
            !(thresholdValue >= 0 && thresholdValue <= 1)
          ? "Próg musi być liczbą 0–1."
          : null;

  async function run(endpoints: SearchEndpoint[]) {
    if (invalid || busy) return;
    const controller = new AbortController();
    abortRef.current = controller;
    const body: SearchRequest = {
      query: query.trim(),
      scope: { group_ids: selected },
      top_k: topKValue,
      pipeline: { decision_threshold: thresholdValue },
    };
    setBusy(true);
    setColumns([]);
    const done = await Promise.all(
      endpoints.map(async (endpoint): Promise<Column> => {
        const column = { endpoint, topK: topKValue };
        try {
          const result = await searchDocuments(body, {
            endpoint,
            debug: true,
            signal: controller.signal,
          });
          return { ...column, result, error: null };
        } catch (err: unknown) {
          const error =
            err instanceof Error ? err.message : "Wyszukiwanie nieudane.";
          return { ...column, result: null, error };
        }
      }),
    );
    if (controller.signal.aborted) return;
    setColumns(done);
    setBusy(false);
  }

  function toggleGroup(id: string, on: boolean) {
    const next = on ? [...selected, id] : selected.filter((g) => g !== id);
    setGroupsText(next.join(", "));
  }

  return (
    <>
      <header className="mb-6 border-b border-slate-200 pb-4">
        <h1 className="text-2xl font-semibold tracking-tight">Search Simply</h1>
        <p className="mt-1 text-sm text-slate-600">
          <code className="text-xs">POST /v1/simplybot/search</code> —
          wyszukiwanie, którego używa SimplyBot. Każde uruchomienie to płatne
          wywołanie modeli.
        </p>
      </header>

      <form
        className="mb-6 grid gap-3"
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          void run(["/v1/simplybot/search"]);
        }}
      >
        <div className="grid gap-1 text-sm">
          <label htmlFor="ss-query">Pytanie (już przepisane)</label>
          <textarea
            id="ss-query"
            className="min-h-24 rounded-lg border border-slate-300 px-3 py-2"
            maxLength={2000}
            aria-describedby="ss-query-hint"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <p id="ss-query-hint" className="text-xs text-slate-600">
            Ten endpoint nie przepisuje ani nie normalizuje pytania przez LLM.
            Wpisz je tak, jak wysłałby je SimplyBot (po przepisaniu i usunięciu
            danych osobowych). Historii rozmowy i kanału SimplyBot nie wysyła.
          </p>
        </div>
        <fieldset className="grid gap-2 text-sm">
          <legend className="sr-only">Grupy dokumentów</legend>
          <label className="grid gap-1">
            Grupy dokumentów (identyfikatory po przecinku)
            <input
              className={INPUT}
              value={groupsText}
              onChange={(e) => setGroupsText(e.target.value)}
            />
          </label>
          {groups.length > 0 ? (
            <div className="flex flex-wrap gap-x-4">
              {groups.map((group) => (
                <label
                  key={group.group_id}
                  className="flex min-h-11 items-center gap-2"
                >
                  <input
                    type="checkbox"
                    checked={selected.includes(group.group_id)}
                    onChange={(e) =>
                      toggleGroup(group.group_id, e.target.checked)
                    }
                  />
                  {group.name}
                </label>
              ))}
            </div>
          ) : null}
        </fieldset>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="grid gap-1 text-sm">
            top_k (SimplyBot: {SIMPLYBOT_TOP_K})
            <input
              type="number"
              min={1}
              max={30}
              className={INPUT}
              value={topK}
              onChange={(e) => setTopK(e.target.value)}
            />
          </label>
          <label className="grid gap-1 text-sm">
            Próg Gemini Decisions (SimplyBot: {SIMPLYBOT_THRESHOLD})
            <input
              type="number"
              min={0}
              max={1}
              step={0.05}
              className={INPUT}
              value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
            />
          </label>
        </div>
        {query.trim() && invalid ? (
          <p role="alert" className="text-sm text-amber-900">
            {invalid}
          </p>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <button
            type="submit"
            className={`${BUTTON} bg-slate-900 text-white`}
            disabled={busy || invalid !== null}
          >
            Szukaj jak SimplyBot
          </button>
          <button
            type="button"
            className={`${BUTTON} border border-slate-300 bg-white`}
            disabled={busy || invalid !== null}
            onClick={() => void run(["/v1/simplybot/search", "/v1/search"])}
          >
            Porównaj z /v1/search (2 wywołania)
          </button>
        </div>
      </form>

      <p role="status" className="text-sm text-slate-600">
        {busy
          ? "Wyszukiwanie…"
          : columns.length > 0
            ? "Wyniki gotowe."
            : "Brak wyników — uruchom wyszukiwanie."}
      </p>
      <div
        className={`mt-3 grid gap-6 ${columns.length > 1 ? "xl:grid-cols-2" : ""}`}
      >
        {columns.map((column) => (
          <ResultColumn key={column.endpoint} column={column} />
        ))}
      </div>
    </>
  );
}

function ms(value: number | undefined): string {
  return value === undefined ? "—" : `${Math.round(value)} ms`;
}

function ResultColumn({ column }: { column: Column }) {
  const { endpoint, result, error, topK } = column;
  return (
    <section aria-label={`Wyniki ${endpoint}`} className="min-w-0">
      <h2 className="text-lg font-semibold">
        <code>{endpoint}</code>
      </h2>
      {error ? (
        <p role="alert" className="mt-2 text-sm text-red-800">
          {error}
        </p>
      ) : null}
      {result ? (
        <Result result={result} endpoint={endpoint} topK={topK} />
      ) : null}
    </section>
  );
}

function Result({
  result,
  endpoint,
  topK,
}: {
  result: SearchStreamResult;
  endpoint: SearchEndpoint;
  topK: number;
}) {
  const t = result.timings_ms;
  const decisions = result.stage_events.find(
    (e) => e.stage === "gemini_decisions",
  );
  // D-147: ta sama reguła co w backendzie (tylko endpoint SimplyBota).
  const bypassed =
    endpoint === "/v1/simplybot/search" &&
    decisions !== undefined &&
    decisions.candidates > 0 &&
    decisions.candidates < topK;
  const rerank = bypassed
    ? `pominięty — mniej kandydatów niż top_k (${decisions.candidates} < ${topK})`
    : result.degraded.includes("rerank_skipped")
      ? "pominięty — błąd lub rerank niedostępny"
      : ms(t.rerank);
  const decisionsNote = decisions
    ? [
        `kandydaci po filtrze: ${decisions.candidates}`,
        decisions.threshold != null ? `próg ${decisions.threshold}` : null,
        decisions.reason,
      ]
        .filter(Boolean)
        .join(", ")
    : null;
  // Tylko /v1/search: endpoint SimplyBota nie przepisuje pytania (D-145).
  const rewrite: Array<[string, string]> =
    t.rewrite === undefined
      ? []
      : [
          [
            "Rewrite",
            t.rewrite_ttft === undefined
              ? ms(t.rewrite)
              : `${ms(t.rewrite)} (pierwszy token: ${ms(t.rewrite_ttft)})`,
          ],
        ];
  const stages: Array<[string, string]> = [
    ...rewrite,
    ["Embedding", ms(t.embedding)],
    ["kNN", ms(t.knn)],
    ["BM25", ms(t.bm25)],
    ["Embedding + kNN + BM25 (równolegle)", ms(t.bm25_knn)],
    ["RRF", ms(t.rrf)],
    [
      "Gemini Decisions",
      decisionsNote
        ? `${ms(t.gemini_decisions)} (${decisionsNote})`
        : ms(t.gemini_decisions),
    ],
    ["Rerank", rerank],
    ["Razem", ms(t.total)],
  ];

  return (
    <div className="mt-2 grid gap-3">
      <p className="text-sm text-slate-700">
        query_class: {result.query_class} · abstain:{" "}
        {result.abstain ? "tak" : "nie"} · degraded:{" "}
        {result.degraded.length
          ? result.degraded.map((d) => DEGRADED_LABELS[d] ?? d).join(", ")
          : "brak"}
      </p>
      {result.rewritten_query ? (
        <p className="text-sm text-slate-700">
          Zapytanie po przetworzeniu: {result.rewritten_query}
        </p>
      ) : null}
      <TraceIdLine traceId={result.trace_id} />
      <table className="text-left text-sm" aria-label={`Etapy ${endpoint}`}>
        <tbody>
          {stages.map(([name, value]) => (
            <tr key={name} className="border-b border-slate-100">
              <th scope="row" className="py-1 pr-3 font-medium">
                {name}
              </th>
              <td className="py-1">{value}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {result.results.length === 0 ? (
        <p className="text-sm text-slate-600">Brak fragmentów.</p>
      ) : (
        <ol className="grid gap-2">
          {result.results.map((f) => (
            <li
              key={f.chunk_id}
              className="rounded-lg border border-slate-200 bg-white p-3"
            >
              <p className="text-sm font-medium">
                {f.rank}. {f.title}
              </p>
              <p className="text-xs text-slate-600">
                strona: {f.page ?? "—"} · sekcja: {f.section || "—"} · score:{" "}
                {f.score.toFixed(4)}
                {f.stages?.gemini_decisions?.p_yes != null
                  ? ` · p_yes: ${f.stages.gemini_decisions.p_yes.toFixed(2)}`
                  : ""}
              </p>
              <details>
                <summary className="min-h-11 cursor-pointer content-center text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-slate-600">
                  Treść fragmentu {f.rank}
                </summary>
                <PlainText
                  text={f.text}
                  className="whitespace-pre-wrap text-xs leading-relaxed text-slate-800"
                />
              </details>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
