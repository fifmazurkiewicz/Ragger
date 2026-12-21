import type { AnswerSource, Fragment } from "../../api/types";

export const answerSourceAnchorId = (citation: number) =>
  `answer-source-${citation}`;

const CITATION_PATTERN = /\[(\d+)\]/g;

export type CitationSegment =
  | { kind: "text"; value: string }
  | { kind: "citation"; value: string; citation: number };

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
