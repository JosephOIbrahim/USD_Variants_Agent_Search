"""Tests for search strategies — pure Python, no USD required."""
from __future__ import annotations

import pytest

from usd_search.strategies import BestFirstStrategy, DepthFirstStrategy, IterativeDeepeningStrategy
from usd_search.types import SearchStrategy


class TestDepthFirstStrategy:
    def test_depth_first_returns_first_candidate(self) -> None:
        strategy = DepthFirstStrategy()
        candidates = [("a", "1"), ("a", "2"), ("a", "3")]
        result = strategy.select_next(candidates, depth=0, budget_remaining=100.0)
        assert result == ("a", "1")

    def test_depth_first_empty_raises(self) -> None:
        strategy = DepthFirstStrategy()
        with pytest.raises(ValueError):
            strategy.select_next([], depth=0, budget_remaining=100.0)


class TestBestFirstStrategy:
    def test_best_first_unknown_candidates_first(self) -> None:
        strategy = BestFirstStrategy()
        strategy.record("a", "2", 0.5)
        result = strategy.select_next([("a", "1"), ("a", "2")], depth=0, budget_remaining=100.0)
        assert result == ("a", "1")

    def test_best_first_picks_highest_scored(self) -> None:
        strategy = BestFirstStrategy()
        strategy.record("a", "1", 0.3)
        strategy.record("a", "2", 0.9)
        strategy.record("a", "3", 0.5)
        result = strategy.select_next(
            [("a", "1"), ("a", "2"), ("a", "3")], depth=0, budget_remaining=100.0
        )
        assert result == ("a", "2")

    def test_best_first_record_keeps_best(self) -> None:
        strategy = BestFirstStrategy()
        strategy.record("a", "1", 0.3)
        strategy.record("a", "1", 0.8)
        assert strategy._scores[("a", "1")] == 0.8

    def test_best_first_empty_raises(self) -> None:
        strategy = BestFirstStrategy()
        with pytest.raises(ValueError):
            strategy.select_next([], depth=0, budget_remaining=100.0)


class TestIterativeDeepeningStrategy:
    def test_iterative_deepening_cycles(self) -> None:
        strategy = IterativeDeepeningStrategy()
        candidates = [("a", "1"), ("a", "2"), ("a", "3")]
        results = [
            strategy.select_next(candidates, depth=0, budget_remaining=100.0)
            for _ in range(4)
        ]
        assert results == [("a", "1"), ("a", "2"), ("a", "3"), ("a", "1")]

    def test_iterative_deepening_separate_depths(self) -> None:
        strategy = IterativeDeepeningStrategy()
        candidates = [("a", "1"), ("a", "2"), ("a", "3")]

        r0 = strategy.select_next(candidates, depth=0, budget_remaining=100.0)
        r1 = strategy.select_next(candidates, depth=1, budget_remaining=100.0)
        r0b = strategy.select_next(candidates, depth=0, budget_remaining=100.0)
        r1b = strategy.select_next(candidates, depth=1, budget_remaining=100.0)

        # depth=0 should advance independently: index 0, then index 1
        assert r0 == ("a", "1")
        assert r0b == ("a", "2")
        # depth=1 should advance independently: index 0, then index 1
        assert r1 == ("a", "1")
        assert r1b == ("a", "2")

    def test_iterative_deepening_empty_raises(self) -> None:
        strategy = IterativeDeepeningStrategy()
        with pytest.raises(ValueError):
            strategy.select_next([], depth=0, budget_remaining=100.0)


class TestProtocolConformance:
    def test_all_strategies_implement_protocol(self) -> None:
        assert isinstance(DepthFirstStrategy(), SearchStrategy)
        assert isinstance(BestFirstStrategy(), SearchStrategy)
        assert isinstance(IterativeDeepeningStrategy(), SearchStrategy)
