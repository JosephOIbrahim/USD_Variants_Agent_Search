"""Search strategies for traversing the variant decision space."""
from __future__ import annotations

import random


class DepthFirstStrategy:
    """Select the first candidate — equivalent to depth-first traversal."""

    def select_next(
        self,
        candidates: list[tuple[str, str]],
        depth: int,
        budget_remaining: float,
    ) -> tuple[str, str]:
        if not candidates:
            raise ValueError("No candidates to select from.")
        return candidates[0]


class BestFirstStrategy:
    """Maintain a score table and always pick the candidate with the highest
    historical score.  Unknown candidates are tried first (optimistic default).
    """

    def __init__(self) -> None:
        self._scores: dict[tuple[str, str], float] = {}

    def record(self, vset_name: str, variant_name: str, score: float) -> None:
        """Record an observed score for a (vset, variant) pair."""
        key = (vset_name, variant_name)
        # Keep the best score seen.
        if key not in self._scores or score > self._scores[key]:
            self._scores[key] = score

    def select_next(
        self,
        candidates: list[tuple[str, str]],
        depth: int,
        budget_remaining: float,
    ) -> tuple[str, str]:
        if not candidates:
            raise ValueError("No candidates to select from.")

        # Unexplored candidates get an optimistic score of +inf so they are
        # tried before known-bad ones.
        best = max(candidates, key=lambda c: self._scores.get(c, float("inf")))
        return best


class IterativeDeepeningStrategy:
    """Cycle through candidates in round-robin fashion across depth bands.

    At each depth band the strategy walks through candidates sequentially.
    When all candidates at a depth have been tried the band deepens and the
    cycle resets.
    """

    def __init__(self) -> None:
        self._index: dict[int, int] = {}  # depth -> next index

    def select_next(
        self,
        candidates: list[tuple[str, str]],
        depth: int,
        budget_remaining: float,
    ) -> tuple[str, str]:
        if not candidates:
            raise ValueError("No candidates to select from.")

        idx = self._index.get(depth, 0) % len(candidates)
        self._index[depth] = idx + 1
        return candidates[idx]
