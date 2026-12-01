import { useId, useState } from "react";

/** Zakres długości hasła wymagany przez backend (AUTH-02/03), liczony w znakach. */
const PASSWORD_MIN_LENGTH = 12;
const PASSWORD_MAX_LENGTH = 256;

export function ChangePasswordPanel({
  onChangePassword,
}: {
  /** Rzuca Error z komunikatem do pokazania użytkownikowi. */
  onChangePassword: (current: string, next: string) => Promise<void>;
}) {
  const currentId = useId();
  const nextId = useId();
  const confirmId = useId();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const mismatch = confirm.length > 0 && next !== confirm;
  const same = next.length > 0 && next === current;
  // Backend liczy znaki (code points), nie jednostki UTF-16.
  const nextLength = [...next].length;
  const tooShort = nextLength > 0 && nextLength < PASSWORD_MIN_LENGTH;
  const tooLong = nextLength > PASSWORD_MAX_LENGTH;
  const canSubmit =
    !busy &&
    !!current &&
    !!next &&
    !tooShort &&
    !tooLong &&
    next === confirm &&
    next !== current;

  async function submit() {
    setBusy(true);
    setError(null);
    setDone(false);
    try {
      await onChangePassword(current, next);
      setCurrent("");
      setNext("");
      setConfirm("");
      setDone(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Nie udało się zmienić hasła.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      aria-labelledby="change-password-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id="change-password-heading" className="text-lg font-medium">
        Zmiana hasła
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        <code className="text-xs">POST /v1/auth/change-password</code> — zmiana
        własnego hasła.
      </p>
      <form
        className="mt-4 flex max-w-md flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (canSubmit) void submit();
        }}
      >
        <div className="flex flex-col gap-1">
          <label htmlFor={currentId} className="text-sm font-medium">
            Aktualne hasło
          </label>
          <input
            id={currentId}
            type="password"
            autoComplete="current-password"
            className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
            value={current}
            disabled={busy}
            onChange={(e) => setCurrent(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={nextId} className="text-sm font-medium">
            Nowe hasło
          </label>
          <input
            id={nextId}
            type="password"
            autoComplete="new-password"
            className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
            value={next}
            disabled={busy}
            onChange={(e) => setNext(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={confirmId} className="text-sm font-medium">
            Powtórz nowe hasło
          </label>
          <input
            id={confirmId}
            type="password"
            autoComplete="new-password"
            className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
            value={confirm}
            disabled={busy}
            onChange={(e) => setConfirm(e.target.value)}
          />
        </div>
        {tooShort ? (
          <p className="text-sm text-amber-800" role="status">
            Nowe hasło musi mieć co najmniej {PASSWORD_MIN_LENGTH} znaków.
          </p>
        ) : null}
        {tooLong ? (
          <p className="text-sm text-amber-800" role="status">
            Nowe hasło może mieć najwyżej {PASSWORD_MAX_LENGTH} znaków.
          </p>
        ) : null}
        {mismatch ? (
          <p className="text-sm text-amber-800" role="status">
            Nowe hasła nie są identyczne.
          </p>
        ) : null}
        {same ? (
          <p className="text-sm text-amber-800" role="status">
            Nowe hasło musi różnić się od aktualnego.
          </p>
        ) : null}
        <button
          type="submit"
          className="min-h-11 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white disabled:opacity-50"
          disabled={!canSubmit}
        >
          {busy ? "Zapisywanie…" : "Zmień hasło"}
        </button>
      </form>
      {error ? (
        <p className="mt-3 text-sm text-red-700" role="alert">
          {error}
        </p>
      ) : null}
      {done ? (
        <p className="mt-3 text-sm text-emerald-800" role="status">
          Hasło zostało zmienione.
        </p>
      ) : null}
    </section>
  );
}
