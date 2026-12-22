import { PersistentDetails } from "../../components/ui/PersistentDetails";
import { DETAILS_STORAGE_KEYS } from "../../components/ui/detailsStorage";
import {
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

        {!valid ? (
          <p role="alert" className="text-sm text-red-700">
            Włącz co najmniej jeden z etapów BM25 lub kNN.
          </p>
        ) : null}
      </div>
    </PersistentDetails>
  );
}
