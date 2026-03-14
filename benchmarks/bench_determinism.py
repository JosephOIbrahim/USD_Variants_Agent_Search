"""Benchmark: determinism verification.

Runs the same search multiple times and asserts that the result is identical
every time (same score, same path).  This validates that the engine is
deterministic given the same input.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


def _create_determinism_stage(tmp_path: Path) -> str:
    """Create a stage with multiple variant sets for determinism testing."""
    from pxr import Sdf, Usd

    path = str(tmp_path / "determinism.usda")
    stage = Usd.Stage.CreateNew(path)
    root = stage.DefinePrim("/Root", "Xform")

    # First variant set.
    vset1 = root.GetVariantSets().AddVariantSet("shape")
    for name, val in [("circle", 0.7), ("square", 0.4), ("triangle", 0.9)]:
        vset1.AddVariant(name)
        vset1.SetVariantSelection(name)
        with vset1.GetVariantEditContext():
            attr = root.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            attr.Set(val)
    vset1.SetVariantSelection("circle")

    stage.GetRootLayer().Save()
    return path


def test_bench_determinism(benchmark, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """Run the search N times and verify identical results each time."""
    from usd_search.engine import CompositionSearchEngine
    from usd_search.objectives import AttributeObjective
    from usd_search.types import SearchConfig

    path = _create_determinism_stage(tmp_path)
    config = SearchConfig(max_depth=3, timeout_seconds=5.0)
    objective = AttributeObjective("score")

    results: list[tuple[float, tuple[tuple[str, str], ...]]] = []

    def run_and_record() -> None:
        engine = CompositionSearchEngine(config=config)
        result = engine.search(path, "/Root", objective)
        results.append((result.score, result.path))

    benchmark(run_and_record)

    # Verify determinism: all results should be identical.
    if len(results) > 1:
        first_score, first_path = results[0]
        for score, rpath in results[1:]:
            assert score == first_score, f"Non-deterministic score: {score} != {first_score}"
            assert rpath == first_path, f"Non-deterministic path: {rpath} != {first_path}"

