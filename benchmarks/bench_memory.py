"""Benchmark: memory scaling of payload loading."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

from usd_search.pruning import PayloadManager


def _create_payload_stage(tmp_path: Path, num_prims: int = 50) -> str:
    """Create a stage with *num_prims* child prims."""
    from pxr import Usd

    path = str(tmp_path / f"payload_{num_prims}.usda")
    stage = Usd.Stage.CreateNew(path)
    for i in range(num_prims):
        stage.DefinePrim(f"/Root/Child_{i}", "Xform")
    stage.GetRootLayer().Save()
    return path


def test_bench_payload_budget_enforcement(benchmark, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """Benchmark: PayloadManager budget enforcement with many prims."""
    from pxr import Usd

    path = _create_payload_stage(tmp_path, 100)
    stage = Usd.Stage.Open(path)

    def load_cycle() -> None:
        mgr = PayloadManager(budget_mb=25.0)  # ~50 prims at 0.5 MB each
        for i in range(100):
            mgr.load_if_needed(stage, f"/Root/Child_{i}")
        assert not mgr.is_within_budget() or mgr.get_memory_usage() <= 25.0

    benchmark(load_cycle)


def test_bench_memory_tracking_overhead(benchmark) -> None:  # type: ignore[no-untyped-def]
    """Benchmark: overhead of memory tracking operations."""
    mgr = PayloadManager(budget_mb=1000.0)

    def track_ops() -> None:
        for i in range(1000):
            mgr._loaded.add(f"/Root/Prim_{i}")
        _ = mgr.get_memory_usage()
        _ = mgr.is_within_budget()
        mgr._loaded.clear()

    benchmark(track_ops)
