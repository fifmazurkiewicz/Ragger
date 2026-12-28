export function BackendDownBanner({
  backendOk,
}: {
  backendOk: boolean | null;
}) {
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
  return null;
}
