import type { AuthSession } from "./useAuthSession";
import { ChangePasswordPanel } from "./ChangePasswordPanel";
import { LoginPanel } from "./LoginPanel";

export function AccountFeature({ auth }: { auth: AuthSession }) {
  if (auth.status === "checking") {
    return (
      <p className="text-sm text-slate-600" role="status">
        Sprawdzanie sesji użytkownika…
      </p>
    );
  }

  if (auth.status === "unavailable") {
    return (
      <p
        className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-950"
        role="alert"
      >
        {auth.error ?? "Konta użytkowników są niedostępne."}
      </p>
    );
  }

  if (auth.status === "anonymous" || !auth.user) {
    return (
      <LoginPanel
        busy={auth.busy}
        error={auth.error}
        onSubmit={(login, password) => void auth.login(login, password)}
      />
    );
  }

  const { user } = auth;
  return (
    <div className="grid max-w-2xl gap-6">
      <section
        aria-labelledby="profile-heading"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
      >
        <h2 id="profile-heading" className="text-lg font-medium">
          Profil
        </h2>
        <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-slate-500">Login</dt>
          <dd className="font-medium">{user.login}</dd>
          {user.display_name ? (
            <>
              <dt className="text-slate-500">Nazwa</dt>
              <dd>{user.display_name}</dd>
            </>
          ) : null}
          {user.role ? (
            <>
              <dt className="text-slate-500">Rola</dt>
              <dd>{user.role}</dd>
            </>
          ) : null}
        </dl>
        <button
          type="button"
          className="mt-4 min-h-11 rounded-lg border border-slate-300 px-4 text-sm font-medium disabled:opacity-50"
          disabled={auth.busy}
          onClick={() => void auth.logout()}
        >
          Wyloguj
        </button>
        {auth.error ? (
          <p className="mt-3 text-sm text-red-700" role="alert">
            {auth.error}
          </p>
        ) : null}
      </section>
      <ChangePasswordPanel onChangePassword={auth.changePassword} />
    </div>
  );
}
