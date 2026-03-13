"""Objective functions for scoring prim configurations."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pxr import Usd


class AttributeObjective:
    """Score a prim based on the value of a named float attribute.

    If the attribute does not exist or has no authored value the score is 0.0.
    """

    def __init__(self, attr_name: str) -> None:
        self._attr_name = attr_name

    def __call__(self, stage: "Usd.Stage", prim: "Usd.Prim") -> float:
        attr = prim.GetAttribute(self._attr_name)
        if not attr or not attr.HasAuthoredValue():
            return 0.0
        val = attr.Get()
        if val is None:
            return 0.0
        return float(val)


class CompositeObjective:
    """Weighted sum of multiple objective functions."""

    def __init__(self, objectives: list[tuple[float, "AttributeObjective | CompositeObjective | ThresholdObjective"]]) -> None:
        self._objectives = objectives

    def __call__(self, stage: "Usd.Stage", prim: "Usd.Prim") -> float:
        total = 0.0
        for weight, obj in self._objectives:
            total += weight * obj(stage, prim)
        return total


class ThresholdObjective:
    """Binary pass/fail objective: returns 1.0 if the attribute meets
    or exceeds *threshold*, otherwise 0.0.
    """

    def __init__(self, attr_name: str, threshold: float) -> None:
        self._attr_name = attr_name
        self._threshold = threshold

    def __call__(self, stage: "Usd.Stage", prim: "Usd.Prim") -> float:
        attr = prim.GetAttribute(self._attr_name)
        if not attr or not attr.HasAuthoredValue():
            return 0.0
        val = attr.Get()
        if val is None:
            return 0.0
        return 1.0 if float(val) >= self._threshold else 0.0
