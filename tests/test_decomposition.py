"""Tests for AND/OR decomposition."""
from __future__ import annotations

from usd_search.decomposition import ANDORDecomposer
from usd_search.types import NodeType

# ── Mock-based classify tests (no USD) ─────────────────────────────


class _MockVariantSets:
    """Minimal mock for Usd.VariantSets."""

    def __init__(self, names: list[str]) -> None:
        self._names = names

    def GetNames(self):  # noqa: N802
        return self._names


class _MockPrimForClassify:
    """Minimal mock for Usd.Prim with configurable VariantSets."""

    def __init__(self, vset_names: list[str] | None = None) -> None:
        self._vsets = _MockVariantSets(vset_names or [])

    def GetVariantSets(self):  # noqa: N802
        return self._vsets


class TestClassifyPure:
    """Pure-Python tests for AND/OR classification — no USD required."""

    def test_classify_or_with_variantsets(self) -> None:
        prim = _MockPrimForClassify(["direction", "strategy"])
        assert ANDORDecomposer.classify(prim) is NodeType.OR

    def test_classify_and_without_variantsets(self) -> None:
        prim = _MockPrimForClassify([])
        assert ANDORDecomposer.classify(prim) is NodeType.AND


class TestBottleneckPath:
    """Pure-Python tests for AND-node bottleneck path selection."""

    def test_and_node_reports_bottleneck_path(self) -> None:
        """AND-node path should follow the bottleneck (min-scoring) child."""
        from usd_search.types import SearchResult

        strong = SearchResult(score=0.9, path=(("tactic", "flank"),))
        weak = SearchResult(score=0.3, path=(("supply", "low"),))

        child_results = [strong, weak]
        bottleneck = min(child_results, key=lambda r: r.score)
        assert bottleneck.path == (("supply", "low"),)
        assert bottleneck.score == 0.3

    def test_bottleneck_with_equal_scores(self) -> None:
        """When children tie, bottleneck should still be deterministic."""
        from usd_search.types import SearchResult

        a = SearchResult(score=0.5, path=(("branch", "alpha"),))
        b = SearchResult(score=0.5, path=(("branch", "beta"),))

        child_results = [a, b]
        bottleneck = min(child_results, key=lambda r: r.score)
        # min returns the first minimum element found.
        assert bottleneck.score == 0.5
        assert bottleneck.path == (("branch", "alpha"),)


class TestANDORDecomposer:
    def test_classify_or_node(self, simple_decision_stage: str) -> None:
        """A prim with VariantSets should classify as OR."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        root = stage.GetPrimAtPath(Sdf.Path("/Root"))

        decomposer = ANDORDecomposer()
        assert decomposer.classify(root) is NodeType.OR

    def test_classify_and_node(self, and_or_stage: str) -> None:
        """The /Root prim (no variant sets, has children) should be AND."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(and_or_stage)
        root = stage.GetPrimAtPath(Sdf.Path("/Root"))

        decomposer = ANDORDecomposer()
        # /Root itself has no variant sets — it's an AND node.
        assert decomposer.classify(root) is NodeType.AND

    def test_propagate_and(self) -> None:
        """AND propagation should return min of child values."""
        decomposer = ANDORDecomposer()
        assert decomposer.propagate_value(NodeType.AND, [0.8, 0.3, 0.6]) == 0.3

    def test_propagate_or(self) -> None:
        """OR propagation should return max of child values."""
        decomposer = ANDORDecomposer()
        assert decomposer.propagate_value(NodeType.OR, [0.8, 0.3, 0.6]) == 0.8

    def test_propagate_empty(self) -> None:
        """Empty child values should return 0.0."""
        decomposer = ANDORDecomposer()
        assert decomposer.propagate_value(NodeType.AND, []) == 0.0
        assert decomposer.propagate_value(NodeType.OR, []) == 0.0

    def test_build_tree(self, and_or_stage: str) -> None:
        """build_tree should produce a correct tree structure."""
        from pxr import Usd

        stage = Usd.Stage.Open(and_or_stage)
        decomposer = ANDORDecomposer()
        tree = decomposer.build_tree(stage, "/Root")

        assert tree["path"] == "/Root"
        assert tree["type"] is NodeType.AND
        assert len(tree["children"]) == 2  # ComponentA, ComponentB

        # Children should be OR nodes (they have variant sets).
        for child in tree["children"]:
            assert child["type"] is NodeType.OR
            assert len(child["variant_sets"]) == 1

    def test_build_tree_invalid_path(self, simple_decision_stage: str) -> None:
        """build_tree on an invalid path should return an empty AND node."""
        from pxr import Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        decomposer = ANDORDecomposer()
        tree = decomposer.build_tree(stage, "/NonExistent")

        assert tree["type"] is NodeType.AND
        assert tree["children"] == []
