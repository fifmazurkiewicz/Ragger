import type { AnswerSource, Fragment } from "../../api/types";

export const answerSourceAnchorId = (citation: number) =>
  `answer-source-${citation}`;

const CITATION_PATTERN = /\[(\d+)\]/g;

export type CitationSegment =
  | { kind: "text"; value: string }
  | { kind: "citation"; value: string; citation: number }
  | { kind: "link"; value: string; url: string };

const LINK_PATTERN = /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g;

/**
 * Markdown links `[tytuł](url)` of the answer's "Na podstawie …" attribution become
 * link segments, but only for urls that are the `source_url` of one of the answer's
 * sources (the server strips all other links); everything else stays text.
 */
export function splitAnswerSegments(
  text: string,
  allowedUrls: ReadonlySet<string>,
): CitationSegment[] {
  const segments: CitationSegment[] = [];
  let last = 0;
  for (const match of text.matchAll(LINK_PATTERN)) {
    if (!allowedUrls.has(match[2])) continue;
    const index = match.index ?? 0;
    segments.push(...splitAnswerCitations(text.slice(last, index)));
    segments.push({ kind: "link", value: match[1], url: match[2] });
    last = index + match[0].length;
  }
  segments.push(...splitAnswerCitations(text.slice(last)));
  return segments;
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
