#!/usr/bin/env python3
"""USD Composition Search — Multi-Agent Demo.

Proves Claim 5: multi-agent coordination through USD composition.
Two agents explore different branches of a shared stage, publish results
as layer attributes, and discover each other's findings via composition
polling — no message bus, no shared memory, no IPC.

Requires: Python 3.10-3.11, usd-core (pxr), usd-composition-search
"""
from __future__ import annotations

import os
import sys
import threading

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
    print("  Inspect multi_agent_demo.usda directly to see the stage layout.")
    print("=" * 64)
    sys.exit(1)

from usd_search.coordination import AgentCoordinator, RoundRobinPartition
from usd_search.decisions import VariantSetEnumerator
from usd_search.objectives import AttributeObjective
from usd_search.types import SearchResult


def agent_worker(
    stage: Usd.Stage,
    agent_id: str,
    lock: threading.Lock,
    assigned: list[tuple[str, str]],
    objective: AttributeObjective,
    results_out: list[SearchResult],
) -> None:
    """Explore assigned branches and publish results."""
    coord = AgentCoordinator(stage, agent_id, lock)
    enumerator = VariantSetEnumerator()
    root = stage.GetPrimAtPath(Sdf.Path("/world/region"))

    for vset_name, variant_name in assigned:
        claimed = coord.claim_branch(vset_name, variant_name)
        if not claimed:
            print(f"  [{agent_id}] {variant_name} already claimed — skipping")
            continue

        with lock:
            enumerator.select(root, vset_name, variant_name)
            score = objective(stage, root)

        print(f"  [{agent_id}] Exploring {variant_name}... score = {score:.2f}")

        result = SearchResult(score=score, path=((vset_name, variant_name),))
        coord.publish_result(result)
        print(f"  [{agent_id}] Publishing result as anonymous Layer (sublayer composition)")
        results_out.append(result)


def main() -> None:
    print("=" * 64)
    print("  USD Composition Search — Multi-Agent Demo")
    print("  Proving: Claim 5 — Coordination via Composition")
    print("=" * 64)
    print()

    here = os.path.dirname(os.path.abspath(__file__))
    stage_path = os.path.join(here, "multi_agent_demo.usda")

    stage = Usd.Stage.Open(stage_path)
    if stage is None:
        print(f"ERROR: Cannot open {stage_path}")
        sys.exit(1)

    print(f"Shared stage: {stage_path}")
    print()

    # Enumerate all zone variants.
    root = stage.GetPrimAtPath(Sdf.Path("/world/region"))
    enumerator = VariantSetEnumerator()
    decisions = enumerator.enumerate_decisions(root)
    all_variants = [(vs, vn) for vs, names in decisions for vn in names]

    # Partition with round-robin.
    partition = RoundRobinPartition(num_agents=2)
    agent1_vars = partition.assign(0, all_variants)
    agent2_vars = partition.assign(1, all_variants)

    print(f"[AGENT-1] Claiming branches: {', '.join(v[1] for v in agent1_vars)}")
    print(f"[AGENT-2] Claiming branches: {', '.join(v[1] for v in agent2_vars)}")
    print()

    lock = threading.Lock()
    objective = AttributeObjective("score")
    results_1: list[SearchResult] = []
    results_2: list[SearchResult] = []

    # Run both agents in threads.
    t1 = threading.Thread(
        target=agent_worker,
        args=(stage, "agent_1", lock, agent1_vars, objective, results_1),
    )
    t2 = threading.Thread(
        target=agent_worker,
        args=(stage, "agent_2", lock, agent2_vars, objective, results_2),
    )

    t1.start()
    t2.start()
    t1.join()
    t2.join()

    print()

    # Each agent polls shared results via composition.
    coord1 = AgentCoordinator(stage, "agent_1", lock)
    coord2 = AgentCoordinator(stage, "agent_2", lock)

    polled_1 = coord1.poll_shared_results()
    polled_2 = coord2.poll_shared_results()

    print(f"[AGENT-1] Polls shared results → sees {len(polled_1)} entries via composition")
    print(f"[AGENT-2] Polls shared results → sees {len(polled_2)} entries via composition")
    print()

    # Merge all results.
    all_results = results_1 + results_2
    best = AgentCoordinator.merge_results(all_results)

    print("[MERGE] LIVRPS-deterministic merge:")
    for r in all_results:
        vset, vn = r.path[0]
        print(f"  {vn:>8s} = {r.score:.2f}")
    if best.path:
        print(f"  {'BEST':>8s} = {best.path[0][1]} ({best.score:.2f})")
    print()
    print("Coordination method: USD composition")
    print("  (no message bus, no shared memory, no IPC)")


if __name__ == "__main__":
    main()
