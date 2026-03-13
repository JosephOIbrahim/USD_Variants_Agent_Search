"""Multi-agent coordination for parallel variant search.

v0.1 uses threads with a shared Usd.Stage and anonymous layers.
Cross-process coordination with file-based layers is deferred to v0.2.
"""
from __future__ import annotations

import json
import threading
import time
from typing import TYPE_CHECKING

from usd_search.types import SearchResult

if TYPE_CHECKING:
    from pxr import Sdf, Usd


class AgentCoordinator:
    """Coordinates multiple search agents via a shared in-memory USD stage.

    All agents share a single ``Usd.Stage`` instance and synchronize access
    through a ``threading.Lock``.  Each agent publishes results as attributes
    on prims under ``/coordination/results/<agent_id>``.
    """

    def __init__(
        self,
        shared_stage: "Usd.Stage",
        agent_id: str,
        lock: threading.Lock | None = None,
    ) -> None:
        self._stage = shared_stage
        self._agent_id = agent_id
        self._lock = lock or threading.Lock()
        self._claimed: set[tuple[str, str]] = set()

    # ------------------------------------------------------------------
    # Branch claiming
    # ------------------------------------------------------------------

    def claim_branch(self, vset_name: str, variant_name: str) -> bool:
        """Attempt to claim a (vset, variant) branch for this agent.

        Returns ``True`` if the branch was not already claimed.
        Thread-safe via the shared lock.
        """
        from pxr import Sdf

        key = (vset_name, variant_name)
        coord_path = Sdf.Path(f"/coordination/claims/{vset_name}_{variant_name}")

        with self._lock:
            prim = self._stage.GetPrimAtPath(coord_path)
            if prim and prim.IsValid():
                attr = prim.GetAttribute("claimed_by")
                if attr and attr.HasAuthoredValue():
                    existing = attr.Get()
                    if existing and existing != self._agent_id:
                        return False

            prim = self._stage.OverridePrim(coord_path)
            attr = prim.CreateAttribute("claimed_by", Sdf.ValueTypeNames.String)
            attr.Set(self._agent_id)
            ts_attr = prim.CreateAttribute("claimed_at", Sdf.ValueTypeNames.Double)
            ts_attr.Set(time.time())
            self._claimed.add(key)
            return True

    # ------------------------------------------------------------------
    # Result publishing
    # ------------------------------------------------------------------

    def publish_result(self, result: SearchResult) -> "Sdf.Layer":
        """Write *result* into the shared stage and return the session layer.

        Uses the session layer so results are non-destructive to the root layer.
        """
        from pxr import Sdf

        result_path = Sdf.Path(f"/coordination/results/{self._agent_id}")

        with self._lock:
            prim = self._stage.OverridePrim(result_path)

            score_attr = prim.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            score_attr.Set(result.score)

            path_str = json.dumps(list(result.path))
            path_attr = prim.CreateAttribute("path", Sdf.ValueTypeNames.String)
            path_attr.Set(path_str)

            depth_attr = prim.CreateAttribute("depth", Sdf.ValueTypeNames.Int)
            depth_attr.Set(result.depth)

            nodes_attr = prim.CreateAttribute("nodes_evaluated", Sdf.ValueTypeNames.Int)
            nodes_attr.Set(result.nodes_evaluated)

        return self._stage.GetRootLayer()

    # ------------------------------------------------------------------
    # Polling
    # ------------------------------------------------------------------

    def poll_shared_results(self) -> list[SearchResult]:
        """Read all published results from the shared stage."""
        from pxr import Sdf

        results: list[SearchResult] = []
        results_root = self._stage.GetPrimAtPath(Sdf.Path("/coordination/results"))
        if not results_root or not results_root.IsValid():
            return results

        with self._lock:
            for child in results_root.GetChildren():
                score_attr = child.GetAttribute("score")
                path_attr = child.GetAttribute("path")
                depth_attr = child.GetAttribute("depth")
                nodes_attr = child.GetAttribute("nodes_evaluated")

                if not score_attr or not score_attr.HasAuthoredValue():
                    continue

                score = float(score_attr.Get())
                path_data = (
                    json.loads(path_attr.Get())
                    if path_attr and path_attr.HasAuthoredValue()
                    else []
                )
                path_tuples = tuple(tuple(p) for p in path_data)
                depth = (
                    int(depth_attr.Get())
                    if depth_attr and depth_attr.HasAuthoredValue()
                    else 0
                )
                nodes = (
                    int(nodes_attr.Get())
                    if nodes_attr and nodes_attr.HasAuthoredValue()
                    else 0
                )

                results.append(
                    SearchResult(
                        score=score,
                        path=path_tuples,  # type: ignore[arg-type]
                        depth=depth,
                        nodes_evaluated=nodes,
                    )
                )

        return results

    # ------------------------------------------------------------------
    # Merging
    # ------------------------------------------------------------------

    @staticmethod
    def merge_results(results: list[SearchResult]) -> SearchResult:
        """Return the result with the highest score."""
        if not results:
            return SearchResult(score=0.0, path=())
        return max(results, key=lambda r: r.score)


# ======================================================================
# Partition strategies
# ======================================================================


class RoundRobinPartition:
    """Assign variants to agents in round-robin order."""

    def __init__(self, num_agents: int) -> None:
        self._num_agents = max(1, num_agents)

    def assign(
        self, agent_index: int, variants: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:
        """Return the subset of *variants* assigned to *agent_index*."""
        return [v for i, v in enumerate(variants) if i % self._num_agents == agent_index]


class ScoreBasedPartition:
    """Assign the top-scoring variants to earlier agents."""

    def __init__(self, num_agents: int) -> None:
        self._num_agents = max(1, num_agents)
        self._scores: dict[tuple[str, str], float] = {}

    def record_score(self, vset_name: str, variant_name: str, score: float) -> None:
        self._scores[(vset_name, variant_name)] = score

    def assign(
        self, agent_index: int, variants: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:
        """Partition *variants* by descending score, split evenly."""
        sorted_variants = sorted(
            variants, key=lambda v: self._scores.get(v, 0.0), reverse=True
        )
        chunk_size = max(1, len(sorted_variants) // self._num_agents)
        start = agent_index * chunk_size
        if agent_index == self._num_agents - 1:
            return sorted_variants[start:]
        return sorted_variants[start : start + chunk_size]


class DynamicStealPartition:
    """Work-stealing partition: agents take unclaimed work from a shared pool.

    Thread-safe: steal() uses a lock to avoid races.
    """

    def __init__(self) -> None:
        self._pool: list[tuple[str, str]] = []
        self._taken: set[tuple[str, str]] = set()
        self._lock = threading.Lock()

    def seed(self, variants: list[tuple[str, str]]) -> None:
        """Initialize the shared pool."""
        with self._lock:
            self._pool = list(variants)
            self._taken = set()

    def steal(self) -> tuple[str, str] | None:
        """Claim the next available variant from the pool."""
        with self._lock:
            for v in self._pool:
                if v not in self._taken:
                    self._taken.add(v)
                    return v
        return None

    def remaining(self) -> int:
        with self._lock:
            return len(self._pool) - len(self._taken)
