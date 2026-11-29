export function PlainText({
  text,
  className = "mt-1 whitespace-pre-wrap text-sm leading-relaxed text-slate-800",
}: {
  text: string;
  className?: string;
}) {
  return <p className={className}>{text}</p>;
}
