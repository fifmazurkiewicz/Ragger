import { useCallback, useEffect, useId, useState } from "react";
import {
  createAdminUser,
  describeAdminHttpError,
  listAdminUsers,
  resetAdminUserPassword,
} from "../../api/adminClient";
import type { AdminUser, AdminUserRole } from "../../api/adminTypes";
import { HttpError } from "../../api/http";
import {
  PASSWORD_MAX_LENGTH,
  PASSWORD_MIN_LENGTH,
  passwordLengthProblem,
} from "../auth/passwordPolicy";

type Props = {
  enabled: boolean;
};

function errorText(err: unknown, fallback: string): string {
  if (err instanceof HttpError) {
    return describeAdminHttpError(err.status, err.body);
  }
  return err instanceof Error ? err.message : fallback;
}

function PasswordLengthHint({
  problem,
}: {
  problem: ReturnType<typeof passwordLengthProblem>;
}) {
  if (!problem) return null;
  return (
    <p className="text-sm text-amber-800" role="status">
      {problem === "short"
        ? `Hasło musi mieć co najmniej ${PASSWORD_MIN_LENGTH} znaków.`
        : `Hasło może mieć najwyżej ${PASSWORD_MAX_LENGTH} znaków.`}
    </p>
  );
}

export function AdminUsersPanel({ enabled }: Props) {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const [newLogin, setNewLogin] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState<AdminUserRole>("user");

  const [resetFor, setResetFor] = useState<AdminUser | null>(null);
  const [resetPassword, setResetPassword] = useState("");
  const [resetConfirm, setResetConfirm] = useState("");

  const loginId = useId();
  const passwordId = useId();
  const roleId = useId();
  const resetPasswordId = useId();
  const resetConfirmId = useId();

  const refresh = useCallback(async () => {
    if (!enabled) return;
    setLoading(true);
    setError(null);
    try {
      setUsers(await listAdminUsers());
    } catch (err) {
      setError(errorText(err, "Nie udało się wczytać użytkowników."));
    } finally {
      setLoading(false);
    }
  }, [enabled]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data fetch
    void refresh();
  }, [refresh]);

  if (!enabled) return null;

  const createUser = async () => {
    const login = newLogin.trim();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await createAdminUser({ login, password: newPassword, role: newRole });
      setNewLogin("");
      setNewPassword("");
      setNewRole("user");
      setMessage(`Utworzono użytkownika „${login}”.`);
      await refresh();
    } catch (err) {
      setError(errorText(err, "Nie udało się utworzyć użytkownika."));
    } finally {
      setBusy(false);
    }
  };

  const startReset = (user: AdminUser) => {
    setResetFor(user);
    setResetPassword("");
    setResetConfirm("");
    setError(null);
    setMessage(null);
  };

  const submitReset = async () => {
    if (!resetFor) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await resetAdminUserPassword(resetFor.id, resetPassword);
      setMessage(
        `Hasło użytkownika „${resetFor.login}” zresetowane; jego sesje zostały zakończone.`,
      );
      setResetFor(null);
      setResetPassword("");
      setResetConfirm("");
    } catch (err) {
      setError(errorText(err, "Nie udało się zresetować hasła."));
    } finally {
      setBusy(false);
    }
  };

  const newPasswordProblem = passwordLengthProblem(newPassword);
  const resetPasswordProblem = passwordLengthProblem(resetPassword);
  const canCreate =
    !busy && !!newLogin.trim() && !!newPassword && newPasswordProblem === null;
  const resetMismatch =
    resetConfirm.length > 0 && resetPassword !== resetConfirm;
  const canReset =
    !busy &&
    !!resetPassword &&
    resetPasswordProblem === null &&
    resetPassword === resetConfirm;

  return (
    <section
      aria-labelledby="admin-users-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id="admin-users-heading" className="text-lg font-medium">
        Użytkownicy i hasła
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        <code className="text-xs">GET/POST /v1/admin/users</code>,{" "}
        <code className="text-xs">
          POST /v1/admin/users/&#123;id&#125;/password
        </code>{" "}
        (AUTH-03). Hasło: {PASSWORD_MIN_LENGTH}–{PASSWORD_MAX_LENGTH} znaków.
        Reset kończy wszystkie sesje użytkownika.
      </p>

      {loading ? (
        <p className="mt-4 text-sm text-slate-600" role="status">
          Wczytywanie użytkowników…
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
      {message ? (
        <p
          className="mt-4 text-sm text-emerald-800"
          role="status"
          aria-live="polite"
        >
          {message}
        </p>
      ) : null}

      {!loading && users.length > 0 ? (
        <ul className="mt-4 divide-y divide-slate-100 rounded-lg border border-slate-200">
          {users.map((u) => (
            <li
              key={u.id}
              className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm"
            >
              <span>
                <span className="font-medium">{u.login}</span>{" "}
                <span className="text-xs text-slate-500">
                  {u.role === "admin" ? "administrator" : "użytkownik"}
                </span>
              </span>
              <button
                type="button"
                className="min-h-11 rounded-lg border border-slate-300 px-4 text-sm font-medium hover:bg-slate-50 disabled:opacity-50"
                disabled={busy}
                aria-label={`Resetuj hasło: ${u.login}`}
                onClick={() => startReset(u)}
              >
                Resetuj hasło
              </button>
            </li>
          ))}
        </ul>
      ) : null}

      {resetFor ? (
        <form
          aria-label={`Reset hasła: ${resetFor.login}`}
          className="mt-4 flex max-w-md flex-col gap-3 rounded-lg border border-slate-200 p-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (canReset) void submitReset();
          }}
        >
          <h3 className="text-sm font-semibold text-slate-800">
            Nowe hasło dla „{resetFor.login}”
          </h3>
          <div className="flex flex-col gap-1">
            <label htmlFor={resetPasswordId} className="text-sm font-medium">
              Nowe hasło
            </label>
            <input
              id={resetPasswordId}
              type="password"
              autoComplete="new-password"
              className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
              value={resetPassword}
              disabled={busy}
              onChange={(e) => setResetPassword(e.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor={resetConfirmId} className="text-sm font-medium">
              Powtórz nowe hasło
            </label>
            <input
              id={resetConfirmId}
              type="password"
              autoComplete="new-password"
              className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
              value={resetConfirm}
              disabled={busy}
              onChange={(e) => setResetConfirm(e.target.value)}
            />
          </div>
          <PasswordLengthHint problem={resetPasswordProblem} />
          {resetMismatch ? (
            <p className="text-sm text-amber-800" role="status">
              Hasła nie są identyczne.
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <button
              type="submit"
              className="min-h-11 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white disabled:opacity-50"
              disabled={!canReset}
            >
              {busy ? "Zapisywanie…" : "Ustaw hasło"}
            </button>
            <button
              type="button"
              className="min-h-11 rounded-lg border border-slate-300 px-4 text-sm font-medium disabled:opacity-50"
              disabled={busy}
              onClick={() => setResetFor(null)}
            >
              Anuluj
            </button>
          </div>
        </form>
      ) : null}

      <form
        aria-label="Nowy użytkownik"
        className="mt-6 flex max-w-md flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (canCreate) void createUser();
        }}
      >
        <h3 className="text-sm font-semibold text-slate-800">
          Nowy użytkownik
        </h3>
        <div className="flex flex-col gap-1">
          <label htmlFor={loginId} className="text-sm font-medium">
            Login
          </label>
          <input
            id={loginId}
            type="text"
            autoComplete="off"
            className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
            value={newLogin}
            disabled={busy}
            onChange={(e) => setNewLogin(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={passwordId} className="text-sm font-medium">
            Hasło początkowe
          </label>
          <input
            id={passwordId}
            type="password"
            autoComplete="new-password"
            className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
            value={newPassword}
            disabled={busy}
            onChange={(e) => setNewPassword(e.target.value)}
          />
        </div>
        <PasswordLengthHint problem={newPasswordProblem} />
        <div className="flex flex-col gap-1">
          <label htmlFor={roleId} className="text-sm font-medium">
            Rola
          </label>
          <select
            id={roleId}
            className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
            value={newRole}
            disabled={busy}
            onChange={(e) => setNewRole(e.target.value as AdminUserRole)}
          >
            <option value="user">użytkownik</option>
            <option value="admin">administrator</option>
          </select>
        </div>
        <button
          type="submit"
          className="min-h-11 self-start rounded-lg bg-slate-900 px-4 text-sm font-medium text-white disabled:opacity-50"
          disabled={!canCreate}
        >
          {busy ? "Zapisywanie…" : "Utwórz użytkownika"}
        </button>
      </form>
    </section>
  );
}
