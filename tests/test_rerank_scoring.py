"""
Tests for rerank score calibration helpers and retrieval eval metrics.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from core.retrieval import _passes_confidence_gate  # noqa: E402
from core.vectorstore import SearchResult  # noqa: E402


def _hit(score: float) -> SearchResult:
    return SearchResult(
        document="doc",
        source="file.xlsx",
        doc_type="XLSX",
        page=1,
        vector_score=0.5,
        rerank_score=score,
    )


def compute_mrr_at_k(ranked_sources: list[list[str]], gold_indices: list[int], k: int = 5) -> float:
    """Mean reciprocal rank when gold_indices[i] is the 0-based rank of the correct hit."""
    total = 0.0
    for order, gold_rank in zip(ranked_sources, gold_indices):
        if gold_rank < 0 or gold_rank >= k:
            total += 0.0
        else:
            total += 1.0 / (gold_rank + 1)
    return total / len(gold_indices) if gold_indices else 0.0


class RerankScoringTestCase(unittest.TestCase):
    def test_passes_confidence_gate_at_threshold(self) -> None:
        ranked = [_hit(0.5), _hit(0.4)]
        self.assertTrue(_passes_confidence_gate(ranked, 0.45))

    def test_passes_confidence_gate_by_margin(self) -> None:
        ranked = [_hit(0.44), _hit(0.38)]
        self.assertTrue(_passes_confidence_gate(ranked, 0.55))

    def test_fails_confidence_gate_when_clustered_low(self) -> None:
        ranked = [_hit(0.44), _hit(0.43)]
        self.assertFalse(_passes_confidence_gate(ranked, 0.55))

    def test_mrr_at_k_perfect_rank_one(self) -> None:
        mrr = compute_mrr_at_k([["a", "b", "c"]], [0], k=5)
        self.assertAlmostEqual(mrr, 1.0)

    def test_mrr_at_k_rank_two(self) -> None:
        mrr = compute_mrr_at_k([["b", "a", "c"]], [1], k=5)
        self.assertAlmostEqual(mrr, 0.5)

    def test_gold_file_is_valid_jsonl(self) -> None:
        gold_path = _ROOT / "eval" / "retrieval_gold.jsonl"
        self.assertTrue(gold_path.is_file())
        rows = []
        for line in gold_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
        self.assertGreaterEqual(len(rows), 1)
        self.assertIn("query", rows[0])


if __name__ == "__main__":
    unittest.main()
