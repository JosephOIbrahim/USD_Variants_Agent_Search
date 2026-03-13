"""Benchmark: O(1) variant reselection vs O(n) copy-and-revert.

PATENT-CRITICAL BENCHMARKS — these must be kept strictly isolated:

  A) Backtracking cost (SetVariantSelection only) — expected O(1)
  B) Resolution cost (attribute read after selection) — expected to vary
  C) Copy-and-revert baseline — expected O(n) in state size

Benchmark A and B must NEVER be combined into a single measurement.
"""
from __future__ import annotations

import os
import tempfile

import pytest

STATE_SIZES = [100, 1_000, 10_000, 100_000]


def _create_bench_stage(num_properties: int) -> str:
    """Create a stage with a VariantSet and *num_properties* attributes per variant."""
    from pxr import Sdf, Usd

    fd, path = tempfile.mkstemp(suffix=".usda")
    os.close(fd)
    stage = Usd.Stage.CreateNew(path)
    root = stage.DefinePrim("/Root", "Xform")

    vset = root.GetVariantSets().AddVariantSet("action")
    for variant_name in ["option_a", "option_b"]:
        vset.AddVariant(variant_name)
        vset.SetVariantSelection(variant_name)
        with vset.GetVariantEditContext():
            for i in range(num_properties):
                attr = root.CreateAttribute(f"prop_{i}", Sdf.ValueTypeNames.Double)
                attr.Set(float(i))

    vset.SetVariantSelection("option_a")
    stage.GetRootLayer().Save()
    return path


# ======================================================================
# Benchmark A: Backtracking cost (SetVariantSelection ONLY — the O(1) claim)
# ======================================================================


@pytest.mark.parametrize("n", STATE_SIZES)
def test_bench_backtrack_only(n: int, benchmark, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """O(1) claim: SetVariantSelection time independent of state size.

    This benchmark ONLY measures the cost of changing the variant pointer.
    No attribute reads are performed — resolution noise must not contaminate
    the backtracking signal.
    """
    from pxr import Sdf, Usd

    path = _create_bench_stage(n)
    stage = Usd.Stage.Open(path)
    root = stage.GetPrimAtPath(Sdf.Path("/Root"))
    vset = root.GetVariantSets().GetVariantSet("action")

    def backtrack() -> None:
        vset.SetVariantSelection("option_a")
        vset.SetVariantSelection("option_b")

    benchmark(backtrack)
    os.unlink(path)


# ======================================================================
# Benchmark B: Resolution cost (attribute read after selection)
# ======================================================================


@pytest.mark.parametrize("n", STATE_SIZES)
def test_bench_resolve_after_select(n: int, benchmark, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """Resolution cost: measured separately from backtracking.

    Expected to vary with depth/property count — this is NOT the O(1) claim.
    """
    from pxr import Sdf, Usd

    path = _create_bench_stage(n)
    stage = Usd.Stage.Open(path)
    root = stage.GetPrimAtPath(Sdf.Path("/Root"))
    vset = root.GetVariantSets().GetVariantSet("action")

    def resolve() -> None:
        vset.SetVariantSelection("option_a")
        _ = root.GetAttribute("prop_0").Get()
        vset.SetVariantSelection("option_b")
        _ = root.GetAttribute("prop_0").Get()

    benchmark(resolve)
    os.unlink(path)


# ======================================================================
# Benchmark C: Copy-and-revert baseline (expected O(n))
# ======================================================================


@pytest.mark.parametrize("n", STATE_SIZES)
def test_bench_copy_revert_baseline(n: int, benchmark) -> None:  # type: ignore[no-untyped-def]
    """O(n) baseline: deep copy + revert scales linearly with state size.

    This is the approach composition-based search avoids.
    """
    state = {f"prop_{i}": float(i) for i in range(n)}

    def copy_revert() -> None:
        snapshot = dict(state)  # O(n) copy
        snapshot["prop_0"] = 999.0  # modify
        _ = dict(state)  # O(n) revert

    benchmark(copy_revert)
