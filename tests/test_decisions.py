"""Tests for the VariantSet decision manager."""
from __future__ import annotations

import pytest

from usd_search.decisions import VariantSetEnumerator


class TestVariantSetEnumerator:
    def test_enumerate_decisions(self, simple_decision_stage: str) -> None:
        """Should list the 'direction' VariantSet with 3 variants."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        root = stage.GetPrimAtPath(Sdf.Path("/Root"))

        decisions = VariantSetEnumerator.enumerate_decisions(root)
        assert len(decisions) == 1
        vset_name, variants = decisions[0]
        assert vset_name == "direction"
        assert set(variants) == {"north", "south", "east"}

    def test_select_valid_variant(self, simple_decision_stage: str) -> None:
        """Selecting a valid variant should update the selection."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        root = stage.GetPrimAtPath(Sdf.Path("/Root"))

        VariantSetEnumerator.select(root, "direction", "east")
        sels = VariantSetEnumerator.get_current_selections(root)
        assert sels["direction"] == "east"

    def test_select_invalid_variant_raises(self, simple_decision_stage: str) -> None:
        """Selecting a non-existent variant should raise ValueError."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        root = stage.GetPrimAtPath(Sdf.Path("/Root"))

        with pytest.raises(ValueError, match="not found"):
            VariantSetEnumerator.select(root, "direction", "west")

    def test_get_current_selections(self, simple_decision_stage: str) -> None:
        """Should return current variant selections."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        root = stage.GetPrimAtPath(Sdf.Path("/Root"))

        sels = VariantSetEnumerator.get_current_selections(root)
        assert "direction" in sels
        assert sels["direction"] in {"north", "south", "east"}

    def test_iterate_variants_restores_selection(self, simple_decision_stage: str) -> None:
        """iterate_variants should restore the original selection on exit."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        root = stage.GetPrimAtPath(Sdf.Path("/Root"))

        VariantSetEnumerator.select(root, "direction", "south")
        visited: list[str] = []

        with VariantSetEnumerator.iterate_variants(root, "direction") as variants:
            for name in variants:
                visited.append(name)

        assert len(visited) == 3
        # Original selection restored.
        assert VariantSetEnumerator.get_current_selections(root)["direction"] == "south"

    def test_enumerate_empty_prim(self, simple_decision_stage: str) -> None:
        """A prim with no variant sets should return an empty list."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        # Define a plain prim with no variant sets.
        plain = stage.DefinePrim("/Plain", "Xform")

        decisions = VariantSetEnumerator.enumerate_decisions(plain)
        assert decisions == []
