"""Evidence trail per pipeline stage and funnel aggregates (QA-06)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .match import DocIdMap
from .metrics import rank_for_evidence_at_stage
from .models import GoldenCase, ManifestEntry
from .search import FUNNEL_STAGE_ORDER, SearchResponse


@dataclass(frozen=True, slots=True)
class StageTrailPoint:
    hit: bool
    rank: int | None = None
    p_drex: float | None = None


@dataclass(frozen=True, slots=True)
class EvidenceTrail:
    evidence_index: int
    points: dict[str, StageTrailPoint] = field(default_factory=dict)
    cited: bool | None = None
    lost_at: str | None = None


def _cited_for_evidence(response: SearchResponse, evidence_index: int) -> bool | None:
    """Zwraca True/False gdy API ustawi stages.cited; inaczej None (brak odpowiedzi LLM)."""
    saw_flag = False
    cited = False
    for frag in response.results:
        if frag.stages is None or frag.stages.cited is None:
            continue
        saw_flag = True
        if frag.stages.cited:
            cited = True
    if not saw_flag:
        return None
    return cited


def build_evidence_trails(
    case: GoldenCase,
    response: SearchResponse,
    refs: dict[str, ManifestEntry],
    *,
    doc_id_map: DocIdMap | None,
) -> list[EvidenceTrail]:
    trails: list[EvidenceTrail] = []
    for idx, _ in enumerate(case.expected_evidence):
        points: dict[str, StageTrailPoint] = {}
        for stage in FUNNEL_STAGE_ORDER:
            rank, p_drex = rank_for_evidence_at_stage(
                case, response, stage, idx, refs, doc_id_map=doc_id_map
            )
            points[stage.value] = StageTrailPoint(
                hit=rank is not None,
                rank=rank,
                p_drex=p_drex,
            )
        cited = _cited_for_evidence(response, idx)
        lost_at = _first_loss(points)
        trails.append(EvidenceTrail(idx, points, cited=cited, lost_at=lost_at))
    return trails


def _first_loss(points: dict[str, StageTrailPoint]) -> str | None:
    prev_hit = True
    for stage in FUNNEL_STAGE_ORDER:
        pt = points.get(stage.value)
        if pt is None:
            continue
        if prev_hit and not pt.hit:
            return stage.value
        prev_hit = pt.hit
    return None


def trail_to_json(trail: EvidenceTrail) -> dict[str, Any]:
    out: dict[str, Any] = {"evidence_index": trail.evidence_index, "stages": {}}
    for key, pt in trail.points.items():
        row: dict[str, Any] = {"hit": pt.hit}
        if pt.rank is not None:
            row["rank"] = pt.rank
        if pt.p_drex is not None:
            row["p_drex"] = round(pt.p_drex, 4)
        out["stages"][key] = row
    if trail.cited is not None:
        out["cited"] = trail.cited
    if trail.lost_at:
        out["lost_at"] = trail.lost_at
    return out


@dataclass(frozen=True, slots=True)
class FunnelCounts:
    hits_per_stage: dict[str, int]
    drops_between: dict[str, int]

    def to_json(self) -> dict[str, Any]:
        return {
            "hits_per_stage": self.hits_per_stage,
            "drops_between": self.drops_between,
        }


def aggregate_funnel(all_trails: list[EvidenceTrail]) -> FunnelCounts:
    hits: dict[str, int] = {s.value: 0 for s in FUNNEL_STAGE_ORDER}
    drops: dict[str, int] = {s.value: 0 for s in FUNNEL_STAGE_ORDER}
    for trail in all_trails:
        prev_hit = True
        for stage in FUNNEL_STAGE_ORDER:
            pt = trail.points.get(stage.value)
            if pt is None:
                continue
            if pt.hit:
                hits[stage.value] += 1
            if prev_hit and not pt.hit:
                drops[stage.value] += 1
            prev_hit = pt.hit
    return FunnelCounts(hits, drops)
