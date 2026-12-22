import type { AnswerSource, Fragment } from "../../api/types";
import { citationAriaLabel, splitAnswerSegments } from "./answerCitations";

export function AnswerCitedText({
  text,
  sources,
  fragments,
  activeCitation,
  onCitationClick,
  className,
}: {
  text: string;
  sources: AnswerSource[];
  fragments: Fragment[];
  activeCitation: number | null;
  onCitationClick: (citation: number) => void;
  className?: string;
}) {
  const allowedUrls = new Set(
    sources.flatMap((s) => (s.source_url ? [s.source_url] : [])),
  );
  const segments = splitAnswerSegments(text, allowedUrls);
  if (!segments.some((s) => s.kind !== "text")) {
    return <p className={className}>{text}</p>;
  }

  return (
    <p className={className}>
      {segments.map((segment, index) => {
        if (segment.kind === "text") {
          return <span key={index}>{segment.value}</span>;
        }
        if (segment.kind === "link") {
          return (
            <a
              key={index}
              href={segment.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-sky-800 underline underline-offset-2 hover:text-sky-950 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600"
            >
              {segment.value}
            </a>
          );
        }
        const active = activeCitation === segment.citation;
        return (
          <button
            key={index}
            type="button"
            onClick={() => onCitationClick(segment.citation)}
            aria-label={citationAriaLabel(segment.citation, sources, fragments)}
            aria-current={active ? "true" : undefined}
            className={`mx-0.5 inline rounded px-1 py-0.5 font-mono text-xs font-semibold text-sky-900 underline decoration-sky-400 underline-offset-2 hover:bg-sky-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600 ${
              active ? "bg-sky-100 ring-1 ring-sky-400" : "bg-sky-50"
            }`}
          >
            {segment.value}
          </button>
        );
      })}
    </p>
  );
}
