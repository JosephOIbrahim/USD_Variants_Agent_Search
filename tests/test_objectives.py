"""Tests for objective functions — uses mocks to avoid USD dependency."""
from __future__ import annotations

import pytest

from usd_search.objectives import AttributeObjective, CompositeObjective, ThresholdObjective


class _MockAttr:
    """Minimal mock for Usd attribute."""

    def __init__(self, value: float | None = None, authored: bool = True) -> None:
        self._value = value
        self._authored = authored

    def HasAuthoredValue(self) -> bool:  # noqa: N802
        return self._authored

    def Get(self) -> float | None:  # noqa: N802
        return self._value


class _MockPrim:
    """Minimal mock for Usd.Prim with configurable attributes."""

    def __init__(self, attrs: dict[str, float | _MockAttr | None] | None = None) -> None:
        self._attrs = attrs or {}

    def GetAttribute(self, name: str) -> _MockAttr | None:  # noqa: N802
        if name in self._attrs:
            val = self._attrs[name]
            if isinstance(val, _MockAttr):
                return val
            return _MockAttr(val)
        return None


# Sentinel for a mock stage (objectives don't actually use the stage object).
_STAGE = object()


class TestAttributeObjective:
    def test_attribute_objective_reads_value(self) -> None:
        prim = _MockPrim({"score": 0.8})
        obj = AttributeObjective("score")
        assert obj(_STAGE, prim) == pytest.approx(0.8)

    def test_attribute_objective_missing_attr(self) -> None:
        prim = _MockPrim({})
        obj = AttributeObjective("score")
        assert obj(_STAGE, prim) == 0.0

    def test_attribute_objective_no_authored_value(self) -> None:
        prim = _MockPrim({"score": _MockAttr(value=0.8, authored=False)})
        obj = AttributeObjective("score")
        assert obj(_STAGE, prim) == 0.0


class TestThresholdObjective:
    def test_threshold_above(self) -> None:
        prim = _MockPrim({"risk": 0.7})
        obj = ThresholdObjective("risk", 0.5)
        assert obj(_STAGE, prim) == 1.0

    def test_threshold_below(self) -> None:
        prim = _MockPrim({"risk": 0.3})
        obj = ThresholdObjective("risk", 0.5)
        assert obj(_STAGE, prim) == 0.0

    def test_threshold_exact(self) -> None:
        prim = _MockPrim({"risk": 0.5})
        obj = ThresholdObjective("risk", 0.5)
        assert obj(_STAGE, prim) == 1.0

    def test_threshold_missing_attr(self) -> None:
        prim = _MockPrim({})
        obj = ThresholdObjective("risk", 0.5)
        assert obj(_STAGE, prim) == 0.0


class TestCompositeObjective:
    def test_composite_weighted_sum(self) -> None:
        def obj1(s, p): return 0.5  # noqa: ARG005
        def obj2(s, p): return 1.0  # noqa: ARG005
        composite = CompositeObjective([(2.0, obj1), (3.0, obj2)])
        result = composite(_STAGE, _MockPrim())
        assert result == pytest.approx(4.0)

    def test_composite_empty(self) -> None:
        composite = CompositeObjective([])
        assert composite(_STAGE, _MockPrim()) == 0.0

    def test_all_objectives_callable(self) -> None:
        stage = _STAGE
        prim = _MockPrim({"x": 1.0})
        attr_obj = AttributeObjective("x")
        threshold_obj = ThresholdObjective("x", 0.5)
        composite_obj = CompositeObjective([])

        # All should be callable with (stage, prim) and return a float.
        assert isinstance(attr_obj(stage, prim), float)
        assert isinstance(threshold_obj(stage, prim), float)
        assert isinstance(composite_obj(stage, prim), float)
