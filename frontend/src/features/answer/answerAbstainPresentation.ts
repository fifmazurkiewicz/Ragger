/** Zgodne z backendowym `CANONICAL_REFUSAL` w `answer_llm.py`. */
export const CANONICAL_REFUSAL = "Nie wiem.";

export type AnswerAbstainKind = "none" | "refusal" | "clarify";

export function isCanonicalRefusal(text: string): boolean {
  return text.trim().toLowerCase() === CANONICAL_REFUSAL.toLowerCase();
}

export function answerAbstainKind(
  abstain: boolean,
  text: string | null | undefined,
): AnswerAbstainKind {
  if (!abstain) return "none";
  const trimmed = (text ?? "").trim();
  if (!trimmed || isCanonicalRefusal(trimmed)) return "refusal";
  return "clarify";
}

export const ANSWER_ABSTAIN_BADGE: Record<
  Exclude<AnswerAbstainKind, "none">,
  string
> = {
  refusal: "Nie wiem",
  clarify: "Dopytanie",
};

export const ANSWER_ABSTAIN_CALLOUT: Record<
  Exclude<AnswerAbstainKind, "none">,
  string
> = {
  refusal:
    "W udostępnionych dokumentach nie ma wystarczającej podstawy, by odpowiedzieć na to pytanie.",
  clarify:
    "System potrzebuje doprecyzowania — odpowiedz na pytanie poniżej (kolejna wiadomość w rozmowie lub ponowne „Odpowiedz”).",
};

export function answerSectionTitle(kind: AnswerAbstainKind): string {
  return kind === "clarify" ? "Dopytanie" : "Odpowiedź";
}

export function answerArticleSurfaceClass(kind: AnswerAbstainKind): string {
  switch (kind) {
    case "refusal":
      return "border-slate-300 bg-slate-50/80";
    case "clarify":
      return "border-sky-200 bg-sky-50/60";
    default:
      return "border-slate-200 bg-white";
  }
}
