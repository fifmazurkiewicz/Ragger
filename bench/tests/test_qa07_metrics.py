"""QA-07: MRR i nDCG@10 w metrykach smoke."""

from ragger_bench.metrics import EvidenceOutcome, case_mrr, case_ndcg


def test_mrr_and_ndcg_at_rank_one() -> None:
    outcomes = [EvidenceOutcome(0, True, None, 1)]
    assert case_mrr(outcomes) == 1.0
    assert case_ndcg(outcomes, 1, 10) == 1.0


def test_mrr_and_ndcg_miss() -> None:
    outcomes = [EvidenceOutcome(0, False, None, None)]
    assert case_mrr(outcomes) == 0.0
    assert case_ndcg(outcomes, 1, 10) == 0.0


def test_mrr_and_ndcg_at_rank_five() -> None:
    outcomes = [EvidenceOutcome(0, True, None, 5)]
    assert case_mrr(outcomes) == 0.2
    expected_dcg = 1.0 / __import__("math").log2(6)
    assert case_ndcg(outcomes, 1, 10) == expected_dcg
