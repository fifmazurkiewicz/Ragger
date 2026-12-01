/** Zgodne z backendowym `CANONICAL_REFUSAL` w `answer_llm.py`. */
export const CANONICAL_REFUSAL = "Nie wiem.";

export type AnswerAbstainKind = "none" | "refusal" | "clarify";

export function isCanonicalRefusal(text: string): boolean {
  return text.trim().toLowerCase() === CANONICAL_REFUSAL.toLowerCase();
}

/** G1 id 2: treść z fragmentów, ale końcówka kanonicznego „Nie wiem.” */
export function hasTrailingCanonicalRefusal(text: string): boolean {
  const trimmed = text.trim();
  if (!trimmed || isCanonicalRefusal(trimmed)) return false;
  return /\bNie wiem\.?\s*$/i.test(trimmed);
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

/** Kontekst „Nie wiem” zależny od liczby fragmentów (G1: id 1–2 vs 5). */
export function answerRefusalCallout(fragmentCount: number): string {
  if (fragmentCount <= 0) {
    return "W indeksie nie ma pasujących fragmentów — odpowiedź zatrzymano przed modelem.";
  }
  return "Znaleziono fragmenty źródeł, ale nie wystarczyły do jednoznacznej odpowiedzi na to pytanie.";
}

const RATE_IN_ANSWER = /\d+([.,]\d+)?\s*(?:%|zł|pln)|\d+([.,]\d+)?%/i;

const PRODUCT_DISAMBIGUATION =
  /\b(o\s+)?jak\w*\s+kar\w*|\b(o\s+)?jak\w*\s+kont\w*|któr\w*\s+kar\w*|któr\w*\s+kont\w*/i;

/** Wzorzec z G1 (6, 7, 10): dopytanie o produkt + stawki w tej samej turze. */
export function isDisambiguationMixedWithRates(text: string): boolean {
  const trimmed = text.trim();
  if (!trimmed.includes("?") || !RATE_IN_ANSWER.test(trimmed)) return false;
  return PRODUCT_DISAMBIGUATION.test(trimmed);
}

export const ANSWER_DISAMBIGUATION_MIXED_CALLOUT =
  "Ta tura łączy dopytanie o produkt z konkretnymi stawkami. Najpierw wskaż produkt lub kartę w kolejnej wiadomości — wtedy stawki będą na właściwy wariant.";

export const ANSWER_TRAILING_REFUSAL_CALLOUT =
  "Odpowiedź kończy się „Nie wiem”, choć retrieval zwrócił fragmenty — często brakuje nazwy produktu w samym chunku.";

export function answerFragmentsEmptyHint(
  abstainKind: AnswerAbstainKind,
  fragmentCount: number,
  answerReady: boolean,
): string | undefined {
  if (!answerReady || fragmentCount > 0 || abstainKind !== "refusal") {
    return undefined;
  }
  return "Brak fragmentów w tej turze — odpowiedź zatrzymano na etapie wyszukiwania.";
}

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
