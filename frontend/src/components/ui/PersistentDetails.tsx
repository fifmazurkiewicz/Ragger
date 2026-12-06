import { useState, type ReactNode } from "react";
import { readDetailsOpen, writeDetailsOpen } from "./detailsStorage";

const SUMMARY_CLASS =
  "flex min-h-11 cursor-pointer list-none items-center gap-2 rounded-lg px-1 text-sm text-slate-800 marker:content-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600 [&::-webkit-details-marker]:hidden";

export function PersistentDetails({
  storageKey,
  defaultOpen = false,
  summary,
  children,
  className = "",
  summaryClassName = "",
}: {
  storageKey: string;
  defaultOpen?: boolean;
  summary: ReactNode;
  children: ReactNode;
  className?: string;
  summaryClassName?: string;
}) {
  const [open, setOpen] = useState(() =>
    readDetailsOpen(storageKey, defaultOpen),
  );

  return (
    <details
      className={className}
      open={open}
      onToggle={(event) => {
        const next = event.currentTarget.open;
        if (next === open) return;
        setOpen(next);
        writeDetailsOpen(storageKey, next);
      }}
    >
      <summary className={`${SUMMARY_CLASS} ${summaryClassName}`.trim()}>
        {summary}
      </summary>
      <div className="mt-2">{children}</div>
    </details>
  );
}
