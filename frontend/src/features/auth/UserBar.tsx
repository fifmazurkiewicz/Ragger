import type { AuthSession } from "./useAuthSession";

export function UserBar({
  auth,
  onOpenAccount,
}: {
  auth: Pick<AuthSession, "status" | "user" | "busy" | "logout">;
  onOpenAccount: () => void;
}) {
  const link =
    "min-h-11 rounded-lg px-3 py-2 text-left text-sm font-medium text-slate-700 hover:bg-slate-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600";

  let body: React.ReactNode;
  if (auth.status === "authenticated" && auth.user) {
    const identity =
      auth.user.access === "full"
        ? "Administrator · pełny dostęp"
        : `Zalogowano jako ${auth.user.login}`;
    body = (
      <>
        <p className="text-sm font-medium text-slate-900">{identity}</p>
        <button
          type="button"
          className={`${link} disabled:opacity-50`}
          disabled={auth.busy}
          onClick={() => void auth.logout()}
        >
          Wyloguj
        </button>
      </>
    );
  } else if (auth.status === "anonymous") {
    body = (
      <>
        <p className="text-sm text-slate-600">Niezalogowany</p>
        <button type="button" className={link} onClick={onOpenAccount}>
          Zaloguj
        </button>
      </>
    );
  } else if (auth.status === "checking") {
    body = <p className="text-sm text-slate-500">Sprawdzanie sesji…</p>;
  } else {
    body = <p className="text-sm text-slate-500">Konta niedostępne</p>;
  }

  return (
    <div
      aria-label="Użytkownik"
      role="group"
      className="mt-4 flex flex-col gap-1 border-t border-slate-200 pt-4"
    >
      {body}
    </div>
  );
}
