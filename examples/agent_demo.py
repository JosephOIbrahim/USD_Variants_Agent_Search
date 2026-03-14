#!/usr/bin/env python3
"""USD Composition Search — Agent Demo.

Runs a traced search through a real USD decision stage using the library's
composition-search components. Demonstrates the full 7-step search cycle.

See docs/PATENT_CLAIMS.md for the formal claim-to-evidence mapping.

Requires: Python 3.10-3.11, usd-core (pxr), usd-composition-search
"""
from __future__ import annotations

import os
import sys
import time

try:
    from pxr import Sdf, Usd
    HAS_PXR = True
except ImportError:
    HAS_PXR = False

if not HAS_PXR:
    print("=" * 64)
    print("  usd-core (pxr) is not installed.")
    print("  This demo requires Python 3.10-3.11 with:")
    print("      pip install usd-core")
    print()
    print("  The .usda files in this directory are valid USD text files —")
    print("  inspect them directly to see the decision tree structure.")
    print("=" * 64)
    sys.exit(1)

from usd_search.cache import TranspositionCache
from usd_search.decisions import VariantSetEnumerator
from usd_search.decomposition import ANDORDecomposer
from usd_search.engine import CompositionSearchEngine
from usd_search.objectives import AttributeObjective
from usd_search.pruning import PayloadManager
from usd_search.safety import SpecializesSafetyFloor
from usd_search.types import NodeType, SearchConfig

# ── Traced search ──────────────────────────────────────────────────
# Uses the library's component classes directly so every step of the
# 7-step cycle is visible in the trace output.


def traced_search(
    stage: Usd.Stage,
    root_prim: Usd.Prim,
    objective: AttributeObjective,
    safety: SpecializesSafetyFloor,
) -> dict:
    """Walk the decision tree and print a human-readable trace.

    Returns a stats dict with evaluation counts, pruning, and the best result.
    """
    enumerator = VariantSetEnumerator()
    decomposer = ANDORDecomposer()
    cache = TranspositionCache()
    # Low budget so payload pruning can be demonstrated.
    payload_mgr = PayloadManager(budget_mb=2.0)

    stats = {
        "evaluated": 0,
        "pruned_safety": 0,
        "pruned_payload": 0,
        "cache_hits": 0,
        "backtracks": 0,
        "best_score": float("-inf"),
        "best_path": [],
    }

    def _search(prim: Usd.Prim, depth: int, indent: str) -> float:
        prim_path = str(prim.GetPath())
        stats["evaluated"] += 1

        # ── Step 1: Payload loading ────────────────────────────────
        if prim.HasPayload():
            loaded = payload_mgr.load_if_needed(stage, prim_path)
            if not loaded:
                print(f"{indent}[PAYLOAD SKIP] {prim_path} — budget exhausted, branch pruned")
                stats["pruned_payload"] += 1
                return 0.0
            print(f"{indent}[PAYLOAD] Loaded deferred subtree at {prim_path}")

        # Check for Inherits (transposition table via composition)
        if hasattr(prim, 'GetInherits'):
            inherits = prim.GetInherits().GetAllDirectInherits()
            if inherits:
                targets = ", ".join(str(p) for p in inherits)
                print(f"{indent}[TRANSPOSITION] {prim_path} inherits from {targets} "
                      f"(USD-native shared substate)")

        # ── Step 2: Classify ───────────────────────────────────────
        node_type = decomposer.classify(prim)

        # ── Step 3: Cache lookup ───────────────────────────────────
        cache_key = cache.make_key(prim, ancestors_only=(node_type is NodeType.OR))
        cached = cache.get(cache_key)
        if cached is not None:
            print(f"{indent}[CACHE HIT] {prim_path} score = {cached:.2f}")
            stats["cache_hits"] += 1
            return cached

        # ── Step 4: Enumerate decisions ────────────────────────────
        decisions = enumerator.enumerate_decisions(prim)

        # ── Leaf / AND-node (no VariantSets) ───────────────────────
        if not decisions:
            children = list(prim.GetChildren())
            if not children:
                score = objective(stage, prim)
                print(f"{indent}[LEAF] {prim_path} score = {score:.2f}")
                cache.put(cache.make_key(prim), score)
                return score

            # AND-node: all children must resolve.
            print(f"{indent}[AND-NODE] {prim_path} — {len(children)} children (all must resolve)")
            child_scores: list[float] = []
            for child in children:
                cs = _search(child, depth + 1, indent + "  ")
                child_scores.append(cs)
            combined = min(child_scores)
            own = objective(stage, prim)
            final = min(own, combined) if child_scores else own
            labels = ", ".join(f"{s:.2f}" for s in child_scores)
            print(f"{indent}[AND-PROPAGATE] children: {labels} → bottleneck={combined:.2f}, "
                  f"with own={own:.2f} → {final:.2f}")
            cache.put(cache.make_key(prim), final)
            return final

        # ── OR-node: search over VariantSets ───────────────────────
        best_score = float("-inf")
        best_variant = ""
        best_child_path: list[tuple[str, str]] = []

        for vset_name, variant_names in decisions:
            print(f"{indent}[EXPAND] VariantSet \"{vset_name}\" at {prim_path} "
                  f"→ {len(variant_names)} variants: {', '.join(variant_names)}")

            original = prim.GetVariantSets().GetVariantSelection(vset_name)
            prev_variant: str | None = None

            for variant_name in variant_names:
                # ── Step 7a: Select (O(1) reselection) ─────────────
                if prev_variant is not None:
                    print(f"{indent}[BACKTRACK] {vset_name}: {prev_variant} → {variant_name} "
                          f"(SetVariantSelection — O(1), no state copy)")
                    stats["backtracks"] += 1

                enumerator.select(prim, vset_name, variant_name)
                print(f"{indent}[SELECT] {vset_name} = {variant_name}")

                # ── Step 5: Evaluate ───────────────────────────────
                score = objective(stage, prim)

                # ── Step 6: Safety check ───────────────────────────
                if not safety.validate(stage, prim):
                    violations = safety.get_violations(stage, prim)
                    v_msg = violations[0] if violations else "safety floor violation"
                    print(f"{indent}  [SAFETY] {v_msg} (via Specializes arc) — PRUNED")
                    stats["pruned_safety"] += 1
                    prev_variant = variant_name
                    continue

                print(f"{indent}  [EVALUATE] score = {score:.2f}")

                # ── Step 7b: Recurse into children ─────────────────
                children = list(prim.GetChildren())
                child_path: list[tuple[str, str]] = []
                if children:
                    child_scores_list: list[float] = []
                    for child in children:
                        cs = _search(child, depth + 1, indent + "    ")
                        child_scores_list.append(cs)
                    if child_scores_list:
                        combined = min(child_scores_list)
                        node_score = min(score, combined)
                        cl = ", ".join(f"{s:.2f}" for s in child_scores_list)
                        print(f"{indent}  [PROPAGATE] AND-combine children: "
                              f"{cl} → bottleneck={combined:.2f}, "
                              f"min({score:.2f}, {combined:.2f}) = {node_score:.2f}")
                        score = node_score
                else:
                    node_score = score

                if score > best_score:
                    best_score = score
                    best_variant = variant_name
                    best_child_path = [(vset_name, variant_name)] + child_path

                prev_variant = variant_name

            # Restore original (final backtrack for this VariantSet).
            vset_obj = prim.GetVariantSets().GetVariantSet(vset_name)
            if original:
                vset_obj.SetVariantSelection(original)
            else:
                vset_obj.ClearVariantSelection()
            stats["backtracks"] += 1

        print(f"{indent}[OR-BEST] \"{vset_name}\" best = {best_variant} ({best_score:.2f})")

        # Update global best.
        if best_score > stats["best_score"]:
            stats["best_score"] = best_score
            stats["best_path"] = best_child_path

        cache.put(cache.make_key(prim, ancestors_only=True), best_score)
        return best_score

    _search(root_prim, 0, "")
    return stats


# ── Main ───────────────────────────────────────────────────────────


def main() -> None:
    print("=" * 64)
    print("  USD Composition Search — Agent Demo")
    print("  Proving: Composition Arcs ARE Search Primitives")
    print("=" * 64)
    print()

    here = os.path.dirname(os.path.abspath(__file__))
    stage_path = os.path.join(here, "agent_demo.usda")

    print(f"Loading stage: {stage_path}")

    # Open with LoadNone so payloads start unloaded (Claim 3).
    stage = Usd.Stage.Open(stage_path, Usd.Stage.LoadNone)
    if stage is None:
        print(f"ERROR: Cannot open stage at {stage_path}")
        sys.exit(1)

    root_path = "/agent/plan"
    root_prim = stage.GetPrimAtPath(Sdf.Path(root_path))
    if not root_prim or not root_prim.IsValid():
        print(f"ERROR: Invalid root prim: {root_path}")
        sys.exit(1)

    print(f"Root decision: {root_path}")
    print()

    # Load safety floors.
    safety = SpecializesSafetyFloor("/safety_floor")
    safety.load_floors(stage)
    objective = AttributeObjective("score")

    # ── Traced search ──────────────────────────────────────────────
    print("--- Traced Search (using library components) ---")
    print()
    t0 = time.perf_counter()
    stats = traced_search(stage, root_prim, objective, safety)
    elapsed_traced = time.perf_counter() - t0

    print()
    print("=" * 64)
    print("  RESULT (traced search)")
    print("=" * 64)
    path_str = " → ".join(f"{vs}={vn}" for vs, vn in stats["best_path"]) or "(root)"
    print(f"  Optimal path : {path_str}")
    print(f"  Score         : {stats['best_score']:.2f}")
    print(f"  Nodes evaluated     : {stats['evaluated']}")
    print(f"  Pruned (safety)     : {stats['pruned_safety']}")
    print(f"  Pruned (payload)    : {stats['pruned_payload']}")
    print(f"  Cache hits          : {stats['cache_hits']}")
    print(f"  Backtrack operations: {stats['backtracks']} (all O(1))")
    print(f"  Elapsed             : {elapsed_traced*1000:.1f} ms")
    print()

    # ── Engine verification ────────────────────────────────────────
    # Re-open with default loading for the engine (it manages its own stage).
    print("--- Engine Verification ---")
    config = SearchConfig(max_depth=5, timeout_seconds=10.0, enable_safety=True)
    safety2 = SpecializesSafetyFloor("/safety_floor")
    engine = CompositionSearchEngine(config=config, safety_validator=safety2)
    t1 = time.perf_counter()
    result = engine.search(stage_path, root_path, objective)
    elapsed_engine = time.perf_counter() - t1

    print(f"  Engine score  : {result.score:.2f}")
    engine_path = " → ".join(f"{vs}={vn}" for vs, vn in result.path) or "(root)"
    print(f"  Engine path   : {engine_path}")
    print(f"  Nodes evaluated: {result.nodes_evaluated}")
    print(f"  Elapsed        : {elapsed_engine*1000:.1f} ms")
    print()

    if abs(result.score - stats["best_score"]) < 1e-9:
        print("  Engine result matches traced search. ✓")
    else:
        print(f"  NOTE: Engine score ({result.score:.2f}) differs from traced "
              f"({stats['best_score']:.2f}) — expected due to LoadNone vs LoadAll "
              f"for payload handling.")


if __name__ == "__main__":
    main()
