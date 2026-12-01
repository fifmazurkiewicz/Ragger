import { useCallback, useEffect, useId, useState } from "react";
import {
  describeAdminHttpError,
  listAdminPrompts,
  putAdminPrompt,
  resetAdminPrompt,
} from "../../api/adminClient";
import type { AdminPrompt } from "../../api/adminTypes";
import { HttpError } from "../../api/http";

type Props = {
  enabled: boolean;
};

export function AdminPromptsPanel({ enabled }: Props) {
  const [items, setItems] = useState<AdminPrompt[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const editorId = useId();

  const refresh = useCallback(async () => {
    if (!enabled) return;
    setLoading(true);
    setError(null);
    try {
      const prompts = await listAdminPrompts();
      setItems(prompts);
      setSelected((prev) => {
        const next =
          prev && prompts.some((p) => p.name === prev)
            ? prev
            : (prompts[0]?.name ?? null);
        const current = prompts.find((p) => p.name === next);
        setDraft(current?.body ?? "");
        return next;
      });
    } catch (err) {
      if (err instanceof HttpError) {
        setError(describeAdminHttpError(err.status, err.body));
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Nie udało się wczytać promptów.");
      }
    } finally {
      setLoading(false);
    }
  }, [enabled]);

  useEffect(() => {
    // Pobranie danych z API przy montowaniu / zmianie `enabled`.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refresh();
  }, [refresh]);

  const current = items.find((p) => p.name === selected) ?? null;

  const select = (name: string) => {
    const prompt = items.find((p) => p.name === name);
    setSelected(name);
    setDraft(prompt?.body ?? "");
    setMessage(null);
  };

  const save = async () => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await putAdminPrompt(selected, draft);
      setItems((prev) =>
        prev.map((p) => (p.name === updated.name ? updated : p)),
      );
      setDraft(updated.body);
      setMessage("Zapisano nadpisanie promptu.");
    } catch (err) {
      if (err instanceof HttpError) {
        setError(describeAdminHttpError(err.status, err.body));
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Zapis nieudany.");
      }
    } finally {
      setBusy(false);
    }
  };

  const reset = async () => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await resetAdminPrompt(selected);
      await refresh();
      setMessage("Przywrócono domyślny prompt z repozytorium.");
    } catch (err) {
      if (err instanceof HttpError) {
        setError(describeAdminHttpError(err.status, err.body));
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Reset nieudany.");
      }
    } finally {
      setBusy(false);
    }
  };

  if (!enabled) return null;

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-lg font-medium">Prompty</h2>
      <p className="mt-1 text-sm text-slate-600">
        Nadpisania w SQLite (
        <code className="text-xs">GET/PUT /v1/admin/prompts</code>
        ). Bez nadpisania obowiązuje plik z{" "}
        <code className="text-xs">prompts/</code>.
      </p>
      {loading ? (
        <p className="mt-4 text-sm text-slate-600" role="status">
          Wczytywanie promptów…
        </p>
      ) : null}
      {error ? (
        <p
          className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-950"
          role="alert"
        >
          {error}
        </p>
      ) : null}
      {!loading && items.length > 0 ? (
        <div className="mt-4 grid gap-4 lg:grid-cols-[14rem_1fr]">
          <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
            {items.map((p) => (
              <li key={p.name}>
                <button
                  type="button"
                  className={`flex w-full flex-col items-start gap-0.5 px-3 py-2 text-left text-sm hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-slate-800 ${
                    selected === p.name ? "bg-slate-50 font-medium" : ""
                  }`}
                  onClick={() => select(p.name)}
                  aria-pressed={selected === p.name}
                >
                  <span>{p.name}</span>
                  <span className="text-xs text-slate-500">
                    {p.overridden ? "nadpisany" : "domyślny"}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <div className="grid gap-3">
            <div className="flex flex-col gap-1">
              <label htmlFor={editorId} className="text-sm font-medium">
                Treść {current?.name ?? ""}
              </label>
              <textarea
                id={editorId}
                className="min-h-64 rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs leading-relaxed"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                disabled={busy || !current}
                spellCheck={false}
              />
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="min-h-11 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white disabled:opacity-50"
                disabled={busy || !current || !draft.trim()}
                onClick={() => void save()}
              >
                {busy ? "Zapisywanie…" : "Zapisz"}
              </button>
              <button
                type="button"
                className="min-h-11 rounded-lg border border-slate-300 px-4 text-sm font-medium disabled:opacity-50"
                disabled={busy || !current?.overridden}
                onClick={() => void reset()}
              >
                Przywróć domyślny
              </button>
            </div>
            {message ? (
              <p
                className="text-sm text-slate-700"
                role="status"
                aria-live="polite"
              >
                {message}
              </p>
            ) : null}
          </div>
        </div>
      ) : null}
    </section>
  );
}
