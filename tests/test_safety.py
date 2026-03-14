"""Tests for safety constraint enforcement."""
from __future__ import annotations

import pytest

from usd_search.safety import SpecializesSafetyFloor

# ── Mock-based validation tests (no USD) ───────────────────────────


class _MockAttr:
    def __init__(self, value: float | None = None, authored: bool = True) -> None:
        self._value = value
        self._authored = authored

    def HasAuthoredValue(self) -> bool:  # noqa: N802
        return self._authored

    def Get(self) -> float | None:  # noqa: N802
        return self._value


class _MockPrim:
    def __init__(self, attrs: dict[str, float | _MockAttr | None] | None = None) -> None:
        self._attrs = attrs or {}

    def GetAttribute(self, name: str) -> _MockAttr | None:  # noqa: N802
        if name in self._attrs:
            val = self._attrs[name]
            if isinstance(val, _MockAttr):
                return val
            return _MockAttr(val)
        return None


_STAGE = object()


class TestSafetyFloorPure:
    """Pure-Python tests for safety validation logic — no USD required."""

    def test_validate_passes_when_above_floor(self) -> None:
        safety = SpecializesSafetyFloor()
        safety._floors = {"health": 0.3}
        prim = _MockPrim({"health": 0.8})
        assert safety.validate(_STAGE, prim) is True
        assert safety.get_violations(_STAGE, prim) == []

    def test_validate_fails_when_below_floor(self) -> None:
        safety = SpecializesSafetyFloor()
        safety._floors = {"health": 0.3}
        prim = _MockPrim({"health": 0.2})
        assert safety.validate(_STAGE, prim) is False
        violations = safety.get_violations(_STAGE, prim)
        assert len(violations) == 1
        assert "health" in violations[0]

    def test_validate_fails_when_attr_missing(self) -> None:
        safety = SpecializesSafetyFloor()
        safety._floors = {"health": 0.3}
        prim = _MockPrim({})
        assert safety.validate(_STAGE, prim) is False

    def test_validate_passes_when_no_floors(self) -> None:
        safety = SpecializesSafetyFloor()
        safety._floors = {}
        prim = _MockPrim({"anything": 0.1})
        assert safety.validate(_STAGE, prim) is True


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
        from pxr import Usd

        stage = Usd.Stage.Open(safety_stage)
        safety = SpecializesSafetyFloor()
        safety.load_floors(stage)

        # A plain prim with no attributes.
        plain = stage.DefinePrim("/Plain", "Xform")
        violations = safety.get_violations(stage, plain)
        assert len(violations) == 1
        assert "missing" in violations[0]


class TestSpecializesArcComposition:
    """Verify that Specializes arcs propagate safety floor values through USD composition."""

    def test_specializes_arc_propagates_floor_value(self, tmp_path) -> None:
        """A target prim with prepend specializes should resolve floor attrs via composition."""
        pytest.importorskip("pxr")
        from pxr import Sdf, Usd

        path = str(tmp_path / "spec_arc.usda")
        stage = Usd.Stage.CreateNew(path)

        # Create floor prim with health=0.3
        floor = stage.DefinePrim("/floor", "Xform")
        floor.CreateAttribute("health", Sdf.ValueTypeNames.Double).Set(0.3)

        # Create target prim with specializes arc pointing to floor
        target = stage.DefinePrim("/target", "Xform")
        target.GetSpecializes().AddSpecialize(Sdf.Path("/floor"))

        stage.GetRootLayer().Save()

        # The target should resolve health=0.3 through Specializes composition
        resolved = target.GetAttribute("health").Get()
        assert resolved == 0.3, f"Expected 0.3 via Specializes arc, got {resolved}"

    def test_stronger_arc_overrides_specializes(self, tmp_path) -> None:
        """Direct authoring (stronger arc) should override Specializes value."""
        pytest.importorskip("pxr")
        from pxr import Sdf, Usd

        path = str(tmp_path / "spec_override.usda")
        stage = Usd.Stage.CreateNew(path)

        # Create floor prim with health=0.3
        floor = stage.DefinePrim("/floor", "Xform")
        floor.CreateAttribute("health", Sdf.ValueTypeNames.Double).Set(0.3)

        # Create target prim with specializes arc AND direct authoring
        target = stage.DefinePrim("/target", "Xform")
        target.GetSpecializes().AddSpecialize(Sdf.Path("/floor"))
        target.CreateAttribute("health", Sdf.ValueTypeNames.Double).Set(0.9)

        stage.GetRootLayer().Save()

        # Direct authoring is stronger than Specializes in LIVRPS
        resolved = target.GetAttribute("health").Get()
        assert resolved == 0.9, f"Expected 0.9 (direct override), got {resolved}"
