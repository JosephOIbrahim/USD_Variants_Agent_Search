"""Shared test fixtures for USD composition search tests."""
from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path

from usd_search.types import SearchConfig


def _require_pxr():
    """Skip the calling test if pxr (usd-core) is not installed."""
    pytest.importorskip("pxr", reason="usd-core not installed (requires Python 3.10-3.11)")


@pytest.fixture()
def search_config() -> SearchConfig:
    """Default SearchConfig for tests."""
    return SearchConfig(max_depth=5, timeout_seconds=10.0)


@pytest.fixture()
def simple_decision_stage(tmp_path: Path) -> str:
    _require_pxr()
    from pxr import Sdf, Usd

    path = str(tmp_path / "decision.usda")
    stage = Usd.Stage.CreateNew(path)
    root = stage.DefinePrim("/Root", "Xform")

    vset = root.GetVariantSets().AddVariantSet("direction")

    for name, score_val in [("north", 0.8), ("south", 0.3), ("east", 0.6)]:
        vset.AddVariant(name)
        vset.SetVariantSelection(name)
        with vset.GetVariantEditContext():
            attr = root.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            attr.Set(score_val)

    vset.SetVariantSelection("north")
    stage.GetRootLayer().Save()
    return path


@pytest.fixture()
def nested_decision_stage(tmp_path: Path) -> str:
    _require_pxr()
    from pxr import Sdf, Usd

    path = str(tmp_path / "nested.usda")
    stage = Usd.Stage.CreateNew(path)
    root = stage.DefinePrim("/Root", "Xform")

    outer_vset = root.GetVariantSets().AddVariantSet("strategy")

    aggressive_scores = {"flank": 0.9, "charge": 0.7, "retreat": 0.2}
    conservative_scores = {"flank": 0.4, "charge": 0.3, "retreat": 0.8}

    for strategy, scores in [("aggressive", aggressive_scores),
                              ("conservative", conservative_scores)]:
        outer_vset.AddVariant(strategy)
        outer_vset.SetVariantSelection(strategy)
        with outer_vset.GetVariantEditContext():
            root_attr = root.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            root_attr.Set(0.5)

            sub = stage.DefinePrim("/Root/Sub", "Xform")
            inner_vset = sub.GetVariantSets().AddVariantSet("tactic")
            for tactic, score_val in scores.items():
                inner_vset.AddVariant(tactic)
                inner_vset.SetVariantSelection(tactic)
                with inner_vset.GetVariantEditContext():
                    attr = sub.CreateAttribute("score", Sdf.ValueTypeNames.Double)
                    attr.Set(score_val)
            inner_vset.SetVariantSelection("flank")

    outer_vset.SetVariantSelection("aggressive")
    stage.GetRootLayer().Save()
    return path


@pytest.fixture()
def and_or_stage(tmp_path: Path) -> str:
    _require_pxr()
    from pxr import Sdf, Usd

    path = str(tmp_path / "and_or.usda")
    stage = Usd.Stage.CreateNew(path)

    comp_a = stage.DefinePrim("/Root/ComponentA", "Xform")
    vset_a = comp_a.GetVariantSets().AddVariantSet("color")
    for name, val in [("red", 0.4), ("blue", 0.9)]:
        vset_a.AddVariant(name)
        vset_a.SetVariantSelection(name)
        with vset_a.GetVariantEditContext():
            attr = comp_a.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            attr.Set(val)
    vset_a.SetVariantSelection("red")

    comp_b = stage.DefinePrim("/Root/ComponentB", "Xform")
    vset_b = comp_b.GetVariantSets().AddVariantSet("size")
    for name, val in [("small", 0.3), ("large", 0.7)]:
        vset_b.AddVariant(name)
        vset_b.SetVariantSelection(name)
        with vset_b.GetVariantEditContext():
            attr = comp_b.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            attr.Set(val)
    vset_b.SetVariantSelection("small")

    root = stage.GetPrimAtPath(Sdf.Path("/Root"))
    root_attr = root.CreateAttribute("score", Sdf.ValueTypeNames.Double)
    root_attr.Set(0.5)

    stage.GetRootLayer().Save()
    return path


@pytest.fixture()
def multi_agent_stage(tmp_path: Path) -> str:
    _require_pxr()
    from pxr import Usd

    path = str(tmp_path / "coordination.usda")
    stage = Usd.Stage.CreateNew(path)
    stage.DefinePrim("/coordination", "Scope")
    stage.DefinePrim("/coordination/claims", "Scope")
    stage.DefinePrim("/coordination/results", "Scope")
    stage.GetRootLayer().Save()
    return path


@pytest.fixture()
def safety_stage(tmp_path: Path) -> str:
    _require_pxr()
    from pxr import Sdf, Usd

    path = str(tmp_path / "safety.usda")
    stage = Usd.Stage.CreateNew(path)

    floor = stage.DefinePrim("/safety_floor", "Xform")
    floor_attr = floor.CreateAttribute("min_score", Sdf.ValueTypeNames.Double)
    floor_attr.Set(0.5)

    root = stage.DefinePrim("/Root", "Xform")
    vset = root.GetVariantSets().AddVariantSet("mode")

    for name, score_val, min_val in [("safe", 0.8, 0.6), ("unsafe", 0.9, 0.3)]:
        vset.AddVariant(name)
        vset.SetVariantSelection(name)
        with vset.GetVariantEditContext():
            s_attr = root.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            s_attr.Set(score_val)
            m_attr = root.CreateAttribute("min_score", Sdf.ValueTypeNames.Double)
            m_attr.Set(min_val)

    vset.SetVariantSelection("safe")
    stage.GetRootLayer().Save()
    return path
