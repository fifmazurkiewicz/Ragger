export function LocalModeBanner({ backendOk }: { backendOk: boolean | null }) {
  if (backendOk === false) {
    return (
      <div
        role="status"
        className="border-b border-red-200 bg-red-50 px-4 py-2 text-center text-sm text-red-900"
      >
        Backend niedostępny — ingest wymaga działającego API na :8000.
      </div>
    );
  }
  if (backendOk !== true) return null;
  return (
    <div
      role="status"
      className="border-b border-sky-200 bg-sky-50 px-4 py-2 text-center text-sm text-sky-900"
    >
      tryb lokalny (bez uwierzytelniania, jeden właściciel, D-17).
    </div>
  );
}
