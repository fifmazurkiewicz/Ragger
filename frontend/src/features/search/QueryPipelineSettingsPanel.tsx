import { useState } from "react";
import { PersistentDetails } from "../../components/ui/PersistentDetails";
import { DETAILS_STORAGE_KEYS } from "../../components/ui/detailsStorage";
import {
  DECISION_THRESHOLD_MAX,
  DECISION_THRESHOLD_MIN,
  DECISION_THRESHOLD_STEP,
  type QueryPipelineSettings,
  isThresholdValid,
} from "./queryPipelineSettings";

export function QueryPipelineSettingsPanel({
  settings,
  onChange,
}: {
  settings: QueryPipelineSettings;
  onChange: (next: QueryPipelineSettings) => void;
}) {
  const stagesOk = settings.stages.bm25 || settings.stages.knn;
  const decisionOff = settings.decider === "none";
  const thresholdOk = isThresholdValid(settings.decisionThreshold);
  const [thresholdText, setThresholdText] = useState(
    String(settings.decisionThreshold),
  );
  const setStage = (key: "bm25" | "knn" | "rerank", value: boolean) => {
    onChange({
      ...settings,
      stages: { ...settings.stages, [key]: value },
    });
  };

  return (
    <PersistentDetails
      storageKey={DETAILS_STORAGE_KEYS.queryPipeline}
      className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1"
      summary={
        <span className="text-sm font-medium text-slate-800">
          Ustawienia zapytania
        </span>
      }
    >
      <div className="space-y-3 pb-2 pt-1 text-sm text-slate-700">
        <fieldset className="space-y-2">
          <legend className="text-xs font-semibold uppercase tracking-wide text-slate-600">
            Etapy
          </legend>
          {(
            [
              ["bm25", "BM25"],
              ["knn", "kNN"],
              ["rerank", "Cohere rerank"],
            ] as const
          ).map(([key, label]) => (
            <label key={key} className="flex min-h-11 items-center gap-2">
              <input
                type="checkbox"
                className="size-4 rounded border-slate-300"
                checked={settings.stages[key]}
                onChange={(e) => setStage(key, e.target.checked)}
              />
              {label}
            </label>
          ))}
        </fieldset>

        <fieldset className="space-y-2">
          <legend className="text-xs font-semibold uppercase tracking-wide text-slate-600">
            Etap decyzji (filtr trafności)
          </legend>
          <label className="flex min-h-11 items-center gap-2">
            <input
              type="checkbox"
              className="size-4 rounded border-slate-300"
              checked={settings.decider !== "none"}
              onChange={(e) =>
                onChange({
                  ...settings,
                  decider: e.target.checked ? "gemini_decisions" : "none",
                })
              }
            />
            Gemini Decisions
          </label>
          <div className="space-y-1">
            <label
              htmlFor="decision-threshold"
              className={`block font-medium ${decisionOff ? "text-slate-400" : ""}`}
            >
              Próg trafności Gemini Decisions
            </label>
            <input
              id="decision-threshold"
              type="number"
              inputMode="decimal"
              className="min-h-11 w-28 rounded border border-slate-300 px-2 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-400"
              min={DECISION_THRESHOLD_MIN}
              max={DECISION_THRESHOLD_MAX}
              step={DECISION_THRESHOLD_STEP}
              disabled={decisionOff}
              value={thresholdText}
              aria-describedby="decision-threshold-hint"
              aria-invalid={!thresholdOk}
              onChange={(e) => {
                setThresholdText(e.target.value);
                const n = e.target.value === "" ? NaN : Number(e.target.value);
                onChange({ ...settings, decisionThreshold: n });
              }}
            />
            <p
              id="decision-threshold-hint"
              className={`text-xs ${decisionOff ? "text-slate-400" : "text-slate-600"}`}
            >
              Od {DECISION_THRESHOLD_MIN} do {DECISION_THRESHOLD_MAX}, krok{" "}
              {DECISION_THRESHOLD_STEP}. Wyżej = mniej, ale pewniejszych
              fragmentów. Domyślnie 0.75.
            </p>
            {!thresholdOk && !decisionOff ? (
              <p role="alert" className="text-sm text-red-700">
                Podaj próg od {DECISION_THRESHOLD_MIN} do{" "}
                {DECISION_THRESHOLD_MAX}.
              </p>
            ) : null}
          </div>
        </fieldset>

        <fieldset className="space-y-2">
          <legend className="text-xs font-semibold uppercase tracking-wide text-slate-600">
            {settings.decider === "none"
              ? "Agent (wolniejsze; wymaga włączonego etapu decyzji)"
              : "Agent (wolniejsze, dodatkowe wywołania Gemini decisions)"}
          </legend>
          {(
            [
              ["search_loop", "Pętla wyszukiwania (do 3 kroków)"],
              ["verify_grounding", "Weryfikacja ugruntowania odpowiedzi"],
            ] as const
          ).map(([key, label]) => (
            <label key={key} className="flex min-h-11 items-center gap-2">
              <input
                type="checkbox"
                className="size-4 rounded border-slate-300"
                checked={settings.agent[key]}
                onChange={(e) =>
                  onChange({
                    ...settings,
                    agent: { ...settings.agent, [key]: e.target.checked },
                  })
                }
              />
              {label}
            </label>
          ))}
        </fieldset>

        {!stagesOk ? (
          <p role="alert" className="text-sm text-red-700">
            Włącz co najmniej jeden z etapów BM25 lub kNN.
          </p>
        ) : null}
      </div>
    </PersistentDetails>
  );
}
