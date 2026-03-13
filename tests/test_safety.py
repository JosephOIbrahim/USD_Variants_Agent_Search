"""Tests for safety constraint enforcement."""
from __future__ import annotations

import pytest

from usd_search.safety import SpecializesSafetyFloor


class TestSpecializesSafetyFloor:
    def test_load_floors(self, safety_stage: str) -> None:
        """Should load floor constraints from the safety_floor prim."""
        from pxr import Usd

        stage = Usd.Stage.Open(safety_stage)
        safety = SpecializesSafetyFloor()
        safety.load_floors(stage)

        assert safety._floors == {"min_score": 0.5}

    def test_validate_safe_variant(self, safety_stage: str) -> None:
        """The 'safe' variant (min_score=0.6) should pass validation."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(safety_stage)
        safety = SpecializesSafetyFloor()
        safety.load_floors(stage)

        root = stage.GetPrimAtPath(Sdf.Path("/Root"))
        root.GetVariantSets().GetVariantSet("mode").SetVariantSelection("safe")

        assert safety.validate(stage, root) is True
        assert safety.get_violations(stage, root) == []

    def test_validate_unsafe_variant(self, safety_stage: str) -> None:
        """The 'unsafe' variant (min_score=0.3) should fail validation."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(safety_stage)
        safety = SpecializesSafetyFloor()
        safety.load_floors(stage)

        root = stage.GetPrimAtPath(Sdf.Path("/Root"))
        root.GetVariantSets().GetVariantSet("mode").SetVariantSelection("unsafe")

        assert safety.validate(stage, root) is False
        violations = safety.get_violations(stage, root)
        assert len(violations) == 1
        assert "min_score" in violations[0]

    def test_missing_floor_prim(self, simple_decision_stage: str) -> None:
        """If the floor prim doesn't exist, everything should pass."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        safety = SpecializesSafetyFloor()
        safety.load_floors(stage)

        root = stage.GetPrimAtPath(Sdf.Path("/Root"))
        assert safety.validate(stage, root) is True

    def test_get_violations_missing_attr(self, safety_stage: str) -> None:
        """If the prim lacks a floor-constrained attribute, it's a violation."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(safety_stage)
        safety = SpecializesSafetyFloor()
        safety.load_floors(stage)

        # A plain prim with no attributes.
        plain = stage.DefinePrim("/Plain", "Xform")
        violations = safety.get_violations(stage, plain)
        assert len(violations) == 1
        assert "missing" in violations[0]
