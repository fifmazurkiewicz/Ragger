export type AnswerPhase = "idle" | "retrieval" | "generating" | "ready";

export const ANSWER_PHASE_STATUS: Record<
  Exclude<AnswerPhase, "idle" | "ready">,
  string
> = {
  retrieval: "Pobieranie fragmentów źródłowych…",
  generating: "Generowanie odpowiedzi…",
};
