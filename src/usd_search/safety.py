"""Safety constraint enforcement via Specializes-based safety floors."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pxr import Usd


class SpecializesSafetyFloor:
    """Validates that a prim configuration does not violate safety floors.

    Safety floors are encoded as float attributes on a dedicated prim
    (the *floor prim*) that is referenced via a ``Specializes`` arc.
    Any float attribute on the floor prim is treated as a minimum bound:
    the corresponding attribute on the evaluated prim must be >= the floor
    value to pass validation.
    """

    def __init__(self, floor_prim_path: str = "/safety_floor") -> None:
        self._floor_prim_path = floor_prim_path
        self._floors: dict[str, float] = {}

    # ------------------------------------------------------------------
    # Floor loading
    # ------------------------------------------------------------------

    def load_floors(self, stage: "Usd.Stage") -> None:
        """Read all float attributes from the floor prim and cache them as
        minimum-bound constraints.
        """
        from pxr import Sdf, Usd  # noqa: F811 — runtime import

        floor_prim = stage.GetPrimAtPath(Sdf.Path(self._floor_prim_path))
        if not floor_prim or not floor_prim.IsValid():
            self._floors = {}
            return

        self._floors = {}
        for attr in floor_prim.GetAttributes():
            if attr.HasAuthoredValue():
                val = attr.Get()
                if isinstance(val, (int, float)):
                    self._floors[attr.GetName()] = float(val)

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def validate(self, stage: "Usd.Stage", prim: "Usd.Prim") -> bool:
        """Return ``True`` if *prim* meets all safety-floor constraints."""
        return len(self.get_violations(stage, prim)) == 0

    def get_violations(self, stage: "Usd.Stage", prim: "Usd.Prim") -> list[str]:
        """Return a list of human-readable violation descriptions.

        Each entry describes which attribute fell below its floor.
        """
        violations: list[str] = []
        for attr_name, floor_val in self._floors.items():
            attr = prim.GetAttribute(attr_name)
            if not attr or not attr.HasAuthoredValue():
                violations.append(
                    f"Attribute '{attr_name}' is missing but floor requires >= {floor_val}"
                )
                continue
            val = attr.Get()
            if val is None:
                violations.append(
                    f"Attribute '{attr_name}' has no value but floor requires >= {floor_val}"
                )
                continue
            if float(val) < floor_val:
                violations.append(
                    f"Attribute '{attr_name}' = {float(val):.4f} < floor {floor_val:.4f}"
                )
        return violations
