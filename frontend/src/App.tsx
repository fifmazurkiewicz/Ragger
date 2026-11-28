import { useEffect, useState } from "react";

export default function App() {
  const [status, setStatus] = useState("Sprawdzanie backendu…");

  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 5000);
    let active = true;
    async function checkHealth() {
      try {
        const response = await fetch("/health", { signal: controller.signal });
        if (!response.ok) throw new Error("Health request failed");
        const data: unknown = await response.json();
        if (
          typeof data !== "object" ||
          data === null ||
          !("status" in data) ||
          data.status !== "ok"
        ) {
          throw new Error("Invalid health response");
        }
        if (active) setStatus("Backend działa");
      } catch {
        if (active) setStatus("Backend niedostępny");
      } finally {
        clearTimeout(timeout);
      }
    }
    void checkHealth();
    return () => {
      active = false;
      clearTimeout(timeout);
      controller.abort();
    };
  }, []);

  return (
    <main className="mx-auto max-w-3xl px-6 py-16">
      <h1 className="text-2xl font-semibold">Ragger</h1>
      <p role="status" className="mt-4 text-slate-600">
        {status}
      </p>
    </main>
  );
}
