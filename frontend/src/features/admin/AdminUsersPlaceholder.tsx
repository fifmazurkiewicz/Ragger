export function AdminUsersPlaceholder() {
  return (
    <section
      aria-labelledby="admin-users-heading"
      className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-5"
    >
      <h2
        id="admin-users-heading"
        className="text-lg font-medium text-slate-900"
      >
        Użytkownicy i hasła
      </h2>
      <p className="mt-2 text-sm text-slate-600">
        Pełne UI-04 (zakładanie kont, reset haseł) wymaga{" "}
        <strong className="font-medium">AUTH-02</strong> i{" "}
        <strong className="font-medium">AUTH-03</strong> w backendzie — na razie
        Planowane (R4). Administrator loguje się przez{" "}
        <code className="text-xs">ADMIN_LOGIN</code> /{" "}
        <code className="text-xs">ADMIN_PASSWORD</code> (UI-01, PR #133).
      </p>
    </section>
  );
}
