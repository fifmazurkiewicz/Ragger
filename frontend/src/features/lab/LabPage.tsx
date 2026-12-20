import { useMemo, useState } from "react";
import { ChunkContentDisclosure } from "../../components/search/ChunkContentDisclosure";
import {
  parseExperimentRun,
  type ExperimentRun,
  type LabConfigResult,
} from "./experimentRun";
import {
  DEFAULT_CHUNKS,
  DEFAULT_MAX_COST_USD,
  DEFAULT_TOP_KS,
  DEFAULT_UNIT_COST_USD,
  estimateLabPlan,
  formatUsd,
  parseIntList,
  planLabConfigs,
  subsetCaseCount,
} from "./labPlan";
import { paretoFrontIds } from "./pareto";

type SortKey = "quality" | "p50" | "p95" | "cost" | "context";

const SORT_LABEL: Record<SortKey, string> = {
  quality: "jakość",
  p50: "p50",
  p95: "p95",
  cost: "koszt",
  context: "kontekst",
};

function pct(value: number): string {
  return `${(value * 100).toFixed(0)}%`;
}

function configValue(config: LabConfigResult, key: SortKey): number {
  if (key === "quality") return config.summary.quality.hit_at_k;
  if (key === "p50") return config.summary.latency_ms.p50;
  if (key === "p95") return config.summary.latency_ms.p95;
  if (key === "cost") return config.summary.cost_usd;
  return config.summary.context_chars_mean;
}

export function LabPage() {
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [run, setRun] = useState<ExperimentRun | null>(null);
  const [sortKey, setSortKey] = useState<SortKey | null>(null);
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [heatMetric, setHeatMetric] = useState<"hit_at_k" | "p95" | "cost_usd">(
    "hit_at_k",
  );
  const [selectedCase, setSelectedCase] = useState<string | null>(null);
  const [chunksText, setChunksText] = useState(DEFAULT_CHUNKS.join(","));
  const [topKsText, setTopKsText] = useState(DEFAULT_TOP_KS.join(","));
  const [grid, setGrid] = useState(false);
  const [phase, setPhase] = useState<"retrieval" | "answer">("retrieval");
  const [subset, setSubset] = useState("all");
  const [repeats, setRepeats] = useState(1);
  const [unitCost, setUnitCost] = useState(String(DEFAULT_UNIT_COST_USD));
  const [maxCost, setMaxCost] = useState(String(DEFAULT_MAX_COST_USD));
  const [approvedUsd, setApprovedUsd] = useState<number | null>(null);

  const chunkValues = parseIntList(chunksText);
  const topKValues = parseIntList(topKsText);
  const gridOk = chunkValues.length > 0 && topKValues.length > 0;
  const planned = useMemo(
    () => planLabConfigs(chunkValues, topKValues, grid),
    [chunkValues, topKValues, grid],
  );
  const unit = unitCost.trim() === "" ? null : Number(unitCost);
  const unitOk = unit != null && Number.isFinite(unit) && unit > 0;
  const maxCostUsd = Number(maxCost);
  const maxCostOk = Number.isFinite(maxCostUsd) && maxCostUsd > 0;
  const estimate = estimateLabPlan({
    nConfigs: planned.length,
    nCases: subsetCaseCount(subset),
    repeats,
    phase,
    unitCostUsd: unitOk ? unit : null,
  });
  const overLimit =
    estimate.estimatedUsd != null &&
    maxCostOk &&
    estimate.estimatedUsd > maxCostUsd;
  const canConfirm =
    gridOk &&
    estimate.estimatedUsd != null &&
    maxCostOk &&
    !overLimit &&
    estimate.estimatedUsd >= 0;

  async function onFile(file: File | undefined) {
    if (!file) return;
    setLoading(true);
    setLoadError(null);
    setSelectedCase(null);
    try {
      const parsed = parseExperimentRun(await file.text());
      if (!parsed.ok) {
        setRun(null);
        setLoadError(parsed.error);
        return;
      }
      setRun(parsed.run);
    } catch {
      setRun(null);
      setLoadError("Nie udało się odczytać pliku.");
    } finally {
      setLoading(false);
    }
  }

  const sorted = useMemo(() => {
    if (!run) return [];
    if (!sortKey) return run.configs;
    return [...run.configs].sort((a, b) => {
      const delta = configValue(a, sortKey) - configValue(b, sortKey);
      return sortDir === "asc" ? delta : -delta;
    });
  }, [run, sortKey, sortDir]);

  const pareto = useMemo(() => {
    if (!run) return new Set<string>();
    return paretoFrontIds(
      run.configs.map((config) => ({
        id: config.config_id,
        quality: config.summary.quality.hit_at_k,
        p95: config.summary.latency_ms.p95,
      })),
    );
  }, [run]);

  function toggleSort(key: SortKey) {
    if (sortKey === key) {
      setSortDir((dir) => (dir === "desc" ? "asc" : "desc"));
      return;
    }
    setSortKey(key);
    setSortDir(key === "quality" ? "desc" : "asc");
  }

  const caseIds = run
    ? [
        ...new Set(
          run.configs.flatMap((config) => config.cases.map((c) => c.case_id)),
        ),
      ]
    : [];

  return (
    <>
      <header className="mb-6 border-b border-slate-200 pb-4">
        <h1 className="text-2xl font-semibold tracking-tight">
          Laboratorium · chunk × top_k
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Wpływ wielkości fragmentów i liczby dokumentów na jakość i czas.
          Wyniki z pliku experiment-run.v1; płatny przebieg uruchamia właściciel
          z CLI po zgodzie na koszt.
        </p>
      </header>

      <section className="mb-8 grid gap-4" aria-labelledby="lab-plan-heading">
        <h2 id="lab-plan-heading" className="text-lg font-semibold">
          Podgląd planu
        </h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <label className="grid gap-1 text-sm">
            Rozmiary fragmentów
            <input
              className="min-h-11 rounded-lg border border-slate-300 px-3"
              value={chunksText}
              onChange={(event) => {
                setChunksText(event.target.value);
                setApprovedUsd(null);
              }}
            />
          </label>
          <label className="grid gap-1 text-sm">
            Wartości top_k
            <input
              className="min-h-11 rounded-lg border border-slate-300 px-3"
              value={topKsText}
              onChange={(event) => {
                setTopKsText(event.target.value);
                setApprovedUsd(null);
              }}
            />
          </label>
          <label className="grid gap-1 text-sm">
            Faza
            <select
              className="min-h-11 rounded-lg border border-slate-300 px-3"
              value={phase}
              onChange={(event) => {
                setPhase(event.target.value as "retrieval" | "answer");
                setApprovedUsd(null);
              }}
            >
              <option value="retrieval">retrieval</option>
              <option value="answer">answer</option>
            </select>
          </label>
          <label className="grid gap-1 text-sm">
            Podzbiór
            <select
              className="min-h-11 rounded-lg border border-slate-300 px-3"
              value={subset}
              onChange={(event) => {
                setSubset(event.target.value);
                setApprovedUsd(null);
              }}
            >
              <option value="all">all (94)</option>
              <option value="lab-core">lab-core (30)</option>
              <option value="abstain">abstain (20)</option>
            </select>
          </label>
          <label className="grid gap-1 text-sm">
            Powtórzenia
            <input
              type="number"
              min={1}
              className="min-h-11 rounded-lg border border-slate-300 px-3"
              value={repeats}
              onChange={(event) => {
                setRepeats(Number(event.target.value) || 1);
                setApprovedUsd(null);
              }}
            />
          </label>
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={grid}
              onChange={(event) => {
                setGrid(event.target.checked);
                setApprovedUsd(null);
              }}
            />
            Pełna siatka
          </label>
          <label className="grid gap-1 text-sm">
            Koszt jednostkowy (USD, domyślnie 0,003 jak dry-run)
            <input
              className="min-h-11 rounded-lg border border-slate-300 px-3"
              inputMode="decimal"
              value={unitCost}
              onChange={(event) => {
                setUnitCost(event.target.value);
                setApprovedUsd(null);
              }}
            />
          </label>
          <label className="grid gap-1 text-sm">
            Limit przebiegu (USD)
            <input
              className="min-h-11 rounded-lg border border-slate-300 px-3"
              inputMode="decimal"
              value={maxCost}
              onChange={(event) => {
                setMaxCost(event.target.value);
                setApprovedUsd(null);
              }}
            />
          </label>
        </div>
        <p className="text-sm text-slate-700">
          Konfiguracje: {planned.length} (
          {planned.map((c) => `c${c.chunk_max_chars}-k${c.top_k}`).join(", ")}).
          Wywołania: {estimate.calls}. Szacunek kosztu:{" "}
          {estimate.estimatedUsd == null
            ? "nieznany — podaj koszt jednostkowy z --trial"
            : `${formatUsd(estimate.estimatedUsd)} USD`}
          . Czas: {estimate.calls} wywołań sekwencyjnych (dry-run nie mierzy
          sekund).
        </p>
        {!gridOk ? (
          <p role="status" className="text-sm font-medium text-amber-900">
            Podaj co najmniej jeden rozmiar fragmentu i jedną wartość top_k.
          </p>
        ) : !maxCostOk ? (
          <p role="status" className="text-sm font-medium text-amber-900">
            Niepoprawny limit przebiegu — podaj liczbę większą od zera.
          </p>
        ) : overLimit ? (
          <p role="status" className="text-sm font-medium text-amber-900">
            Przekroczony limit: szacunek {formatUsd(estimate.estimatedUsd ?? 0)}{" "}
            USD &gt; {formatUsd(maxCostUsd)} USD.
          </p>
        ) : (
          <p role="status" className="sr-only">
            Plan w limicie
          </p>
        )}
        <button
          type="button"
          className="min-h-11 w-fit rounded-lg bg-slate-900 px-4 text-sm font-medium text-white disabled:cursor-not-allowed disabled:bg-slate-400 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600"
          disabled={!canConfirm}
          onClick={() => setApprovedUsd(estimate.estimatedUsd)}
        >
          {estimate.estimatedUsd == null
            ? "Potwierdzam koszt"
            : `Potwierdzam koszt ${formatUsd(estimate.estimatedUsd)} USD`}
        </button>
        {approvedUsd != null ? (
          <p className="text-sm text-slate-800">
            Zatwierdzono {formatUsd(approvedUsd)} USD. Uruchom lokalnie:{" "}
            <code className="text-xs">
              {`ragger-bench lab --chunks ${chunkValues.join(",")} --top-ks ${topKValues.join(",")} --phase ${phase} --subset ${subset} --repeats ${repeats}${grid ? " --grid" : ""} --max-cost-usd ${formatUsd(maxCostUsd)} --unit-cost-usd ${unitCost} --approve-cost-usd ${formatUsd(approvedUsd)} --qdrant-url http://127.0.0.1:26333`}
            </code>
          </p>
        ) : null}
      </section>

      <section className="mb-8 grid gap-3" aria-labelledby="lab-load-heading">
        <h2 id="lab-load-heading" className="text-lg font-semibold">
          Wyniki przebiegu
        </h2>
        <label className="grid gap-1 text-sm">
          Plik wyników eksperymentu
          <input
            type="file"
            accept="application/json,.json"
            className="min-h-11"
            onChange={(event) => void onFile(event.target.files?.[0])}
          />
        </label>
        {loading ? (
          <p role="status" className="text-sm text-slate-600">
            Wczytywanie pliku…
          </p>
        ) : null}
        {loadError ? (
          <p role="alert" className="text-sm text-red-800">
            {loadError}
          </p>
        ) : null}
        {!run && !loadError && !loading ? (
          <p className="text-sm text-slate-600">
            Wczytaj plik experiment-run.v1, żeby zobaczyć tabelę i wykresy.
          </p>
        ) : null}
      </section>

      {run ? (
        <LabResults
          run={run}
          sorted={sorted}
          pareto={pareto}
          sortKey={sortKey}
          onSort={toggleSort}
          heatMetric={heatMetric}
          onHeatMetric={setHeatMetric}
          caseIds={caseIds}
          selectedCase={selectedCase}
          onSelectCase={setSelectedCase}
        />
      ) : null}
    </>
  );
}

function LabResults({
  run,
  sorted,
  pareto,
  sortKey,
  onSort,
  heatMetric,
  onHeatMetric,
  caseIds,
  selectedCase,
  onSelectCase,
}: {
  run: ExperimentRun;
  sorted: LabConfigResult[];
  pareto: Set<string>;
  sortKey: SortKey | null;
  onSort: (key: SortKey) => void;
  heatMetric: "hit_at_k" | "p95" | "cost_usd";
  onHeatMetric: (metric: "hit_at_k" | "p95" | "cost_usd") => void;
  caseIds: string[];
  selectedCase: string | null;
  onSelectCase: (id: string) => void;
}) {
  const chunks = [
    ...new Set(run.configs.map((config) => config.params.chunk_max_chars)),
  ].sort((a, b) => a - b);
  const topKs = [
    ...new Set(run.configs.map((config) => config.params.top_k)),
  ].sort((a, b) => a - b);
  const byPair = new Map(
    run.configs.map((config) => [
      `${config.params.chunk_max_chars}:${config.params.top_k}`,
      config,
    ]),
  );
  const kinds = [
    ...new Set(run.configs.flatMap((config) => Object.keys(config.by_kind))),
  ];
  const heatValues = run.configs.map((config) =>
    heatMetric === "hit_at_k"
      ? config.summary.quality.hit_at_k
      : heatMetric === "p95"
        ? config.summary.latency_ms.p95
        : config.summary.cost_usd,
  );
  const heatMin = Math.min(...heatValues);
  const heatMax = Math.max(...heatValues);
  const maxP95 = Math.max(
    ...run.configs.map((c) => c.summary.latency_ms.p95),
    1,
  );
  const selected = selectedCase
    ? run.configs.map((config) => ({
        config,
        row: config.cases.find((item) => item.case_id === selectedCase),
      }))
    : [];

  return (
    <div className="grid gap-8">
      {run.warnings.length > 0 ? (
        <ul className="list-disc pl-5 text-sm text-amber-900">
          {run.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      ) : null}
      {run.budget.aborted ? (
        <p role="status" className="text-sm text-amber-900">
          Przebieg przerwany budżetem
          {run.budget.abort_reason ? `: ${run.budget.abort_reason}` : ""}.
        </p>
      ) : null}

      <div className="overflow-x-auto">
        <table
          className="min-w-full border-collapse text-left text-sm"
          aria-label="Konfiguracje"
        >
          <caption className="mb-2 text-left font-medium">
            Konfiguracje przebiegu {run.run_id} (baza {run.baseline_config_id})
          </caption>
          <thead>
            <tr className="border-b border-slate-200">
              <th className="px-2 py-2">config</th>
              <th className="px-2 py-2">chunk</th>
              <th className="px-2 py-2">top_k</th>
              {(Object.keys(SORT_LABEL) as SortKey[]).map((key) => (
                <th key={key} className="px-2 py-2">
                  <button
                    type="button"
                    className="min-h-11 font-medium underline-offset-2 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600"
                    onClick={() => onSort(key)}
                    aria-pressed={sortKey === key}
                  >
                    {SORT_LABEL[key]}
                  </button>
                </th>
              ))}
              <th className="px-2 py-2">Pareto</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((config) => (
              <tr key={config.config_id} className="border-b border-slate-100">
                <td className="px-2 py-2 font-mono text-xs">
                  {config.config_id}
                </td>
                <td className="px-2 py-2">{config.params.chunk_max_chars}</td>
                <td className="px-2 py-2">{config.params.top_k}</td>
                <td className="px-2 py-2">
                  {pct(config.summary.quality.hit_at_k)}
                </td>
                <td className="px-2 py-2">{config.summary.latency_ms.p50}</td>
                <td className="px-2 py-2">{config.summary.latency_ms.p95}</td>
                <td className="px-2 py-2">{config.summary.cost_usd}</td>
                <td className="px-2 py-2">
                  {config.summary.context_chars_mean}
                </td>
                <td className="px-2 py-2">
                  {pareto.has(config.config_id) ? "tak" : "nie"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <figure>
        <svg
          role="img"
          aria-label="Jakość względem p95"
          viewBox="0 0 320 200"
          className="h-52 w-full max-w-xl rounded-lg border border-slate-200 bg-white"
        >
          <title>Jakość względem p95</title>
          {run.configs.map((config) => {
            const x = 30 + (config.summary.latency_ms.p95 / maxP95) * 260;
            const y = 170 - config.summary.quality.hit_at_k * 140;
            return (
              <g key={config.config_id}>
                <circle
                  cx={x}
                  cy={y}
                  r={pareto.has(config.config_id) ? 6 : 4}
                  className={
                    pareto.has(config.config_id)
                      ? "fill-slate-900"
                      : "fill-slate-400"
                  }
                />
                <text
                  x={x + 8}
                  y={y + 4}
                  className="fill-slate-700 text-[10px]"
                >
                  {config.config_id}
                </text>
              </g>
            );
          })}
        </svg>
        <figcaption className="mt-2 text-sm text-slate-600">
          Ciemniejsze punkty leżą na froncie Pareto (wyższa jakość, niższe p95).
        </figcaption>
      </figure>
      <table
        className="min-w-full text-left text-sm"
        aria-label="Pareto jakość vs p95"
      >
        <caption className="mb-2 text-left font-medium">
          Odpowiednik tabelaryczny wykresu Pareto
        </caption>
        <thead>
          <tr className="border-b border-slate-200">
            <th className="px-2 py-2">config</th>
            <th className="px-2 py-2">hit@k</th>
            <th className="px-2 py-2">p95</th>
            <th className="px-2 py-2">na froncie</th>
          </tr>
        </thead>
        <tbody>
          {run.configs.map((config) => (
            <tr key={config.config_id} className="border-b border-slate-100">
              <td className="px-2 py-2 font-mono text-xs">
                {config.config_id}
              </td>
              <td className="px-2 py-2">
                {pct(config.summary.quality.hit_at_k)}
              </td>
              <td className="px-2 py-2">{config.summary.latency_ms.p95}</td>
              <td className="px-2 py-2">
                {pareto.has(config.config_id) ? "tak" : "nie"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <div>
        <label className="mb-2 grid max-w-xs gap-1 text-sm">
          Metryka mapy ciepła
          <select
            className="min-h-11 rounded-lg border border-slate-300 px-3"
            value={heatMetric}
            onChange={(event) =>
              onHeatMetric(
                event.target.value as "hit_at_k" | "p95" | "cost_usd",
              )
            }
          >
            <option value="hit_at_k">hit@k</option>
            <option value="p95">p95</option>
            <option value="cost_usd">koszt</option>
          </select>
        </label>
        <div className="overflow-x-auto">
          <table
            className="min-w-full text-left text-sm"
            aria-label="Mapa ciepła chunk × top_k"
          >
            <caption className="mb-2 text-left font-medium">
              Mapa ciepła: wiersze = chunk, kolumny = top_k. Ciemniejsza komórka
              oznacza korzystniejszą wartość wybranej metryki; liczba zostaje w
              komórce.
            </caption>
            <thead>
              <tr>
                <th className="px-2 py-2">chunk \ top_k</th>
                {topKs.map((topK) => (
                  <th key={topK} className="px-2 py-2">
                    {topK}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {chunks.map((chunk) => (
                <tr key={chunk}>
                  <th className="px-2 py-2">{chunk}</th>
                  {topKs.map((topK) => {
                    const config = byPair.get(`${chunk}:${topK}`);
                    const value = !config
                      ? null
                      : heatMetric === "hit_at_k"
                        ? config.summary.quality.hit_at_k
                        : heatMetric === "p95"
                          ? config.summary.latency_ms.p95
                          : config.summary.cost_usd;
                    const tone =
                      value == null || heatMax === heatMin
                        ? 0
                        : heatMetric === "hit_at_k"
                          ? (value - heatMin) / (heatMax - heatMin)
                          : 1 - (value - heatMin) / (heatMax - heatMin);
                    return (
                      <td
                        key={topK}
                        className="px-2 py-2"
                        style={
                          value == null
                            ? undefined
                            : {
                                backgroundColor: `rgba(15, 23, 42, ${0.08 + tone * 0.28})`,
                              }
                        }
                      >
                        {value == null
                          ? "—"
                          : heatMetric === "hit_at_k"
                            ? pct(value)
                            : value}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table
          className="min-w-full text-left text-sm"
          aria-label="Wyniki według rodzaju"
        >
          <caption className="mb-2 text-left font-medium">
            Rozbicie według rodzaju pytania
          </caption>
          <thead>
            <tr className="border-b border-slate-200">
              <th className="px-2 py-2">config</th>
              {kinds.map((kind) => (
                <th key={kind} className="px-2 py-2">
                  {kind}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {run.configs.map((config) => (
              <tr key={config.config_id} className="border-b border-slate-100">
                <td className="px-2 py-2 font-mono text-xs">
                  {config.config_id}
                </td>
                {kinds.map((kind) => (
                  <td key={kind} className="px-2 py-2">
                    {config.by_kind[kind]
                      ? `${pct(config.by_kind[kind].hit_at_k)} · n=${config.by_kind[kind].n}`
                      : "—"}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="overflow-x-auto">
        <table
          className="min-w-full text-left text-sm"
          aria-label="Porównania względem bazy"
        >
          <caption className="mb-2 text-left font-medium">
            Porównania sparowane względem {run.baseline_config_id}
          </caption>
          <thead>
            <tr className="border-b border-slate-200">
              <th className="px-2 py-2">config</th>
              <th className="px-2 py-2">metryka</th>
              <th className="px-2 py-2">delta</th>
              <th className="px-2 py-2">wiarygodność</th>
              <th className="px-2 py-2">werdykt</th>
            </tr>
          </thead>
          <tbody>
            {run.comparisons.map((comparison) => (
              <tr
                key={`${comparison.config_id}-${comparison.metric}`}
                className="border-b border-slate-100"
              >
                <td className="px-2 py-2 font-mono text-xs">
                  {comparison.config_id}
                </td>
                <td className="px-2 py-2">{comparison.metric}</td>
                <td className="px-2 py-2">{comparison.delta}</td>
                <td className="px-2 py-2">
                  {comparison.reliable ? "wiarygodne" : "niewiarygodne"}
                </td>
                <td className="px-2 py-2">
                  {!comparison.reliable
                    ? "brak werdyktu"
                    : comparison.delta > 0
                      ? "lepsze"
                      : comparison.delta < 0
                        ? "gorsze"
                        : "bez zmiany"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <section aria-labelledby="lab-case-heading">
        <h2 id="lab-case-heading" className="text-lg font-semibold">
          Przypadki
        </h2>
        <p className="mt-1 text-sm text-slate-600">
          Plik wyniku nie zawiera treści pytania — tylko identyfikator
          przypadku.
        </p>
        <ul className="mt-3 flex flex-wrap gap-2">
          {caseIds.map((caseId) => (
            <li key={caseId}>
              <button
                type="button"
                className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600"
                onClick={() => onSelectCase(caseId)}
              >
                {caseId}
              </button>
            </li>
          ))}
        </ul>
        {selectedCase ? (
          <div className="mt-4 overflow-x-auto">
            <table
              className="min-w-full text-left text-sm"
              aria-label="Drill-down przypadku"
            >
              <caption className="mb-2 text-left font-medium">
                Przypadek {selectedCase}: ranga dowodu w każdej konfiguracji.
                Treść fragmentu pochodzi z GET /v1/chunks/{"{id}"} bieżącego
                API. Jeśli kolekcja eksperymentalna nie jest podpięta, API
                zwróci błąd — wynik nie zawiera treści.
              </caption>
              <thead>
                <tr className="border-b border-slate-200">
                  <th className="px-2 py-2">config</th>
                  <th className="px-2 py-2">kolekcja</th>
                  <th className="px-2 py-2">ranga dowodu</th>
                  <th className="px-2 py-2">degraded</th>
                  <th className="px-2 py-2">error_code</th>
                  <th className="px-2 py-2">fragmenty</th>
                </tr>
              </thead>
              <tbody>
                {selected.map(({ config, row }) => (
                  <tr
                    key={config.config_id}
                    className="border-b border-slate-100"
                  >
                    <td className="px-2 py-2 font-mono text-xs">
                      {config.config_id}
                    </td>
                    <td className="px-2 py-2 font-mono text-xs">
                      {config.collection}
                    </td>
                    <td className="px-2 py-2">
                      {row?.first_evidence_rank ?? "—"}
                    </td>
                    <td className="px-2 py-2">
                      {row?.degraded.length ? row.degraded.join(", ") : "—"}
                    </td>
                    <td className="px-2 py-2">{row?.error_code ?? "—"}</td>
                    <td className="px-2 py-2">
                      {row?.returned_chunk_ids.map((chunkId) => (
                        <ChunkContentDisclosure
                          key={chunkId}
                          chunkId={chunkId}
                          scoreLabel="lab"
                        />
                      )) ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </section>
    </div>
  );
}
