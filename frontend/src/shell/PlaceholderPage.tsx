import type { AppNavId } from "./nav";

const COPY: Record<
  Exclude<AppNavId, "search" | "documents">,
  { title: string; body: string }
> = {
  answer: {
    title: "Answer · POST /v1/answer",
    body: "Tu będzie odpowiedź LLM z cytatami albo „nie wiem” (SSE: najpierw źródła, potem tokeny) — zadanie API-02 / UI playground odpowiedzi (R2). Search zostaje osobną zakładką.",
  },
  quality: {
    title: "Jakość i benchmark",
    body: "Tu pojawi się werdykt golden setu, metryki per etap (hit@k, MRR, nDCG) i regresje — zadania UI-06 i QA-08 (R7).",
  },
  admin: {
    title: "Panel administratora",
    body: "Tu pojawią się użytkownicy, grupy i klucze API — zadanie UI-04 (R4). Reset hasła i unieważnianie kluczy wymaga potwierdzenia.",
  },
};

export function PlaceholderPage({ nav }: { nav: keyof typeof COPY }) {
  const { title, body } = COPY[nav];
  return (
    <section
      aria-labelledby="placeholder-heading"
      className="mx-auto max-w-2xl rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center shadow-sm"
    >
      <h2
        id="placeholder-heading"
        className="text-xl font-semibold text-slate-900"
      >
        {title}
      </h2>
      <p className="mt-3 text-sm leading-relaxed text-slate-600">{body}</p>
      <p className="mt-4 text-xs text-slate-500" role="status">
        Puste stan docelowy (UI-16 / D-120) — funkcja jeszcze nie wdrożona.
      </p>
    </section>
  );
}
