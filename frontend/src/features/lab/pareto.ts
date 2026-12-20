export type ParetoPoint = { id: string; quality: number; p95: number };

export function paretoFrontIds(points: ParetoPoint[]): Set<string> {
  const front = new Set<string>();
  for (const candidate of points) {
    const dominated = points.some(
      (other) =>
        other.id !== candidate.id &&
        other.quality >= candidate.quality &&
        other.p95 <= candidate.p95 &&
        (other.quality > candidate.quality || other.p95 < candidate.p95),
    );
    if (!dominated) front.add(candidate.id);
  }
  return front;
}
