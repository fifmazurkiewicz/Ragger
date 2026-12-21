import type {
  AnswerAttribution,
  AnswerSource,
  Fragment,
} from "../../api/types";

export const answerSourceAnchorId = (citation: number) =>
  `answer-source-${citation}`;

const CITATION_PATTERN = /\[(\d+)\]/g;

export type CitationSegment =
  | { kind: "text"; value: string }
  | { kind: "citation"; value: string; citation: number };

export type AttributionSegment =
  | { kind: "text"; value: string }
  | { kind: "link"; value: string; url: string };

const ATTRIBUTION_PREFIX = "Na podstawie ";
const SAFE_URL = /^https?:\/\//i;

/**
 * Splits the server-built leading "Na podstawie <tytuł> i <tytuł>" off the answer:
 * `lead` has text and link segments, `rest` is everything after it. Titles without a
 * safe http/https url stay plain text; text that does not match is left untouched.
 */
export function splitAttribution(
  text: string,
  attribution: AnswerAttribution[] | undefined,
): { lead: AttributionSegment[]; rest: string } {
  if (!attribution?.length || !text.startsWith(ATTRIBUTION_PREFIX)) {
    return { lead: [], rest: text };
  }
  const lead: AttributionSegment[] = [
    { kind: "text", value: ATTRIBUTION_PREFIX },
  ];
  let cursor = ATTRIBUTION_PREFIX.length;
  for (const item of attribution) {
    if (lead.length > 1) {
      if (!text.startsWith(" i ", cursor)) break;
      lead.push({ kind: "text", value: " i " });
      cursor += 3;
    }
    if (!text.startsWith(item.title, cursor)) {
      return { lead: [], rest: text };
    }
    lead.push(
      item.url && SAFE_URL.test(item.url)
        ? { kind: "link", value: item.title, url: item.url }
        : { kind: "text", value: item.title },
    );
    cursor += item.title.length;
  }
  return { lead, rest: text.slice(cursor) };
}

export function splitAnswerCitations(text: string): CitationSegment[] {
  const segments: CitationSegment[] = [];
  let lastIndex = 0;
  for (const match of text.matchAll(CITATION_PATTERN)) {
    const index = match.index ?? 0;
    if (index > lastIndex) {
      segments.push({ kind: "text", value: text.slice(lastIndex, index) });
    }
    const citation = Number(match[1]);
    if (Number.isInteger(citation) && citation > 0) {
      segments.push({ kind: "citation", value: match[0], citation });
    } else {
      segments.push({ kind: "text", value: match[0] });
    }
    lastIndex = index + match[0].length;
  }
  if (lastIndex < text.length) {
    segments.push({ kind: "text", value: text.slice(lastIndex) });
  }
  return segments;
}

export function citationAriaLabel(
  citation: number,
  sources: AnswerSource[],
  fragments: Fragment[],
): string {
  const fromAnswer = sources.find((s) => s.citation === citation);
  if (fromAnswer) {
    return `Źródło [${citation}]: ${fromAnswer.title}${
      fromAnswer.page != null ? `, strona ${fromAnswer.page}` : ""
    }`;
  }
  const fragment = fragments.find((f) => f.rank === citation);
  if (fragment) {
    return `Źródło [${citation}]: ${fragment.source.label}`;
  }
  return `Źródło [${citation}]`;
}
