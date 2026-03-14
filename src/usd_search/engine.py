"""Core composition search engine — the full 7-step search cycle."""
from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from usd_search.cache import TranspositionCache
from usd_search.decisions import VariantSetEnumerator
from usd_search.decomposition import ANDORDecomposer
from usd_search.pruning import PayloadManager
from usd_search.strategies import DepthFirstStrategy
from usd_search.types import (
    NodeType,
    ObjectiveFunction,
    SafetyValidator,
    SearchConfig,
    SearchResult,
    SearchStrategy,
)

if TYPE_CHECKING:
    from pxr import Sdf, Usd

logger = logging.getLogger(__name__)


class CompositionSearchEngine:
    """AND/OR search engine over USD composition arcs.

    The search proceeds in seven steps for every node:

    1. **Load payloads** — lazily load payloads within budget.
    2. **Classify** — determine AND (references) vs OR (variant sets).
    3. **Check cache** — look up the transposition cache.
    4. **Enumerate** — list available decisions (variants / children).
    5. **Evaluate** — score the current configuration with the objective.
    6. **Safety check** — validate against safety-floor constraints.
    7. **Recurse / Backtrack** — descend into children or backtrack.

    The engine respects a wall-clock *timeout*, a *max_depth* limit, and
    a memory *budget* for payload loading.
    """

    def __init__(
        self,
        config: SearchConfig | None = None,
        safety_validator: SafetyValidator | None = None,
        strategy: SearchStrategy | None = None,
    ) -> None:
        self._config = config or SearchConfig()
        self._safety = safety_validator
        self._strategy = strategy or DepthFirstStrategy()
        self._cache = TranspositionCache()
        self._payload_mgr = PayloadManager(budget_mb=self._config.payload_budget_mb)
        self._decomposer = ANDORDecomposer()
        self._enumerator = VariantSetEnumerator()
        self._nodes_evaluated = 0
        self._start_time = 0.0

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def search(
        self,
        stage_path: str,
        root_prim_path: str,
        objective: ObjectiveFunction,
    ) -> SearchResult:
        """Open the stage at *stage_path* and search from *root_prim_path*.

        Returns the best :class:`SearchResult` found within the configured
        time and depth budgets.
        """
        from pxr import Sdf, Usd  # noqa: F811

        self._nodes_evaluated = 0
        self._start_time = time.monotonic()
        self._cache.clear()

        stage = Usd.Stage.Open(stage_path)
        if stage is None:
            raise FileNotFoundError(f"Cannot open USD stage: {stage_path}")

        prim = stage.GetPrimAtPath(Sdf.Path(root_prim_path))
        if not prim or not prim.IsValid():
            raise ValueError(f"Invalid prim path: {root_prim_path}")

        result = self._search_recursive(stage, prim, objective, depth=0)

        # Publish the winning result as a layer.
        resolved_layer: str | None = None
        try:
            layer = self._publish_result(stage, result)
            resolved_layer = layer.identifier
        except Exception:
            logger.warning("Failed to publish search result as anonymous layer", exc_info=True)

        return SearchResult(
            score=result.score,
            path=result.path,
            resolved_layer=resolved_layer,
            depth=result.depth,
            nodes_evaluated=self._nodes_evaluated,
        )

    # ------------------------------------------------------------------
    # Recursive search (7-step cycle)
    # ------------------------------------------------------------------

    def _search_recursive(
        self,
        stage: Usd.Stage,
        prim: Usd.Prim,
        objective: ObjectiveFunction,
        depth: int,
    ) -> SearchResult:
        self._nodes_evaluated += 1

        # --- Timeout guard ---
        elapsed = time.monotonic() - self._start_time
        if elapsed >= self._config.timeout_seconds:
            return SearchResult(
                score=objective(stage, prim),
                path=(),
                depth=depth,
                nodes_evaluated=self._nodes_evaluated,
            )

        # --- Depth guard ---
        if depth >= self._config.max_depth:
            return SearchResult(
                score=objective(stage, prim),
                path=(),
                depth=depth,
                nodes_evaluated=self._nodes_evaluated,
            )

        # Step 1: Load payloads
        self._load_payloads_if_needed(stage, prim)

        # Step 2: Classify node
        node_type = self._decomposer.classify(prim)

        # Step 3: Check transposition cache
        # For OR-nodes, use ancestors_only=True because the prim's own
        # selections are about to be enumerated (stale local selection
        # must not contaminate the key).
        if self._config.enable_transposition:
            is_or_node = node_type is NodeType.OR
            cache_key = self._cache.make_key(prim, ancestors_only=is_or_node)
            cached = self._cache.get(cache_key)
            if cached is not None:
                return SearchResult(
                    score=cached,
                    path=(),
                    depth=depth,
                    nodes_evaluated=self._nodes_evaluated,
                )

        # Step 4: Enumerate decisions
        decisions = self._enumerator.enumerate_decisions(prim)

        # If no variant sets, handle AND-node children or leaf evaluation.
        if not decisions:
            return self._handle_and_node_or_leaf(stage, prim, objective, depth, node_type)

        # Step 5 + 6 + 7: OR-node search over variant sets
        best_result = SearchResult(
            score=float("-inf"), path=(), depth=depth, nodes_evaluated=self._nodes_evaluated
        )

        for vset_name, variant_names in decisions:
            branch_count = 0
            original_selection = prim.GetVariantSets().GetVariantSelection(vset_name)
            candidates = [(vset_name, vn) for vn in variant_names]

            while candidates and branch_count < self._config.max_branches:
                # Check timeout
                elapsed = time.monotonic() - self._start_time
                if elapsed >= self._config.timeout_seconds:
                    break

                budget_remaining = self._config.timeout_seconds - elapsed
                _, variant_name = self._strategy.select_next(
                    list(candidates), depth, budget_remaining
                )
                candidates.remove((vset_name, variant_name))
                branch_count += 1

                # Step 7a: Select variant (O(1) reselection)
                self._enumerator.select(prim, vset_name, variant_name)

                # Step 5: Evaluate
                current_score = objective(stage, prim)

                # Feed score back to strategy (BestFirst uses this)
                if hasattr(self._strategy, 'record'):
                    self._strategy.record(vset_name, variant_name, current_score)

                # Step 6: Safety check
                if self._config.enable_safety and self._safety is not None and not self._safety.validate(stage, prim):
                    continue  # skip unsafe configurations

                # Step 7b: Recurse into children
                child_results: list[SearchResult] = []
                for child in prim.GetChildren():
                    child_result = self._search_recursive(stage, child, objective, depth + 1)
                    child_results.append(child_result)

                # Combine: AND semantics for children (hardest child dominates).
                if child_results:
                    child_scores = [r.score for r in child_results]
                    combined_child_score = self._decomposer.propagate_value(
                        NodeType.AND, child_scores
                    )
                    # AND-node composition: the bottleneck determines the score.
                    node_score = min(current_score, combined_child_score)
                else:
                    node_score = current_score

                # Build the path for this result.
                # AND-semantics: the bottleneck child determines the value.
                # Report the path through the bottleneck, not the best child.
                # NOTE: v0.1 reports a single bottleneck path; v0.2 will add
                # a full multi-path representation for all AND children.
                child_paths: tuple[tuple[str, str], ...] = ()
                if child_results:
                    bottleneck_child = min(child_results, key=lambda r: r.score)
                    child_paths = bottleneck_child.path

                selection_path = ((vset_name, variant_name),) + child_paths

                candidate = SearchResult(
                    score=node_score,
                    path=selection_path,
                    depth=depth,
                    nodes_evaluated=self._nodes_evaluated,
                )

                # OR semantics: keep the best.
                if candidate.score > best_result.score:
                    best_result = candidate

            # Restore original selection (backtrack — O(1)).
            # S4 fix: handle empty original selection correctly.
            vset_obj = prim.GetVariantSets().GetVariantSet(vset_name)
            if original_selection:
                vset_obj.SetVariantSelection(original_selection)
            else:
                vset_obj.ClearVariantSelection()

        # Cache the best score under the ancestors-only key.
        # No need to re-select variants — the key excludes local selections.
        if self._config.enable_transposition:
            cache_key = self._cache.make_key(prim, ancestors_only=True)
            self._cache.put(cache_key, best_result.score)

        return best_result

    # ------------------------------------------------------------------
    # AND-node / leaf handling
    # ------------------------------------------------------------------

    def _handle_and_node_or_leaf(
        self,
        stage: Usd.Stage,
        prim: Usd.Prim,
        objective: ObjectiveFunction,
        depth: int,
        node_type: NodeType,
    ) -> SearchResult:
        """Handle prims that have no variant sets (AND nodes or leaves)."""
        children = list(prim.GetChildren())
        if not children:
            # Leaf node — just evaluate.
            score = objective(stage, prim)
            if self._config.enable_transposition:
                key = self._cache.make_key(prim)
                self._cache.put(key, score)
            return SearchResult(
                score=score, path=(), depth=depth, nodes_evaluated=self._nodes_evaluated
            )

        # AND node: recurse into all children, combine with AND semantics.
        child_results: list[SearchResult] = []
        for child in children:
            r = self._search_recursive(stage, child, objective, depth + 1)
            child_results.append(r)

        child_scores = [r.score for r in child_results]
        combined = self._decomposer.propagate_value(NodeType.AND, child_scores)

        # AND composition: the bottleneck determines the score.
        own_score = objective(stage, prim)
        final_score = min(own_score, combined) if child_scores else own_score

        if self._config.enable_transposition:
            key = self._cache.make_key(prim)
            self._cache.put(key, final_score)

        return SearchResult(
            score=final_score, path=(), depth=depth, nodes_evaluated=self._nodes_evaluated
        )

    # ------------------------------------------------------------------
    # Payload loading
    # ------------------------------------------------------------------

    def _load_payloads_if_needed(self, stage: Usd.Stage, prim: Usd.Prim) -> None:
        """Budget-aware payload loading."""
        prim_path = str(prim.GetPath())
        self._payload_mgr.load_if_needed(stage, prim_path)

    # ------------------------------------------------------------------
    # Result publishing
    # ------------------------------------------------------------------

    def _publish_result(self, stage: Usd.Stage, result: SearchResult) -> Sdf.Layer:
        """Write resolved state as a new anonymous layer (not the session layer).

        Each search result gets its own isolated layer, added to the root
        layer's sublayer stack so it participates in LIVRPS composition.
        """
        from pxr import Sdf  # noqa: F811

        result_layer = Sdf.Layer.CreateAnonymous(f"search_result_{id(result)}")
        prim_spec = Sdf.CreatePrimInLayer(result_layer, "/search_result")

        score_spec = Sdf.AttributeSpec(prim_spec, "best_score", Sdf.ValueTypeNames.Double)
        score_spec.default = result.score

        path_strs = [f"{vs}={vn}" for vs, vn in result.path]
        path_val = "|".join(path_strs)
        path_spec = Sdf.AttributeSpec(prim_spec, "best_path", Sdf.ValueTypeNames.String)
        path_spec.default = path_val

        depth_spec = Sdf.AttributeSpec(prim_spec, "search_depth", Sdf.ValueTypeNames.Int)
        depth_spec.default = result.depth

        nodes_spec = Sdf.AttributeSpec(prim_spec, "nodes_evaluated", Sdf.ValueTypeNames.Int)
        nodes_spec.default = result.nodes_evaluated

        # Add the anonymous layer to the stage's sublayer stack.
        stage.GetRootLayer().subLayerPaths.append(result_layer.identifier)

        return result_layer
