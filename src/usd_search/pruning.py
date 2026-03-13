"""Payload lazy-loading manager with memory budget enforcement."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pxr import Sdf, Usd


class PayloadManager:
    """Budget-aware payload loader.

    USD payloads are deferred-load composition arcs.  This manager tracks
    which prims have been loaded and enforces a configurable memory budget
    (estimated by counting loaded prims and assuming a fixed per-prim cost).
    """

    # Rough estimate of memory per loaded payload prim (in MB).
    _ESTIMATED_MB_PER_PRIM: float = 0.5

    def __init__(self, budget_mb: float = 512.0) -> None:
        self._budget_mb = budget_mb
        self._loaded: set[str] = set()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load_if_needed(self, stage: "Usd.Stage", prim_path: str) -> bool:
        """Load the payload at *prim_path* if it is not already loaded and
        the memory budget has not been exceeded.

        Returns ``True`` if the payload was loaded (or was already loaded),
        ``False`` if loading was skipped due to budget constraints.
        """
        from pxr import Sdf, Usd  # noqa: F811 — runtime import

        if prim_path in self._loaded:
            return True

        if not self.is_within_budget():
            return False

        prim = stage.GetPrimAtPath(Sdf.Path(prim_path))
        if not prim:
            return False

        if not prim.HasPayload():
            # No payload to load — consider it trivially loaded.
            return True

        stage.Load(Sdf.Path(prim_path))
        self._loaded.add(prim_path)
        return True

    def unload(self, stage: "Usd.Stage", prim_path: str) -> None:
        """Unload the payload at *prim_path* and reclaim its budget slot."""
        from pxr import Sdf  # noqa: F811 — runtime import

        if prim_path in self._loaded:
            stage.Unload(Sdf.Path(prim_path))
            self._loaded.discard(prim_path)

    def get_loaded(self) -> set[str]:
        """Return the set of prim paths whose payloads have been loaded."""
        return set(self._loaded)

    def get_memory_usage(self) -> float:
        """Return estimated memory usage in MB."""
        return len(self._loaded) * self._ESTIMATED_MB_PER_PRIM

    def is_within_budget(self) -> bool:
        """Return ``True`` if loading one more prim would stay within budget."""
        return (len(self._loaded) + 1) * self._ESTIMATED_MB_PER_PRIM <= self._budget_mb
