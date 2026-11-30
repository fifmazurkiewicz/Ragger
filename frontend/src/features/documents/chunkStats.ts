/** Heurystyka MVP — backend nie eksponuje token_count w Chunk (UI-08 thin). */
export function estimateTokenCount(text: string): number {
  const trimmed = text.trim();
  if (!trimmed) return 0;
  return Math.max(1, Math.ceil(trimmed.length / 4));
}
