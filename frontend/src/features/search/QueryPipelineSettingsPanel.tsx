import { PersistentDetails } from "../../components/ui/PersistentDetails";
import { DETAILS_STORAGE_KEYS } from "../../components/ui/detailsStorage";
import {
  GEMINI_DECISION_MODELS,
  type PipelineDecider,
  type QueryPipelineSettings,
  isPipelineValid,
} from "./queryPipelineSettings";

export function QueryPipelineSettingsPanel({
  settings,
  onChange,
}: {
  settings: QueryPipelineSettings;
  onChange: (next: QueryPipelineSettings) => void;
}) {
  const valid = isPipelineValid(settings);
  const setStage = (
    key: keyof QueryPipelineSettings["stages"],
    value: boolean,
  ) => {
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
              ["drex", "Drex Max"],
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

        <label className="flex flex-col gap-1">
          <span className="text-xs font-semibold uppercase tracking-wide text-slate-600">
            Etap decyzji (filtr trafności)
          </span>
          <select
            className="min-h-11 rounded-lg border border-slate-300 bg-white px-3 text-sm"
            value={settings.decider}
            onChange={(e) =>
              onChange({
                ...settings,
                decider: e.target.value as PipelineDecider,
              })
            }
          >
            <option value="drex_max">Drex Max</option>
            <option value="gemini_decisions">Gemini decisions</option>
            <option value="none">brak</option>
          </select>
        </label>

        {settings.decider === "gemini_decisions" ? (
          <label className="flex flex-col gap-1">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-600">
              Model Gemini decisions (OpenRouter)
            </span>
            <select
              className="min-h-11 rounded-lg border border-slate-300 bg-white px-3 text-sm"
              value={settings.gemini_model}
              onChange={(e) =>
                onChange({
                  ...settings,
                  gemini_model: e.target
                    .value as QueryPipelineSettings["gemini_model"],
                })
              }
            >
              {GEMINI_DECISION_MODELS.map((id) => (
                <option key={id} value={id}>
                  {id}
                </option>
              ))}
            </select>
          </label>
        ) : null}

        <fieldset className="space-y-2">
          <legend className="text-xs font-semibold uppercase tracking-wide text-slate-600">
            Agent (wolniejsze, dodatkowe wywołania Drex)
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

        {!valid ? (
          <p role="alert" className="text-sm text-red-700">
            Włącz co najmniej jeden z etapów BM25 lub kNN.
          </p>
        ) : null}
      </div>
    </PersistentDetails>
  );
}
