import type { AnswerSource, Fragment } from "../../api/types";
import { splitAnswerCitations } from "./answerCitations";

const LOCATOR_QUOTE_MAX = 140;

export type AnswerSourceLocator = {
  citation: number;
  title: string;
  page: number | null;
  quote: string | null;
};

export function clipLocatorQuote(
  text: string,
  max = LOCATOR_QUOTE_MAX,
): string {
  const compact = text.replace(/\s+/g, " ").trim();
  if (compact.length <= max) return compact;
  return `${compact.slice(0, max - 1)}…`;
}

export function answerTextHasCitationMarkers(text: string): boolean {
  return /\[\d+\]/.test(text);
}

/** Tekst odpowiedzi bez numerów cytatów `[n]` — pod syntezę mowy w przeglądarce. */
export function answerTextForSpeech(text: string): string {
  const plain = text.replace(/\[([^\]]+)\]\(https?:\/\/[^)\s]+\)/g, "$1");
  return splitAnswerCitations(plain)
    .filter((segment) => segment.kind === "text")
    .map((segment) => segment.value)
    .join("")
    .replace(/\s+([,;.:!?])/g, "$1")
    .replace(/\s+/g, " ")
    .trim();
}

export function buildAnswerSourceLocators(
  sources: AnswerSource[],
  fragments: Fragment[],
): AnswerSourceLocator[] {
  const byRank = new Map(fragments.map((item) => [item.rank, item]));
  return [...sources]
    .sort((a, b) => a.citation - b.citation)
    .map((source) => {
      const fragment = byRank.get(source.citation);
      const quote = fragment?.text ? clipLocatorQuote(fragment.text) : null;
      return {
        citation: source.citation,
        title: source.title,
        page: source.page,
        quote,
      };
    });
}

export function formatAnswerSourceLocator(
  locator: AnswerSourceLocator,
): string {
  const where = locator.page != null ? `, str. ${locator.page}` : "";
  return `[${locator.citation}] ${locator.title}${where}`;
}
