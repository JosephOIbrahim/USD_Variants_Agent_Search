"""Tests for multi-agent coordination."""
from __future__ import annotations

import threading
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path

from usd_search.coordination import (
    AgentCoordinator,
    DynamicStealPartition,
    RoundRobinPartition,
)
from usd_search.types import SearchResult


@pytest.fixture()
def shared_lock() -> threading.Lock:
    """A single lock shared by all coordinators in a test."""
    return threading.Lock()


@pytest.fixture()
def shared_stage(tmp_path: Path):
    """Create a shared in-memory stage for coordination tests."""
    pytest.importorskip("pxr", reason="usd-core not installed")
    from pxr import Usd

    path = str(tmp_path / "coordination.usda")
    stage = Usd.Stage.CreateNew(path)
    stage.DefinePrim("/coordination", "Scope")
    stage.DefinePrim("/coordination/claims", "Scope")
    stage.DefinePrim("/coordination/results", "Scope")
    return stage


class TestAgentCoordinator:
    """Tests that require a real USD stage for coordination operations."""

    def test_claim_branch(self, shared_stage, shared_lock) -> None:
        coord = AgentCoordinator(shared_stage, "agent_0", lock=shared_lock)
        assert coord.claim_branch("color", "red") is True

    def test_claim_branch_conflict(self, shared_stage, shared_lock) -> None:
        coord_a = AgentCoordinator(shared_stage, "agent_a", lock=shared_lock)
        coord_b = AgentCoordinator(shared_stage, "agent_b", lock=shared_lock)

        assert coord_a.claim_branch("color", "red") is True
        assert coord_b.claim_branch("color", "red") is False

    def test_publish_and_poll_results(self, shared_stage, shared_lock) -> None:
        coord = AgentCoordinator(shared_stage, "agent_0", lock=shared_lock)
        result = SearchResult(
            score=0.85,
            path=(("color", "blue"),),
            depth=1,
            nodes_evaluated=5,
        )
        coord.publish_result(result)

        results = coord.poll_shared_results()
        assert len(results) >= 1
        assert any(r.score == pytest.approx(0.85) for r in results)

    def test_multi_agent_publish_and_poll(self, shared_stage, shared_lock) -> None:
        coord_a = AgentCoordinator(shared_stage, "agent_a", lock=shared_lock)
        coord_b = AgentCoordinator(shared_stage, "agent_b", lock=shared_lock)

        coord_a.publish_result(SearchResult(score=0.7, path=(("x", "1"),)))
        coord_b.publish_result(SearchResult(score=0.9, path=(("x", "2"),)))

        results_a = coord_a.poll_shared_results()
        results_b = coord_b.poll_shared_results()

        assert len(results_a) == 2
        assert len(results_b) == 2
        scores = sorted(r.score for r in results_a)
        assert scores[0] == pytest.approx(0.7)
        assert scores[1] == pytest.approx(0.9)


    def test_layer_isolation(self, shared_stage, shared_lock) -> None:
        """Each agent's published layer should be independent."""
        coord_a = AgentCoordinator(shared_stage, "agent_a", lock=shared_lock)
        coord_b = AgentCoordinator(shared_stage, "agent_b", lock=shared_lock)

        layer_a = coord_a.publish_result(
            SearchResult(score=0.7, path=(("x", "1"),))
        )
        layer_b = coord_b.publish_result(
            SearchResult(score=0.9, path=(("x", "2"),))
        )

        # Layers are distinct objects
        assert layer_a.identifier != layer_b.identifier

        # Both results visible through composition
        results = coord_a.poll_shared_results()
        scores = sorted(r.score for r in results)
        assert len(scores) >= 2
        assert scores[-1] == pytest.approx(0.9)


class TestMergeResults:
    """Pure-Python tests for result merging — no USD required."""

    def test_merge_results(self) -> None:
        results = [
            SearchResult(score=0.3, path=(("a", "1"),)),
            SearchResult(score=0.9, path=(("a", "2"),)),
            SearchResult(score=0.5, path=(("a", "3"),)),
        ]
        best = AgentCoordinator.merge_results(results)
        assert best.score == 0.9

    def test_merge_empty(self) -> None:
        best = AgentCoordinator.merge_results([])
        assert best.score == 0.0


class TestRoundRobinPartition:
    def test_partition_even(self) -> None:
        variants = [("c", "r"), ("c", "g"), ("c", "b"), ("c", "y")]
        rr = RoundRobinPartition(2)
        agent0 = rr.assign(0, variants)
        agent1 = rr.assign(1, variants)
        assert len(agent0) == 2
        assert len(agent1) == 2
        assert set(agent0 + agent1) == set(variants)

    def test_partition_uneven(self) -> None:
        variants = [("c", "r"), ("c", "g"), ("c", "b")]
        rr = RoundRobinPartition(2)
        agent0 = rr.assign(0, variants)
        agent1 = rr.assign(1, variants)
        assert len(agent0) + len(agent1) == 3


class TestDynamicStealPartition:
    def test_steal_all(self) -> None:
        pool = DynamicStealPartition()
        variants = [("c", "r"), ("c", "g"), ("c", "b")]
        pool.seed(variants)

        stolen = []
        while pool.remaining() > 0:
            v = pool.steal()
            assert v is not None
            stolen.append(v)

        assert len(stolen) == 3
        assert pool.steal() is None
