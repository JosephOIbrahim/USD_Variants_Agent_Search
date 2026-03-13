"""Tests for the transposition cache, including nested VariantSet collision detection.

Constraint 4 from pre-flight: the cache key MUST hash the full ancestor chain.
Two different parent selections with the same local variant name must produce
different cache keys and different scores.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path

from usd_search.cache import TranspositionCache


class TestCacheKeyLogic:
    """Pure-Python tests for cache key computation — no USD required."""

    def test_deterministic(self) -> None:
        """Same inputs must produce the same key every time."""
        cache = TranspositionCache()
        sels = [("/Root", "direction", "north"), ("/Root/Sub", "tactic", "flank")]
        k1 = cache.make_key_from_selections("/Root/Sub", sels)
        k2 = cache.make_key_from_selections("/Root/Sub", sels)
        assert k1 == k2

    def test_different_ancestors_produce_different_keys(self) -> None:
        """Different ancestor selections with the same local name ≠ same key.

        This mirrors the critical constraint-4 collision test but in pure Python.
        """
        cache = TranspositionCache()
        sels_fast = [("/Root", "mode", "fast"), ("/Root/Child", "level", "high")]
        sels_slow = [("/Root", "mode", "slow"), ("/Root/Child", "level", "high")]
        key_fast = cache.make_key_from_selections("/Root/Child", sels_fast)
        key_slow = cache.make_key_from_selections("/Root/Child", sels_slow)
        assert key_fast != key_slow

    def test_order_independent(self) -> None:
        """Selections given in any order must produce the same key."""
        cache = TranspositionCache()
        sels_a = [("/Root/Sub", "tactic", "flank"), ("/Root", "strategy", "agg")]
        sels_b = [("/Root", "strategy", "agg"), ("/Root/Sub", "tactic", "flank")]
        assert cache.make_key_from_selections("/Root/Sub", sels_a) == \
               cache.make_key_from_selections("/Root/Sub", sels_b)

    def test_different_prim_paths_produce_different_keys(self) -> None:
        """Two sibling prims with identical selections must get distinct keys."""
        cache = TranspositionCache()
        sels = [("/Root", "direction", "north")]
        k1 = cache.make_key_from_selections("/Root/A", sels)
        k2 = cache.make_key_from_selections("/Root/B", sels)
        assert k1 != k2

    def test_empty_selections(self) -> None:
        """A prim with no ancestor selections still gets a valid key."""
        cache = TranspositionCache()
        key = cache.make_key_from_selections("/Leaf", [])
        assert isinstance(key, str) and len(key) > 0


class TestTranspositionCache:
    def test_basic_put_get(self) -> None:
        cache = TranspositionCache()
        cache.put("key1", 0.5)
        assert cache.get("key1") == 0.5

    def test_miss_returns_none(self) -> None:
        cache = TranspositionCache()
        assert cache.get("nonexistent") is None

    def test_lru_eviction(self) -> None:
        cache = TranspositionCache(max_size=2)
        cache.put("a", 1.0)
        cache.put("b", 2.0)
        cache.put("c", 3.0)  # evicts "a"
        assert cache.get("a") is None
        assert cache.get("b") == 2.0
        assert cache.get("c") == 3.0

    def test_hit_rate(self) -> None:
        cache = TranspositionCache()
        cache.put("x", 1.0)
        cache.get("x")  # hit
        cache.get("y")  # miss
        assert cache.hit_rate() == pytest.approx(0.5)

    def test_clear_resets_stats(self) -> None:
        cache = TranspositionCache()
        cache.put("x", 1.0)
        cache.get("x")
        cache.clear()
        assert cache.stats()["size"] == 0
        assert cache.stats()["hits"] == 0

    def test_make_key_includes_prim_path(self, tmp_path: Path) -> None:
        """make_key should include the prim path in the key."""
        pytest.importorskip("pxr", reason="usd-core not installed")
        from pxr import Usd

        path = str(tmp_path / "test.usda")
        stage = Usd.Stage.CreateNew(path)
        root = stage.DefinePrim("/Root", "Xform")
        vset = root.GetVariantSets().AddVariantSet("color")
        vset.AddVariant("red")
        vset.SetVariantSelection("red")

        cache = TranspositionCache()
        key = cache.make_key(root)
        assert isinstance(key, str)
        assert len(key) > 0

    def test_nested_variantset_cache_collision(self, tmp_path: Path) -> None:
        """CRITICAL TEST: Two different ancestor selections with the same local
        variant name MUST produce different cache keys.

        Stage layout:
          /Root has VariantSet 'mode': fast, slow
          Under 'fast':  /Root/Child has VariantSet 'level': high (score=0.9)
          Under 'slow':  /Root/Child has VariantSet 'level': high (score=0.2)

        The local variant name 'high' is the same in both cases, but the
        resolved value differs because the parent 'mode' selection differs.
        The cache key must distinguish these two states.
        """
        pytest.importorskip("pxr", reason="usd-core not installed")
        from pxr import Sdf, Usd

        path = str(tmp_path / "nested_cache.usda")
        stage = Usd.Stage.CreateNew(path)
        root = stage.DefinePrim("/Root", "Xform")

        outer_vset = root.GetVariantSets().AddVariantSet("mode")

        # Fast mode: Child/level=high scores 0.9
        outer_vset.AddVariant("fast")
        outer_vset.SetVariantSelection("fast")
        with outer_vset.GetVariantEditContext():
            child = stage.DefinePrim("/Root/Child", "Xform")
            inner_vset = child.GetVariantSets().AddVariantSet("level")
            inner_vset.AddVariant("high")
            inner_vset.SetVariantSelection("high")
            with inner_vset.GetVariantEditContext():
                attr = child.CreateAttribute("score", Sdf.ValueTypeNames.Double)
                attr.Set(0.9)

        # Slow mode: Child/level=high scores 0.2
        outer_vset.AddVariant("slow")
        outer_vset.SetVariantSelection("slow")
        with outer_vset.GetVariantEditContext():
            child = stage.DefinePrim("/Root/Child", "Xform")
            inner_vset = child.GetVariantSets().AddVariantSet("level")
            inner_vset.AddVariant("high")
            inner_vset.SetVariantSelection("high")
            with inner_vset.GetVariantEditContext():
                attr = child.CreateAttribute("score", Sdf.ValueTypeNames.Double)
                attr.Set(0.2)

        stage.GetRootLayer().Save()

        cache = TranspositionCache()

        # State 1: mode=fast, level=high
        outer_vset.SetVariantSelection("fast")
        child = stage.GetPrimAtPath(Sdf.Path("/Root/Child"))
        child.GetVariantSets().GetVariantSet("level").SetVariantSelection("high")
        key_fast = cache.make_key(child)
        score_fast = child.GetAttribute("score").Get()

        # State 2: mode=slow, level=high
        outer_vset.SetVariantSelection("slow")
        child = stage.GetPrimAtPath(Sdf.Path("/Root/Child"))
        child.GetVariantSets().GetVariantSet("level").SetVariantSelection("high")
        key_slow = cache.make_key(child)
        score_slow = child.GetAttribute("score").Get()

        # The keys MUST be different even though the local variant name is the same.
        assert key_fast != key_slow, (
            "Cache collision! Same key for different ancestor selections: "
            f"fast->high and slow->high both hash to {key_fast}"
        )

        # Verify the scores actually differ to confirm the test is meaningful.
        assert score_fast == pytest.approx(0.9)
        assert score_slow == pytest.approx(0.2)

        # Verify cache returns correct values for each key.
        cache.put(key_fast, float(score_fast))
        cache.put(key_slow, float(score_slow))
        assert cache.get(key_fast) == pytest.approx(0.9)
        assert cache.get(key_slow) == pytest.approx(0.2)
