"""Transposition cache for memoizing variant-selection states."""
from __future__ import annotations

import hashlib
from collections import OrderedDict
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pxr import Usd


class TranspositionCache:
    """LRU cache keyed by the full variant-selection state of a prim.

    Two prims that arrive at identical variant selections (regardless of the
    order in which those selections were made) will share the same cache key,
    avoiding redundant objective-function evaluations.
    """

    def __init__(self, max_size: int = 10000) -> None:
        self._max_size = max_size
        self._cache: OrderedDict[str, float] = OrderedDict()
        self._hits = 0
        self._misses = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get(self, key: str) -> float | None:
        """Look up a cached score. Returns ``None`` on miss."""
        if key in self._cache:
            self._hits += 1
            self._cache.move_to_end(key)
            return self._cache[key]
        self._misses += 1
        return None

    def put(self, key: str, value: float) -> None:
        """Store *value* under *key*, evicting the oldest entry if full."""
        if key in self._cache:
            self._cache.move_to_end(key)
            self._cache[key] = value
            return
        if len(self._cache) >= self._max_size:
            self._cache.popitem(last=False)
        self._cache[key] = value

    def make_key(self, prim: Usd.Prim, *, ancestors_only: bool = False) -> str:
        """Build a deterministic hash from the variant selections on *prim*
        and all of its ancestors up to the pseudo-root.

        When *ancestors_only* is ``True``, the prim's own variant selections
        are excluded from the key.  Use this for OR-nodes where the prim's
        selections are being enumerated — the key should capture only the
        ancestor context, not the current (stale) local selection.

        The (path, vset, variant) triples are sorted so that two identical
        selection sets always hash identically regardless of traversal order.
        """
        from pxr import Sdf  # noqa: F811 — runtime import

        selections: list[tuple[str, str, str]] = []
        prim_path = prim.GetPath()
        current: Usd.Prim | None = prim if not ancestors_only else prim.GetParent()
        while current and current.GetPath() != Sdf.Path("/"):
            vsets = current.GetVariantSets()
            for name in sorted(vsets.GetNames()):
                sel = vsets.GetVariantSelection(name)
                if sel:
                    selections.append((str(current.GetPath()), name, sel))
            current = current.GetParent()

        return self.make_key_from_selections(str(prim_path), selections)

    @staticmethod
    def make_key_from_selections(
        prim_path: str,
        selections: list[tuple[str, str, str]],
    ) -> str:
        """Compute a cache key from raw selection data (no USD dependency).

        *prim_path* is the path of the prim being keyed.  *selections* is a
        list of ``(ancestor_path, vset_name, variant_name)`` triples.  The
        triples are sorted internally so that identical selection sets always
        produce the same key regardless of insertion order.
        """
        sorted_sels = sorted(selections)
        raw = prim_path + "||" + "|".join(f"{p}:{n}={v}" for p, n, v in sorted_sels)
        return hashlib.sha256(raw.encode()).hexdigest()

    def hit_rate(self) -> float:
        """Return the fraction of lookups that were cache hits."""
        total = self._hits + self._misses
        if total == 0:
            return 0.0
        return self._hits / total

    def clear(self) -> None:
        """Remove all entries and reset statistics."""
        self._cache.clear()
        self._hits = 0
        self._misses = 0

    def stats(self) -> dict[str, int | float]:
        """Return a snapshot of cache statistics."""
        return {
            "hits": self._hits,
            "misses": self._misses,
            "size": len(self._cache),
            "max_size": self._max_size,
            "hit_rate": self.hit_rate(),
        }
