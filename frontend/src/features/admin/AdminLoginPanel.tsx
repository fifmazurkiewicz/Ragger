import { useId, useState } from "react";

export function AdminLoginPanel({
  busy,
  error,
  onSubmit,
}: {
  busy: boolean;
  error: string | null;
  onSubmit: (login: string, password: string) => void;
}) {
  const loginId = useId();
  const passwordId = useId();
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");

  return (
    <section
      aria-labelledby="admin-login-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id="admin-login-heading" className="text-lg font-medium">
        Logowanie administratora
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        <code className="text-xs">POST /v1/admin/login</code> → cookie{" "}
        <code className="text-xs">ragger_session</code>. Wycinek UI-01 przed
        pełnym AUTH-02 (konta użytkowników).
      </p>
      <form
        className="mt-4 flex max-w-md flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit(login.trim(), password);
        }}
      >
        <div className="flex flex-col gap-1">
          <label htmlFor={loginId} className="text-sm font-medium">
            Login
          </label>
          <input
            id={loginId}
            type="text"
            autoComplete="username"
            className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
            value={login}
            disabled={busy}
            onChange={(e) => setLogin(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={passwordId} className="text-sm font-medium">
            Hasło
          </label>
          <input
            id={passwordId}
            type="password"
            autoComplete="current-password"
            className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
            value={password}
            disabled={busy}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <button
          type="submit"
          className="min-h-11 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white disabled:opacity-50"
          disabled={busy || !login.trim() || !password}
        >
          {busy ? "Logowanie…" : "Zaloguj"}
        </button>
      </form>
      {error ? (
        <p className="mt-3 text-sm text-red-700" role="alert">
          {error}
        </p>
      ) : null}
    </section>
  );
}
