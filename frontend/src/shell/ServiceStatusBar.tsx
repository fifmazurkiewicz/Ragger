type ServiceHealth = "loading" | "ok" | "down" | "skipped";

export function ServiceStatusBar({
  backendHealth,
  qdrantHealth,
  mockActive,
  envMockEnabled,
}: {
  backendHealth: ServiceHealth;
  qdrantHealth: ServiceHealth;
  mockActive: boolean;
  envMockEnabled: boolean;
}) {
  function label(kind: string, state: ServiceHealth, ok: string, bad: string) {
    if (state === "loading") return `${kind}: sprawdzanie…`;
    if (state === "skipped") return `${kind}: pominięto`;
    return state === "ok" ? `${kind}: ${ok}` : `${kind}: ${bad}`;
  }

  const backendText =
    backendHealth === "loading"
      ? "Sprawdzanie backendu…"
      : label("Backend", backendHealth, "ok", "brak połączenia");

  const qdrantText = label("Qdrant", qdrantHealth, "gotowy", "niedostępny");
  const mockText = mockActive
    ? "Mock search: włączony"
    : envMockEnabled
      ? "Mock search: gotowy (VITE_MOCK_API)"
      : "Mock search: wyłączony";

  return (
    <div
      className="border-b border-slate-200 bg-slate-50 px-4 py-2 text-sm text-slate-700"
      role="status"
      aria-live="polite"
    >
      <ul className="mx-auto flex max-w-7xl flex-wrap gap-x-4 gap-y-1">
        <li>{backendText}</li>
        <li aria-hidden="true">·</li>
        <li>{qdrantText}</li>
        <li aria-hidden="true">·</li>
        <li>{mockText}</li>
      </ul>
    </div>
  );
}
