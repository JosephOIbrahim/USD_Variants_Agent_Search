"""Command-line interface for the USD composition search system."""
from __future__ import annotations

import argparse
import sys
import time


def _cmd_search(args: argparse.Namespace) -> None:
    """Run a composition search."""
    try:
        from pxr import Usd
    except ImportError:
        print("Error: usd-core is required for this command.", file=sys.stderr)
        print("Install it with: pip install usd-core", file=sys.stderr)
        print("Note: usd-core requires Python 3.10 or 3.11.", file=sys.stderr)
        sys.exit(1)

    from usd_search.engine import CompositionSearchEngine
    from usd_search.objectives import AttributeObjective
    from usd_search.safety import SpecializesSafetyFloor
    from usd_search.strategies import (
        BestFirstStrategy,
        DepthFirstStrategy,
        IterativeDeepeningStrategy,
    )
    from usd_search.types import SearchConfig

    config = SearchConfig(
        max_depth=args.max_depth,
        timeout_seconds=args.timeout,
    )

    safety = None
    if config.enable_safety:
        safety = SpecializesSafetyFloor()
        stage = Usd.Stage.Open(args.stage)
        safety.load_floors(stage)
        del stage  # engine will re-open

    strategy_map = {
        "depth_first": DepthFirstStrategy,
        "best_first": BestFirstStrategy,
        "iterative_deepening": IterativeDeepeningStrategy,
    }
    strategy = strategy_map[args.strategy]()
    engine = CompositionSearchEngine(config=config, safety_validator=safety, strategy=strategy)
    objective = AttributeObjective(args.objective)

    t0 = time.monotonic()
    result = engine.search(args.stage, args.root_prim, objective)
    elapsed = time.monotonic() - t0

    print(f"Score:           {result.score:.6f}")
    print(f"Path:            {result.path}")
    print(f"Depth:           {result.depth}")
    print(f"Nodes evaluated: {result.nodes_evaluated}")
    print(f"Elapsed:         {elapsed:.3f}s")
    if result.resolved_layer:
        print(f"Resolved layer:  {result.resolved_layer}")


def _cmd_benchmark(args: argparse.Namespace) -> None:
    """Run benchmarks (delegates to pytest-benchmark)."""
    import subprocess

    cmd = [sys.executable, "-m", "pytest", "benchmarks/", "-v", "--benchmark-only"]
    subprocess.run(cmd, check=False)


def _cmd_info(args: argparse.Namespace) -> None:
    """Print variant set information for a stage."""
    try:
        from pxr import Sdf, Usd
    except ImportError:
        print("Error: usd-core is required for this command.", file=sys.stderr)
        print("Install it with: pip install usd-core", file=sys.stderr)
        print("Note: usd-core requires Python 3.10 or 3.11.", file=sys.stderr)
        sys.exit(1)

    from usd_search.decisions import VariantSetEnumerator
    from usd_search.decomposition import ANDORDecomposer

    stage = Usd.Stage.Open(args.stage)
    if stage is None:
        print(f"Error: cannot open stage {args.stage}", file=sys.stderr)
        sys.exit(1)

    root = stage.GetPrimAtPath(Sdf.Path(args.root_prim))
    if not root or not root.IsValid():
        print(f"Error: invalid prim path {args.root_prim}", file=sys.stderr)
        sys.exit(1)

    decomposer = ANDORDecomposer()
    enumerator = VariantSetEnumerator()

    def _print_tree(prim: Usd.Prim, indent: int = 0) -> None:
        prefix = "  " * indent
        ntype = decomposer.classify(prim)
        decisions = enumerator.enumerate_decisions(prim)
        current = enumerator.get_current_selections(prim)

        print(f"{prefix}{prim.GetPath()}  [{ntype.value}]")
        for vset_name, variants in decisions:
            sel = current.get(vset_name, "<none>")
            print(f"{prefix}  VariantSet '{vset_name}': {variants}  (selected: {sel})")

        for child in prim.GetChildren():
            _print_tree(child, indent + 1)

    _print_tree(root)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="usd-search",
        description="Search over USD composition arcs for optimal variant selection.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # --- search ---
    sp_search = subparsers.add_parser("search", help="Run a composition search")
    sp_search.add_argument("--stage", required=True, help="Path to the USD stage file")
    sp_search.add_argument("--root-prim", required=True, help="Root prim path to search from")
    sp_search.add_argument(
        "--objective", required=True, help="Name of the float attribute to maximize"
    )
    sp_search.add_argument("--max-depth", type=int, default=5, help="Maximum search depth")
    sp_search.add_argument("--timeout", type=float, default=30.0, help="Timeout in seconds")
    sp_search.add_argument(
        "--strategy", choices=["depth_first", "best_first", "iterative_deepening"],
        default="depth_first", help="Search strategy"
    )
    sp_search.set_defaults(func=_cmd_search)

    # --- benchmark ---
    sp_bench = subparsers.add_parser("benchmark", help="Run benchmarks")
    sp_bench.set_defaults(func=_cmd_benchmark)

    # --- info ---
    sp_info = subparsers.add_parser("info", help="Show stage variant info")
    sp_info.add_argument("--stage", required=True, help="Path to the USD stage file")
    sp_info.add_argument("--root-prim", required=True, help="Root prim path")
    sp_info.set_defaults(func=_cmd_info)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
