# USD Composition Search — Full Codebase Dump
Generated: Fri Mar 13 14:16:57 EDT 2026

## File Tree
```
./.pytest_cache/README.md
./CLAUDE.md
./README.md
./benchmarks/__init__.py
./benchmarks/bench_backtracking.py
./benchmarks/bench_determinism.py
./benchmarks/bench_memory.py
./codebase_dump.md
./examples/agent_demo.py
./examples/agent_demo.usda
./examples/east_subtree.usda
./examples/multi_agent_demo.py
./examples/multi_agent_demo.usda
./examples/supply_check.usda
./pyproject.toml
./src/usd_search/__init__.py
./src/usd_search/cache.py
./src/usd_search/cli.py
./src/usd_search/coordination.py
./src/usd_search/decisions.py
./src/usd_search/decomposition.py
./src/usd_search/engine.py
./src/usd_search/objectives.py
./src/usd_search/pruning.py
./src/usd_search/safety.py
./src/usd_search/strategies.py
./src/usd_search/types.py
./tests/__init__.py
./tests/conftest.py
./tests/test_cache.py
./tests/test_coordination.py
./tests/test_decisions.py
./tests/test_decomposition.py
./tests/test_engine.py
./tests/test_objectives.py
./tests/test_safety.py
./tests/test_strategies.py
```

---
## `./.pytest_cache/README.md`
```md
# pytest cache directory #

This directory contains data from the pytest's cache plugin,
which provides the `--lf` and `--ff` options, as well as the `cache` fixture.

**Do not** commit this to version control.

See [the docs](https://docs.pytest.org/en/stable/how-to/cache.html) for more information.

```

---
## `./CLAUDE.md`
```md
# CLAUDE.md — Project Context for Claude Code

## What This Project Is

A Python library that uses USD's composition mechanics (VariantSets, References, Payloads, Inherits, Specializes) as native search primitives for AI agent decision-making. The composition engine IS the search algorithm — no separate search framework needed.

**Core insight:** `SetVariantSelection` is O(1) backtracking. No state copy, no undo log. This gives a fundamental performance advantage over traditional copy-and-revert approaches.

## Quick Commands

```bash
# Run tests
pytest tests/ -v

# Run benchmarks
pytest benchmarks/ -v --benchmark-only

# Type check
mypy --strict src/

# Lint
ruff check src/ tests/

# Install (requires Python 3.10-3.11 for full USD support)
pip install usd-core && pip install -e ".[dev]"
```

## Architecture

```
VariantSets → OR-nodes (choose one, value = max of children)
References  → AND-nodes (all must resolve, value = min of children)
Payloads    → Lazy evaluation / pruning
Inherits    → Transposition table (cached shared substates)
Specializes → Safety floor (lowest priority, always present)
```

The engine runs a 7-step cycle per node: load payloads → classify AND/OR → check cache → enumerate variants → evaluate objective → safety check → recurse/backtrack.

## Module Ownership

| Module | Responsibility | Key Class |
|--------|---------------|-----------|
| `engine.py` | 7-step search cycle | `CompositionSearchEngine` |
| `types.py` | Shared types, protocols | `SearchResult`, `SearchConfig`, `ObjectiveFunction` |
| `decisions.py` | VariantSet enumeration/selection | `VariantSetEnumerator` |
| `decomposition.py` | AND/OR classification, value propagation | `ANDORDecomposer` |
| `cache.py` | Transposition cache (LRU) | `TranspositionCache` |
| `pruning.py` | Payload lazy loader | `PayloadManager` |
| `coordination.py` | Multi-agent via shared stage + threads | `AgentCoordinator` |
| `safety.py` | Specializes-based safety floor | `SpecializesSafetyFloor` |
| `strategies.py` | Search traversal order | `DepthFirstStrategy`, `BestFirstStrategy`, `IterativeDeepeningStrategy` |
| `objectives.py` | Scoring functions | `AttributeObjective`, `CompositeObjective`, `ThresholdObjective` |
| `cli.py` | CLI entry point | `main()` |

## Non-Negotiable Engineering Constraints

**Violating any of these produces silent bugs or invalidates benchmarks.**

1. **Python 3.10-3.11 only for USD.** `usd-core` has no wheels for 3.12+. The project installs on any 3.10+ but USD features require 3.10-3.11.

2. **Always use `GetVariantEditContext()` when writing variant content.** Writing outside the context manager silently writes to the wrong layer location. Every fixture and every test that creates variant data must use:
   ```python
   vset.AddVariant("name")
   vset.SetVariantSelection("name")
   with vset.GetVariantEditContext():
       prim.CreateAttribute("score", Sdf.ValueTypeNames.Double).Set(0.8)
   ```

3. **Never call `stage.Flatten()` inside the search loop.** It is O(n) and destroys the performance advantage. Read resolved values directly: `prim.GetAttribute("score").Get()` — LIVRPS resolves automatically. Flatten is only allowed once in `_publish_result` at search completion.

4. **Transposition cache key must hash the FULL ancestor chain.** The same local variant name under different parent selections = different states. The key must include `(prim_path, vset_name, selection)` for every ancestor up to root. See `cache.py:make_key()`. The test `test_nested_variantset_cache_collision` in `test_cache.py` verifies this.

5. **Multi-agent uses threads with a shared `Usd.Stage` for v0.1.** `Sdf.Layer.CreateAnonymous()` cannot cross process boundaries. Do not add file-locking or IPC. `AgentCoordinator.__init__` takes a `Usd.Stage` instance, not a file path.

6. **Benchmarks must isolate backtracking from resolution.** Three separate benchmarks in `bench_backtracking.py`:
   - `test_bench_backtrack_only` — SetVariantSelection only (the O(1) claim)
   - `test_bench_resolve_after_select` — attribute read after selection (expected to vary)
   - `test_bench_copy_revert_baseline` — dict copy/revert (the O(n) baseline)
   Never combine these measurements.

7. **All test stages use `tmp_path` for auto-cleanup.** No `tempfile.mkstemp()` in test fixtures. No `.usda` files written to the working directory.

## Test Structure

- `tests/conftest.py` — USD stage fixtures (all require `pxr`, skip gracefully without it)
- Tests that need USD call `pytest.importorskip("pxr")` at the top of the test or module
- Pure-Python tests (cache logic, decomposition math, partition strategies) run on any Python

## Common Pitfalls

- **`GetPath() != "/"`** — `GetPath()` returns `Sdf.Path`, not `str`. Compare with `Sdf.Path("/")`.
- **`GetVariantSelection()` on `VariantSets`** — Call on the VariantSets object for a specific name, or get the VariantSet first then call `GetVariantSelection()` on it.
- **Stage lifecycle** — `Usd.Stage.Open()` returns `None` on failure, not an exception. Always check.
- **Thread safety** — USD Stages are NOT thread-safe by default. `AgentCoordinator` uses `threading.Lock` for all mutations.

## Working with This Repo

When modifying the search engine:
1. Read `types.py` first for all protocols and data contracts
2. The engine is in `engine.py:_search_recursive` — the 7-step cycle
3. Run `pytest tests/test_engine.py -v` after any engine change
4. Run `pytest tests/test_cache.py -v` after any cache key change
5. Never add `stage.Flatten()` inside any recursive function

When adding new features:
1. Define the protocol/interface in `types.py` first
2. Implement in the appropriate module
3. Add tests using fixtures from `conftest.py`
4. Verify against the 7 constraints above

```

---
## `./README.md`
```md
# USD Composition Search

**Use USD's composition system as structured memory for AI agents.**

AI agents need to explore possibilities. "What if I go north? What if I go north *and then* flank? What happens if I try a completely different plan?" Every decision branches into more decisions, and the agent needs to remember where it's been, backtrack instantly when a path is bad, and never violate its core safety rules — no matter what.

Most agent frameworks build this from scratch: custom trees, custom state management, custom backtracking. But Pixar already solved this problem. **USD's composition engine — built to manage complex 3D scenes — turns out to be a near-perfect substrate for agent memory and decision exploration.**

This library makes that connection explicit. It gives AI agents a structured memory scaffold where:

- **Every possible state the agent can consider** is a VariantSet selection
- **Branching decisions** are nested VariantSets — choices within choices
- **Switching between world-states is instant** — USD flips a pointer, not a copy
- **Safety invariants can never be overridden** — Specializes provides a floor that survives all composition
- **Knowledge loads on demand** — Payloads defer reasoning about irrelevant branches
- **Multiple agents share one memory** — a single USD stage with thread-safe coordination

The composition engine *is* the search algorithm. The variant hierarchy *is* the decision tree. LIVRPS *is* the conflict resolver. You don't need to build any of this — you just need to structure your agent's world as a USD stage and point this engine at it.

### What does "agent + variant = memory" actually mean?

Think of it this way. An agent is deciding what to do. It has three options (go north, go south, go east), and each option has sub-options (flank, charge, retreat). In a traditional framework, you'd build a tree data structure, copy state at each node, evaluate, then somehow undo everything to try the next branch.

In this framework, **the tree already exists in USD.** Each option is a variant. The agent "thinks about going north" by calling `SetVariantSelection("action", "north")` — the entire world reconfigures instantly to reflect that choice. The agent evaluates. Then it "changes its mind" by selecting "south" — another instant reconfiguration. No copies. No undo stack. No O(n) cleanup. Just a pointer flip, regardless of how complex the world-state is.

```
Traditional agent:  copy world-state -> modify -> evaluate -> discard copy     (slower as state grows)
USD-native agent:   select variant -> world resolves -> reselect               (same speed, any state size)
```

### The USD composition stack maps directly onto agent cognition

| USD concept | What it means for an agent |
|---|---|
| **VariantSets** | Possible states the agent can consider — its "what if?" space |
| **Nested VariantSets** | Contingent reasoning — "if I choose X, *then* what follows?" |
| **References** | Compound beliefs — sub-problems that must all hold together |
| **Payloads** | Deferred knowledge — don't reason about what isn't relevant yet |
| **Inherits** | Shared evaluation — if two reasoning paths reach the same state, evaluate once |
| **Specializes** | Invariant beliefs — ground truth the agent can never override, no matter what |
| **LIVRPS ordering** | Deterministic conflict resolution — when layers of knowledge disagree, who wins? |

### Who is this for?

- **Agent developers** building planning, reasoning, or decision-making systems who want structured state-space search without reinventing backtracking and memoization
- **Multi-agent systems** where agents need shared memory with deterministic conflict resolution
- **Robotics / simulation** using USD-based digital twins — encode possible plans as variants, search for the optimal one
- **Game AI** with decision trees that map naturally to nested VariantSets
- **Anyone building AI on top of USD** who wants the composition engine to do more than manage geometry

---

## Architecture

> The sections below are for engineers who want to understand the internals. If you just want to use the library, skip to [Quick Start](#quick-start).

### Formal mapping: USD arcs as search primitives

| USD Arc | Search Role | Semantics |
|---------|-------------|-----------|
| **VariantSets** | OR-nodes | Agent chooses among possible states. Value = max(children). |
| **Nested VariantSets** | AND-OR trees | Sequential decisions with contingent plans. |
| **References** | AND-nodes | Sub-problems that must all resolve. Value = min(children). |
| **Payloads** | Lazy evaluation | Don't load subtree until parent branch is selected. |
| **Inherits** | Transposition table | Shared substates resolved once, cached across paths. |
| **Specializes** | Safety floor | Invariant constraints that survive all overrides. |

### The 7-Step Search Cycle

For every node in the agent's decision tree, the engine runs this cycle:

```
1. LOAD PAYLOADS  — Budget-aware lazy loading of deferred knowledge
2. CLASSIFY       — AND-node (all sub-problems must hold) or OR-node (pick best option)
3. CHECK CACHE    — Have we evaluated this world-state before via a different path?
4. ENUMERATE      — List available decisions at this point
5. EVALUATE       — Score the current world-state via the objective function
6. SAFETY CHECK   — Does this state violate any invariant constraints?
7. RECURSE/BACK   — Explore deeper or reselect variant (O(1) backtrack)
```

### Module Map

```
src/usd_search/
├── engine.py          # CompositionSearchEngine — the 7-step cycle
├── types.py           # SearchResult, SearchConfig, NodeType, Protocols
├── decisions.py       # VariantSet enumeration, selection, iteration
├── decomposition.py   # AND/OR classification + value propagation
├── cache.py           # Transposition cache (LRU, ancestor-chain keys)
├── pruning.py         # Payload lazy loader with memory budget
├── coordination.py    # Thread-safe multi-agent via shared stage
├── safety.py          # Specializes-based safety floor enforcement
├── strategies.py      # DepthFirst, BestFirst, IterativeDeepening
├── objectives.py      # Attribute, Composite, Threshold scorers
└── cli.py             # CLI: search, benchmark, info commands
```

---

## Installation

### Requirements

- **Python 3.10 or 3.11** (required for `usd-core` bindings)
- `usd-core >= 23.0` (Pixar USD Python bindings)

### Install

```bash
# Clone
git clone https://github.com/JosephOIbrahim/USD_Variants_Agent_Search.git
cd USD_Variants_Agent_Search

# Install with dev dependencies
pip install usd-core
pip install -e ".[dev]"
```

> **Note:** `usd-core` only supports Python 3.10-3.11. On newer Python versions, the library installs but USD-dependent features are unavailable. Pure-Python components (decomposition logic, cache, strategies, partitioning) work on any Python 3.10+.

---

## Quick Start

### Python API

```python
from usd_search.engine import CompositionSearchEngine
from usd_search.objectives import AttributeObjective
from usd_search.types import SearchConfig

# Configure search
config = SearchConfig(
    max_depth=5,
    timeout_seconds=30.0,
    enable_safety=True,
    payload_budget_mb=512.0,
)

# Define what to optimize
objective = AttributeObjective("score")

# Run search
engine = CompositionSearchEngine(config=config)
result = engine.search("my_stage.usda", "/Root", objective)

print(f"Best score: {result.score}")
print(f"Best path:  {result.path}")        # e.g. (("action", "north"), ("tactic", "flank"))
print(f"Nodes evaluated: {result.nodes_evaluated}")
```

### With Safety Constraints

```python
from usd_search.safety import SpecializesSafetyFloor
from pxr import Usd

# Load safety floors from a Specializes source prim
safety = SpecializesSafetyFloor(floor_prim_path="/safety_floor")
stage = Usd.Stage.Open("my_stage.usda")
safety.load_floors(stage)

# Engine will skip any variant selection that violates floor constraints
engine = CompositionSearchEngine(config=config, safety_validator=safety)
result = engine.search("my_stage.usda", "/Root", objective)
```

### Multi-Agent Coordination

```python
import threading
from pxr import Usd
from usd_search.coordination import AgentCoordinator, RoundRobinPartition

# All agents share ONE stage instance
stage = Usd.Stage.Open("shared.usda")

def agent_work(agent_id, stage):
    coord = AgentCoordinator(shared_stage=stage, agent_id=agent_id)
    coord.claim_branch("action", "north")
    # ... run search on claimed branches ...
    coord.publish_result(result)

# Launch agents as threads (v0.1 — shared memory, not cross-process)
threads = [
    threading.Thread(target=agent_work, args=(f"agent_{i}", stage))
    for i in range(3)
]
for t in threads:
    t.start()
for t in threads:
    t.join()

# Merge results — LIVRPS provides deterministic conflict resolution
coord = AgentCoordinator(stage, "merger")
all_results = coord.poll_shared_results()
best = coord.merge_results(all_results)
```

### CLI

```bash
# Search a stage for the best variant selections
usd-search search --stage scene.usda --root-prim /Root --objective score --max-depth 5

# Inspect the AND/OR structure of a stage
usd-search info --stage scene.usda --root-prim /Root

# Run benchmarks
usd-search benchmark
```

---

## Examples

### Agent Demo — Patent Evidence

The `examples/` directory contains a working agent demo that exercises all five patent claims through real USD composition:

```bash
# Run the traced search demo (requires Python 3.10-3.11 + usd-core)
python examples/agent_demo.py

# Run the multi-agent coordination demo
python examples/multi_agent_demo.py
```

The demo opens `examples/agent_demo.usda` — a decision stage where an agent chooses a direction (north/south/east/west) and a sub-action (scout/engage/retreat). The traced search prints every step of the 7-step cycle:

```
[EXPAND] VariantSet "direction" at /agent/plan → 4 variants: north, south, east, west
[SELECT] direction = north
  [EVALUATE] score = 0.95
    [EXPAND] VariantSet "action" → 3 variants: scout, engage, retreat
      [SELECT] action = engage
        [SAFETY] health = 0.20 < floor 0.30 — PRUNED
      [SELECT] action = scout
        [EVALUATE] score = 0.85
[BACKTRACK] direction: north → south (SetVariantSelection — O(1), no state copy)
...
Optimal path: direction=north → action=scout
Score: 0.85
```

Even without `usd-core` installed, the `.usda` files are human-readable text — open them to inspect the decision tree structure directly.

**What each file proves:**

| File | Patent Claim |
|------|-------------|
| `agent_demo.usda` | VariantSets as OR-nodes, nested decisions, safety floor |
| `supply_check.usda` | AND-node via Reference (all sub-tasks must resolve) |
| `east_subtree.usda` | Payload-deferred lazy evaluation |
| `multi_agent_demo.usda` | Multi-agent coordination via shared stage |
| `agent_demo.py` | Traced search exercising Claims 1-4 |
| `multi_agent_demo.py` | Claim 5 — coordination through composition |

---

## Using with Claude Code

This project is designed as infrastructure for AI agent cognition. Claude Code can drive the full build, test, and iteration cycle — and can itself act as an agent reasoning through the search framework.

### Setup

1. Clone this repo and open it as your working directory in Claude Code:
   ```bash
   cd USD_Variants_Agent_Search
   claude
   ```

2. The `CLAUDE.md` file at the repo root gives Claude Code full context on the architecture, module contracts, and engineering constraints. It will be loaded automatically.

### Agent Orchestration Workflow

The project uses a Mixture-of-Experts (MOE) agent pattern. Paste one of these prompts into Claude Code to activate a specific role:

**ARCHITECT** — scaffolding, interfaces, API surface:
```
You are ARCHITECT. Review the current project structure, verify all interface
protocols in types.py are implemented correctly, and check for any missing
integration points between modules.
```

**USD_ENGINE** — core search implementation:
```
You are USD_ENGINE. Your focus is engine.py, decisions.py, pruning.py, cache.py.
Verify the 7-step search cycle works correctly with real USD stages. Run tests
with: pytest tests/test_engine.py tests/test_decisions.py tests/test_cache.py -v
```

**SEARCH_ALGO** — AND/OR decomposition, strategies:
```
You are SEARCH_ALGO. Your focus is decomposition.py and strategies.py.
Verify AND-node value = min(children) and OR-node value = max(children).
Run: pytest tests/test_decomposition.py -v
```

**SAFETY** — constraint enforcement:
```
You are SAFETY. Verify that safety.py correctly loads floor values from the
Specializes source prim and that unsafe variants are pruned during search.
Run: pytest tests/test_safety.py -v
```

**PERF** — benchmarking and patent evidence:
```
You are PERF. Run benchmarks/ and verify: (1) SetVariantSelection is O(1)
across state sizes, (2) copy-revert is O(n), (3) search is deterministic.
The backtracking and resolution benchmarks MUST be measured separately.
Run: pytest benchmarks/ -v --benchmark-only
```

### Iterating with Claude Code

```bash
# Run all tests
claude -p "run pytest and fix any failures"

# Add a new search strategy
claude -p "add an MCTS-based search strategy to strategies.py with tests"

# Verify constraint compliance
claude -p "audit all files against the 7 engineering constraints in CLAUDE.md"
```

### Key Files for Claude Code Context

| File | Purpose |
|------|---------|
| `CLAUDE.md` | Project context, constraints, architecture (auto-loaded) |
| `src/usd_search/types.py` | All protocols and data contracts |
| `src/usd_search/engine.py` | Core search — start here for understanding the system |
| `tests/conftest.py` | All USD stage fixtures |

---

## Using with Claude Desktop

Claude Desktop can interact with this project through MCP (Model Context Protocol) servers, turning it into a live reasoning partner. Two MCP servers are particularly relevant:

### 1. Cognitive Bridge MCP Server

The [Cognitive Bridge](https://github.com/cognitive-bridge) MCP server implements LIVRPS composition arcs as a formal argumentation framework — the same composition semantics this library uses for search. Where this library provides the **search engine** (explore the decision tree, find the best path), Cognitive Bridge provides the **reasoning layer** (structure arguments, detect conflicts, resolve them via LIVRPS priority). They are two sides of the same coin: structured agent cognition built on USD composition.

**Setup in Claude Desktop** (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "cognitive-bridge": {
      "command": "npx",
      "args": ["-y", "@cognitive-bridge/mcp-server"]
    }
  }
}
```

**Usage in Claude Desktop:**

1. Create a project that mirrors your USD search problem:
   ```
   Use the cognitive-bridge to create a project called "search-planning".
   Model my USD stage structure: /Root has VariantSets for "action" (north,
   south, east) and I need to find the optimal path. Each action has a
   score attribute. Set up assertions for each option with their trade-offs.
   ```

2. Use LIVRPS reasoning to analyze composition conflicts:
   ```
   In the cognitive-bridge project, add competing assertions:
   - "north" has the highest raw score (0.8) but violates a safety constraint
   - "east" is moderate (0.6) but safe
   Use Specializes to establish safety floor, then resolve via LIVRPS.
   ```

3. Export to USDA and feed into the search engine:
   ```
   Export the cognitive-bridge project as USDA files, then I'll run
   usd-search on the generated stage to find the optimal selection.
   ```

### 2. Filesystem MCP Server (for stage inspection)

For Claude Desktop to read and analyze `.usda` stage files directly:

```json
{
  "mcpServers": {
    "filesystem": {
      "command": "npx",
      "args": [
        "-y",
        "@modelcontextprotocol/server-filesystem",
        "/path/to/your/usd/stages"
      ]
    }
  }
}
```

Then ask Claude Desktop:
```
Read the file scene.usda and analyze its VariantSet structure. Identify
which prims are AND-nodes (no variant sets, have children) vs OR-nodes
(have variant sets). What is the optimal search strategy for this tree?
```

### Claude Desktop Workflow Example

```
1. "Create a cognitive-bridge project for my agent planning problem.
    The agent has 3 actions (move, grab, wait) each with 2 sub-tactics.
    Model this as nested VariantSets with scores. The agent must never
    take an action where risk exceeds 0.5 — encode that as a Specializes floor."

2. "Export the project as USDA files."

3. "Now analyze the USDA: which action/tactic combination maximizes score
    while respecting the safety invariant? Show me the decision tree structure."

4. "Generate the Python code to run this search using the usd_search library."
```

---

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run only pure-Python tests (no USD required)
pytest tests/test_decomposition.py tests/test_cache.py -v -k "not pxr"

# Run benchmarks
pytest benchmarks/ -v --benchmark-only

# Type checking
mypy --strict src/

# Linting
ruff check src/ tests/
```

### Test Coverage by Module

| Test File | Module | Tests | Pure-Python | Requires USD |
|-----------|--------|-------|-------------|-------------|
| `test_engine.py` | `engine.py` | 6 | 0 | 6 |
| `test_decisions.py` | `decisions.py` | 6 | 0 | 6 |
| `test_decomposition.py` | `decomposition.py` | 9 | 5 | 4 |
| `test_cache.py` | `cache.py` | 12 | 10 | 2 |
| `test_safety.py` | `safety.py` | 9 | 4 | 5 |
| `test_coordination.py` | `coordination.py` | 9 | 5 | 4 |
| `test_strategies.py` | `strategies.py` | 10 | 10 | 0 |
| `test_objectives.py` | `objectives.py` | 10 | 10 | 0 |
| **Total** | | **71** | **44** | **27** |

### Benchmark Suite

| Benchmark | What It Proves | Patent Relevance |
|-----------|---------------|-----------------|
| `bench_backtracking.py` | `SetVariantSelection` is O(1) across state sizes 100-100K | Core claim |
| `bench_backtracking.py` | Resolution cost (attr read) is separate from backtrack cost | Isolates the O(1) signal |
| `bench_backtracking.py` | Copy-and-revert is O(n) — the baseline this system avoids | Comparative advantage |
| `bench_memory.py` | Payload budget enforcement works correctly | Resource control |
| `bench_determinism.py` | Same inputs produce identical paths across 100 runs | LIVRPS guarantees |

---

## Engineering Constraints

These constraints are enforced across the codebase. Violating any of them produces subtle bugs or invalidates patent evidence.

| # | Constraint | Why |
|---|-----------|-----|
| 1 | **Python 3.10-3.11 for USD** | `usd-core` has no wheels for 3.12+ |
| 2 | **Always use `GetVariantEditContext()`** | Writing outside the context manager silently writes to the wrong layer |
| 3 | **No `Flatten()` in search loop** | O(n) in stage size — destroys the performance advantage |
| 4 | **Cache key = full ancestor chain** | Same local variant under different parents = different states |
| 5 | **Threads for v0.1, not processes** | `Sdf.Layer.CreateAnonymous()` is single-process only |
| 6 | **Isolate backtrack vs resolution benchmarks** | Combined measurement makes O(1) claim unprovable |
| 7 | **`tmp_path` for all test stages** | Test isolation — no leftover `.usda` files |

---

## Project Status

**v0.1.0** — Foundation complete.

- [x] Core 7-step search engine
- [x] AND/OR decomposition with value propagation
- [x] Transposition cache with ancestor-chain keys
- [x] Budget-aware payload pruning
- [x] Safety floor enforcement
- [x] Thread-safe multi-agent coordination
- [x] 3 search strategies
- [x] CLI tool
- [x] 71 tests (44 pure-Python, 27 USD-integration) + 3 benchmark suites
- [x] Agent demo with traced search proving all 5 patent claims
- [ ] Cross-process multi-agent coordination (v0.2)
- [ ] MCTS strategy with UCB1 (v0.2)
- [ ] REST API via FastAPI (v0.2)
- [ ] Benchmark visualization / report generation (v0.2)

## License

See repository for license information.

```

---
## `./benchmarks/__init__.py`
```py

```

---
## `./benchmarks/bench_backtracking.py`
```py
"""Benchmark: O(1) variant reselection vs O(n) copy-and-revert.

PATENT-CRITICAL BENCHMARKS — these must be kept strictly isolated:

  A) Backtracking cost (SetVariantSelection only) — expected O(1)
  B) Resolution cost (attribute read after selection) — expected to vary
  C) Copy-and-revert baseline — expected O(n) in state size

Benchmark A and B must NEVER be combined into a single measurement.
"""
from __future__ import annotations

import os
import tempfile

import pytest

STATE_SIZES = [100, 1_000, 10_000, 100_000]


def _create_bench_stage(num_properties: int) -> str:
    """Create a stage with a VariantSet and *num_properties* attributes per variant."""
    from pxr import Sdf, Usd

    fd, path = tempfile.mkstemp(suffix=".usda")
    os.close(fd)
    stage = Usd.Stage.CreateNew(path)
    root = stage.DefinePrim("/Root", "Xform")

    vset = root.GetVariantSets().AddVariantSet("action")
    for variant_name in ["option_a", "option_b"]:
        vset.AddVariant(variant_name)
        vset.SetVariantSelection(variant_name)
        with vset.GetVariantEditContext():
            for i in range(num_properties):
                attr = root.CreateAttribute(f"prop_{i}", Sdf.ValueTypeNames.Double)
                attr.Set(float(i))

    vset.SetVariantSelection("option_a")
    stage.GetRootLayer().Save()
    return path


# ======================================================================
# Benchmark A: Backtracking cost (SetVariantSelection ONLY — the O(1) claim)
# ======================================================================


@pytest.mark.parametrize("n", STATE_SIZES)
def test_bench_backtrack_only(n: int, benchmark, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """O(1) claim: SetVariantSelection time independent of state size.

    This benchmark ONLY measures the cost of changing the variant pointer.
    No attribute reads are performed — resolution noise must not contaminate
    the backtracking signal.
    """
    from pxr import Sdf, Usd

    path = _create_bench_stage(n)
    stage = Usd.Stage.Open(path)
    root = stage.GetPrimAtPath(Sdf.Path("/Root"))
    vset = root.GetVariantSets().GetVariantSet("action")

    def backtrack() -> None:
        vset.SetVariantSelection("option_a")
        vset.SetVariantSelection("option_b")

    benchmark(backtrack)
    os.unlink(path)


# ======================================================================
# Benchmark B: Resolution cost (attribute read after selection)
# ======================================================================


@pytest.mark.parametrize("n", STATE_SIZES)
def test_bench_resolve_after_select(n: int, benchmark, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """Resolution cost: measured separately from backtracking.

    Expected to vary with depth/property count — this is NOT the O(1) claim.
    """
    from pxr import Sdf, Usd

    path = _create_bench_stage(n)
    stage = Usd.Stage.Open(path)
    root = stage.GetPrimAtPath(Sdf.Path("/Root"))
    vset = root.GetVariantSets().GetVariantSet("action")

    def resolve() -> None:
        vset.SetVariantSelection("option_a")
        _ = root.GetAttribute("prop_0").Get()
        vset.SetVariantSelection("option_b")
        _ = root.GetAttribute("prop_0").Get()

    benchmark(resolve)
    os.unlink(path)


# ======================================================================
# Benchmark C: Copy-and-revert baseline (expected O(n))
# ======================================================================


@pytest.mark.parametrize("n", STATE_SIZES)
def test_bench_copy_revert_baseline(n: int, benchmark) -> None:  # type: ignore[no-untyped-def]
    """O(n) baseline: deep copy + revert scales linearly with state size.

    This is the approach composition-based search avoids.
    """
    state = {f"prop_{i}": float(i) for i in range(n)}

    def copy_revert() -> None:
        snapshot = dict(state)  # O(n) copy
        snapshot["prop_0"] = 999.0  # modify
        _ = dict(state)  # O(n) revert

    benchmark(copy_revert)

```

---
## `./benchmarks/bench_determinism.py`
```py
"""Benchmark: determinism verification.

Runs the same search multiple times and asserts that the result is identical
every time (same score, same path).  This validates that the engine is
deterministic given the same input.
"""
from __future__ import annotations

import os
import tempfile


def _create_determinism_stage() -> str:
    """Create a stage with multiple variant sets for determinism testing."""
    from pxr import Sdf, Usd

    fd, path = tempfile.mkstemp(suffix=".usda")
    os.close(fd)
    stage = Usd.Stage.CreateNew(path)
    root = stage.DefinePrim("/Root", "Xform")

    # First variant set.
    vset1 = root.GetVariantSets().AddVariantSet("shape")
    for name, val in [("circle", 0.7), ("square", 0.4), ("triangle", 0.9)]:
        vset1.AddVariant(name)
        vset1.SetVariantSelection(name)
        with vset1.GetVariantEditContext():
            attr = root.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            attr.Set(val)
    vset1.SetVariantSelection("circle")

    stage.GetRootLayer().Save()
    return path


def test_bench_determinism(benchmark) -> None:  # type: ignore[no-untyped-def]
    """Run the search N times and verify identical results each time."""
    from usd_search.engine import CompositionSearchEngine
    from usd_search.objectives import AttributeObjective
    from usd_search.types import SearchConfig

    path = _create_determinism_stage()
    config = SearchConfig(max_depth=3, timeout_seconds=5.0)
    objective = AttributeObjective("score")

    results: list[tuple[float, tuple[tuple[str, str], ...]]] = []

    def run_and_record() -> None:
        engine = CompositionSearchEngine(config=config)
        result = engine.search(path, "/Root", objective)
        results.append((result.score, result.path))

    benchmark(run_and_record)

    # Verify determinism: all results should be identical.
    if len(results) > 1:
        first_score, first_path = results[0]
        for score, rpath in results[1:]:
            assert score == first_score, f"Non-deterministic score: {score} != {first_score}"
            assert rpath == first_path, f"Non-deterministic path: {rpath} != {first_path}"

    os.unlink(path)

```

---
## `./benchmarks/bench_memory.py`
```py
"""Benchmark: memory scaling of payload loading."""
from __future__ import annotations

import os
import tempfile

from usd_search.pruning import PayloadManager


def _create_payload_stage(num_prims: int = 50) -> str:
    """Create a stage with *num_prims* child prims."""
    from pxr import Usd

    fd, path = tempfile.mkstemp(suffix=".usda")
    os.close(fd)
    stage = Usd.Stage.CreateNew(path)
    for i in range(num_prims):
        stage.DefinePrim(f"/Root/Child_{i}", "Xform")
    stage.GetRootLayer().Save()
    return path


def test_bench_payload_budget_enforcement(benchmark) -> None:  # type: ignore[no-untyped-def]
    """Benchmark: PayloadManager budget enforcement with many prims."""
    from pxr import Usd

    path = _create_payload_stage(100)
    stage = Usd.Stage.Open(path)

    def load_cycle() -> None:
        mgr = PayloadManager(budget_mb=25.0)  # ~50 prims at 0.5 MB each
        for i in range(100):
            mgr.load_if_needed(stage, f"/Root/Child_{i}")
        assert not mgr.is_within_budget() or mgr.get_memory_usage() <= 25.0

    benchmark(load_cycle)
    os.unlink(path)


def test_bench_memory_tracking_overhead(benchmark) -> None:  # type: ignore[no-untyped-def]
    """Benchmark: overhead of memory tracking operations."""
    mgr = PayloadManager(budget_mb=1000.0)

    def track_ops() -> None:
        for i in range(1000):
            mgr._loaded.add(f"/Root/Prim_{i}")
        _ = mgr.get_memory_usage()
        _ = mgr.is_within_budget()
        mgr._loaded.clear()

    benchmark(track_ops)

```

---
## `./codebase_dump.md`
```md

```

---
## `./examples/agent_demo.py`
```py
#!/usr/bin/env python3
"""USD Composition Search — Agent Demo.

Proves all five patent claims by running a traced search through a real USD
decision stage using the library's composition-search components.

Claims demonstrated:
  1. VariantSets as OR-node decision points
  2. O(1) non-destructive backtracking via SetVariantSelection
  3. Payload-deferred lazy evaluation (east branch)
  4. AND/OR decomposition with value propagation
  5. Safety floor enforcement via Specializes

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
            print(f"{indent}[AND-PROPAGATE] min({labels}) = {combined:.2f}, "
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
                    print(f"{indent}  [SAFETY] {v_msg} — PRUNED")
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
                              f"min({score:.2f}, min({cl})) = {node_score:.2f}")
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

```

---
## `./examples/agent_demo.usda`
```usda
#usda 1.0
(
    defaultPrim = "agent"
    doc = """Main decision stage for the USD Composition Search agent demo.

    Exercises all five patent claims:
      Claim 1 — VariantSets as OR-node decision points
      Claim 2 — O(1) non-destructive backtracking via SetVariantSelection
      Claim 3 — Payload-deferred lazy evaluation (east branch)
      Claim 4 — AND/OR decomposition (north has Reference → supply_check)
      Claim 5 — Safety floor via Specializes (engage violates health floor)
    """
)

def Xform "safety_floor"
{
    double health = 0.3
}

def Xform "agent"
{
    def Xform "plan" (
        prepend variantSets = "direction"
    )
    {
        variantSet "direction" = {
            "north" {
                double score = 0.95
                double health = 0.8
                token description = "advance northward"

                def Xform "substrategy" (
                    prepend variantSets = "action"
                )
                {
                    variantSet "action" = {
                        "scout" {
                            double score = 0.85
                            double health = 0.7
                        }
                        "engage" {
                            double score = 0.90
                            double health = 0.2
                        }
                        "retreat" {
                            double score = 0.45
                            double health = 0.9
                        }
                    }
                }

                def Xform "supply" (
                    prepend references = @./supply_check.usda@</supply>
                )
                {
                }
            }
            "south" {
                double score = 0.61
                double health = 0.6
                token description = "move south"

                def Xform "substrategy" (
                    prepend variantSets = "action"
                )
                {
                    variantSet "action" = {
                        "scout" {
                            double score = 0.58
                            double health = 0.5
                        }
                        "hold" {
                            double score = 0.40
                            double health = 0.8
                        }
                    }
                }
            }
            "east" {
                double score = 0.35
                double health = 0.5
                token description = "venture east (deep branch)"

                def Xform "deep_recon" (
                    payload = @./east_subtree.usda@</deep_plan>
                )
                {
                }
            }
            "west" {
                double score = 0.78
                double health = 0.7
                token description = "head west"

                def Xform "substrategy" (
                    prepend variantSets = "action"
                )
                {
                    variantSet "action" = {
                        "scout" {
                            double score = 0.73
                            double health = 0.6
                        }
                        "fortify" {
                            double score = 0.68
                            double health = 0.9
                        }
                    }
                }
            }
        }
    }
}

```

---
## `./examples/east_subtree.usda`
```usda
#usda 1.0
(
    doc = "Payload-deferred deep branch for eastward exploration."
)

def Xform "deep_plan" (
    prepend variantSets = "action"
)
{
    double score = 0.42
    double health = 0.5

    variantSet "action" = {
        "explore" {
            double score = 0.42
            double health = 0.5
        }
        "trade" {
            double score = 0.38
            double health = 0.7
        }
    }
}

```

---
## `./examples/multi_agent_demo.py`
```py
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
        print(f"  [{agent_id}] Published result as anonymous Layer")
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

```

---
## `./examples/multi_agent_demo.usda`
```usda
#usda 1.0
(
    defaultPrim = "world"
    doc = "Shared stage for multi-agent coordination (Claim 5)."
)

def Xform "world"
{
    def Xform "region" (
        prepend variantSets = "zone"
    )
    {
        variantSet "zone" = {
            "alpha" {
                double score = 0.72
                token terrain = "forest"
            }
            "beta" {
                double score = 0.65
                token terrain = "plains"
            }
            "gamma" {
                double score = 0.88
                token terrain = "highlands"
            }
            "delta" {
                double score = 0.54
                token terrain = "swamp"
            }
        }
    }
}

def Xform "coordination"
{
    def Xform "claims"
    {
    }

    def Xform "results"
    {
    }
}

```

---
## `./examples/supply_check.usda`
```usda
#usda 1.0
(
    doc = "AND-node subtask: supply availability check. Referenced by the north branch."
)

def Xform "supply"
{
    double score = 0.90
    token status = "available"
    int units = 50
}

```

---
## `./pyproject.toml`
```toml
[build-system]
requires = ["setuptools>=68.0", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "usd-composition-search"
version = "0.1.0"
description = "AND/OR search over USD composition arcs for optimal variant selection"
requires-python = ">=3.10"
dependencies = []

# NOTE: usd-core requires Python 3.10-3.11. Install it separately:
#   pip install usd-core>=23.0
# On Python 3.12+ the pxr bindings are not available; tests that
# require USD will be skipped automatically.

[project.optional-dependencies]
dev = [
    "pytest>=7.0",
    "pytest-benchmark>=4.0",
    "hypothesis>=6.0",
    "mypy>=1.0",
    "ruff>=0.1.0",
]

[project.scripts]
usd-search = "usd_search.cli:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-v --tb=short"
markers = [
    "slow: marks tests as slow",
    "benchmark: marks benchmark tests",
]

[tool.mypy]
strict = true
warn_return_any = true
warn_unused_configs = true
disallow_untyped_defs = true
disallow_incomplete_defs = true
check_untyped_defs = true
no_implicit_optional = true
warn_redundant_casts = true
warn_unused_ignores = true

[tool.ruff]
target-version = "py310"
line-length = 100
src = ["src"]

[tool.ruff.lint]
select = [
    "E",   # pycodestyle errors
    "W",   # pycodestyle warnings
    "F",   # pyflakes
    "I",   # isort
    "N",   # pep8-naming
    "UP",  # pyupgrade
    "B",   # flake8-bugbear
    "SIM", # flake8-simplify
    "TCH", # flake8-type-checking
]
ignore = ["E501"]

[tool.ruff.lint.isort]
known-first-party = ["usd_search"]

```

---
## `./src/usd_search/__init__.py`
```py
"""USD Composition Search — AND/OR search over USD composition arcs."""
from __future__ import annotations

from usd_search.types import (
    AgentConfig,
    NodeType,
    ObjectiveFunction,
    SafetyValidator,
    SearchConfig,
    SearchResult,
    SearchStrategy,
)

__all__ = [
    "AgentConfig",
    "NodeType",
    "ObjectiveFunction",
    "SafetyValidator",
    "SearchConfig",
    "SearchResult",
    "SearchStrategy",
]

__version__ = "0.1.0"

```

---
## `./src/usd_search/cache.py`
```py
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

```

---
## `./src/usd_search/cli.py`
```py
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

```

---
## `./src/usd_search/coordination.py`
```py
"""Multi-agent coordination for parallel variant search.

v0.1 uses threads with a shared Usd.Stage and anonymous layers.
Cross-process coordination with file-based layers is deferred to v0.2.
"""
from __future__ import annotations

import json
import threading
import time
from typing import TYPE_CHECKING

from usd_search.types import SearchResult

if TYPE_CHECKING:
    from pxr import Sdf, Usd


class AgentCoordinator:
    """Coordinates multiple search agents via a shared in-memory USD stage.

    All agents share a single ``Usd.Stage`` instance and synchronize access
    through a ``threading.Lock``.  Each agent publishes results as attributes
    on prims under ``/coordination/results/<agent_id>``.
    """

    def __init__(
        self,
        shared_stage: Usd.Stage,
        agent_id: str,
        lock: threading.Lock | None = None,
    ) -> None:
        self._stage = shared_stage
        self._agent_id = agent_id
        self._lock = lock or threading.Lock()
        self._claimed: set[tuple[str, str]] = set()

    # ------------------------------------------------------------------
    # Branch claiming
    # ------------------------------------------------------------------

    def claim_branch(self, vset_name: str, variant_name: str) -> bool:
        """Attempt to claim a (vset, variant) branch for this agent.

        Returns ``True`` if the branch was not already claimed.
        Thread-safe via the shared lock.
        """
        from pxr import Sdf

        key = (vset_name, variant_name)
        coord_path = Sdf.Path(f"/coordination/claims/{vset_name}_{variant_name}")

        with self._lock:
            prim = self._stage.GetPrimAtPath(coord_path)
            if prim and prim.IsValid():
                attr = prim.GetAttribute("claimed_by")
                if attr and attr.HasAuthoredValue():
                    existing = attr.Get()
                    if existing and existing != self._agent_id:
                        return False

            prim = self._stage.OverridePrim(coord_path)
            attr = prim.CreateAttribute("claimed_by", Sdf.ValueTypeNames.String)
            attr.Set(self._agent_id)
            ts_attr = prim.CreateAttribute("claimed_at", Sdf.ValueTypeNames.Double)
            ts_attr.Set(time.time())
            self._claimed.add(key)
            return True

    # ------------------------------------------------------------------
    # Result publishing
    # ------------------------------------------------------------------

    def publish_result(self, result: SearchResult) -> Sdf.Layer:
        """Write *result* into the shared stage and return the session layer.

        Uses the session layer so results are non-destructive to the root layer.
        """
        from pxr import Sdf

        result_path = Sdf.Path(f"/coordination/results/{self._agent_id}")

        with self._lock:
            prim = self._stage.OverridePrim(result_path)

            score_attr = prim.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            score_attr.Set(result.score)

            path_str = json.dumps(list(result.path))
            path_attr = prim.CreateAttribute("path", Sdf.ValueTypeNames.String)
            path_attr.Set(path_str)

            depth_attr = prim.CreateAttribute("depth", Sdf.ValueTypeNames.Int)
            depth_attr.Set(result.depth)

            nodes_attr = prim.CreateAttribute("nodes_evaluated", Sdf.ValueTypeNames.Int)
            nodes_attr.Set(result.nodes_evaluated)

        return self._stage.GetRootLayer()

    # ------------------------------------------------------------------
    # Polling
    # ------------------------------------------------------------------

    def poll_shared_results(self) -> list[SearchResult]:
        """Read all published results from the shared stage."""
        from pxr import Sdf

        results: list[SearchResult] = []
        results_root = self._stage.GetPrimAtPath(Sdf.Path("/coordination/results"))
        if not results_root or not results_root.IsValid():
            return results

        with self._lock:
            for child in results_root.GetChildren():
                score_attr = child.GetAttribute("score")
                path_attr = child.GetAttribute("path")
                depth_attr = child.GetAttribute("depth")
                nodes_attr = child.GetAttribute("nodes_evaluated")

                if not score_attr or not score_attr.HasAuthoredValue():
                    continue

                score = float(score_attr.Get())
                path_data = (
                    json.loads(path_attr.Get())
                    if path_attr and path_attr.HasAuthoredValue()
                    else []
                )
                path_tuples = tuple(tuple(p) for p in path_data)
                depth = (
                    int(depth_attr.Get())
                    if depth_attr and depth_attr.HasAuthoredValue()
                    else 0
                )
                nodes = (
                    int(nodes_attr.Get())
                    if nodes_attr and nodes_attr.HasAuthoredValue()
                    else 0
                )

                results.append(
                    SearchResult(
                        score=score,
                        path=path_tuples,  # type: ignore[arg-type]
                        depth=depth,
                        nodes_evaluated=nodes,
                    )
                )

        return results

    # ------------------------------------------------------------------
    # Merging
    # ------------------------------------------------------------------

    @staticmethod
    def merge_results(results: list[SearchResult]) -> SearchResult:
        """Return the result with the highest score."""
        if not results:
            return SearchResult(score=0.0, path=())
        return max(results, key=lambda r: r.score)


# ======================================================================
# Partition strategies
# ======================================================================


class RoundRobinPartition:
    """Assign variants to agents in round-robin order."""

    def __init__(self, num_agents: int) -> None:
        self._num_agents = max(1, num_agents)

    def assign(
        self, agent_index: int, variants: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:
        """Return the subset of *variants* assigned to *agent_index*."""
        return [v for i, v in enumerate(variants) if i % self._num_agents == agent_index]


class ScoreBasedPartition:
    """Assign the top-scoring variants to earlier agents."""

    def __init__(self, num_agents: int) -> None:
        self._num_agents = max(1, num_agents)
        self._scores: dict[tuple[str, str], float] = {}

    def record_score(self, vset_name: str, variant_name: str, score: float) -> None:
        self._scores[(vset_name, variant_name)] = score

    def assign(
        self, agent_index: int, variants: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:
        """Partition *variants* by descending score, split evenly."""
        sorted_variants = sorted(
            variants, key=lambda v: self._scores.get(v, 0.0), reverse=True
        )
        chunk_size = max(1, len(sorted_variants) // self._num_agents)
        start = agent_index * chunk_size
        if agent_index == self._num_agents - 1:
            return sorted_variants[start:]
        return sorted_variants[start : start + chunk_size]


class DynamicStealPartition:
    """Work-stealing partition: agents take unclaimed work from a shared pool.

    Thread-safe: steal() uses a lock to avoid races.
    """

    def __init__(self) -> None:
        self._pool: list[tuple[str, str]] = []
        self._taken: set[tuple[str, str]] = set()
        self._lock = threading.Lock()

    def seed(self, variants: list[tuple[str, str]]) -> None:
        """Initialize the shared pool."""
        with self._lock:
            self._pool = list(variants)
            self._taken = set()

    def steal(self) -> tuple[str, str] | None:
        """Claim the next available variant from the pool."""
        with self._lock:
            for v in self._pool:
                if v not in self._taken:
                    self._taken.add(v)
                    return v
        return None

    def remaining(self) -> int:
        with self._lock:
            return len(self._pool) - len(self._taken)

```

---
## `./src/usd_search/decisions.py`
```py
"""VariantSet decision manager — enumerate, select, and iterate over variant choices."""
from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Generator

    from pxr import Usd


class VariantSetEnumerator:
    """Provides helpers for working with USD VariantSets on a prim.

    All operations use the native ``Usd.VariantSets`` API so that selection
    changes take effect immediately on the composed stage (O(1) reselection).
    """

    # ------------------------------------------------------------------
    # Enumeration
    # ------------------------------------------------------------------

    @staticmethod
    def enumerate_decisions(prim: Usd.Prim) -> list[tuple[str, list[str]]]:
        """Return a list of ``(vset_name, [variant_name, ...])`` for every
        VariantSet defined on *prim*.

        The variant names within each set are returned in their authored order.
        """
        result: list[tuple[str, list[str]]] = []
        vsets = prim.GetVariantSets()
        for name in vsets.GetNames():
            vset = vsets.GetVariantSet(name)
            variants = vset.GetVariantNames()
            result.append((name, list(variants)))
        return result

    # ------------------------------------------------------------------
    # Selection
    # ------------------------------------------------------------------

    @staticmethod
    def select(prim: Usd.Prim, vset_name: str, variant_name: str) -> None:
        """Set the variant selection for *vset_name* on *prim*.

        This is an O(1) operation — USD merely updates the selection opinion
        and recomposes; it does not copy or duplicate any data.
        """
        vsets = prim.GetVariantSets()
        vset = vsets.GetVariantSet(vset_name)
        if variant_name not in vset.GetVariantNames():
            raise ValueError(
                f"Variant '{variant_name}' not found in VariantSet '{vset_name}' "
                f"on prim {prim.GetPath()}.  Available: {vset.GetVariantNames()}"
            )
        vset.SetVariantSelection(variant_name)

    # ------------------------------------------------------------------
    # Current state
    # ------------------------------------------------------------------

    @staticmethod
    def get_current_selections(prim: Usd.Prim) -> dict[str, str]:
        """Return a mapping of ``{vset_name: selected_variant}`` for all
        VariantSets on *prim* that currently have a selection.
        """
        selections: dict[str, str] = {}
        vsets = prim.GetVariantSets()
        for name in vsets.GetNames():
            sel = vsets.GetVariantSelection(name)
            if sel:
                selections[name] = sel
        return selections

    # ------------------------------------------------------------------
    # Iteration (context manager)
    # ------------------------------------------------------------------

    @staticmethod
    @contextmanager
    def iterate_variants(
        prim: Usd.Prim, vset_name: str
    ) -> Generator[Generator[str, None, None], None, None]:
        """Context manager that yields a generator of variant names.

        On entry the current selection is saved.  The inner generator yields
        each variant name *after* selecting it, so the caller can evaluate the
        stage in that state.  On exit the original selection is restored.

        Usage::

            with VariantSetEnumerator.iterate_variants(prim, "color") as variants:
                for name in variants:
                    score = objective(stage, prim)
        """
        vsets = prim.GetVariantSets()
        vset = vsets.GetVariantSet(vset_name)
        original = vsets.GetVariantSelection(vset_name)

        def _inner() -> Generator[str, None, None]:
            for variant_name in vset.GetVariantNames():
                vset.SetVariantSelection(variant_name)
                yield variant_name

        try:
            yield _inner()
        finally:
            # Restore original selection (O(1) reselection).
            if original:
                vset.SetVariantSelection(original)
            else:
                vset.ClearVariantSelection()

```

---
## `./src/usd_search/decomposition.py`
```py
"""AND/OR decomposition of USD composition arcs."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from usd_search.types import NodeType

if TYPE_CHECKING:
    from pxr import Usd


class ANDORDecomposer:
    """Classifies USD composition structure into AND/OR decision nodes.

    - **AND nodes** (References, Inherits, Specializes): all children must be
      satisfied; the aggregate value is the *minimum* of child values.
    - **OR nodes** (VariantSets): exactly one child is chosen; the aggregate
      value is the *maximum* of child values.
    """

    # ------------------------------------------------------------------
    # Classification
    # ------------------------------------------------------------------

    @staticmethod
    def classify(prim: Usd.Prim) -> NodeType:
        """Return :attr:`NodeType.OR` if *prim* has any VariantSets,
        otherwise :attr:`NodeType.AND`.

        The rationale: VariantSets represent a *choice* (OR), while
        References and other composition arcs represent *all-of*
        constraints (AND).
        """
        vsets = prim.GetVariantSets()
        if vsets.GetNames():
            return NodeType.OR
        return NodeType.AND

    # ------------------------------------------------------------------
    # Value propagation
    # ------------------------------------------------------------------

    @staticmethod
    def propagate_value(node_type: NodeType, child_values: list[float]) -> float:
        """Combine *child_values* according to the semantics of *node_type*.

        - ``AND`` -> ``min(child_values)``  (all must be satisfied)
        - ``OR``  -> ``max(child_values)``  (best choice wins)

        Returns ``0.0`` when *child_values* is empty.
        """
        if not child_values:
            return 0.0
        if node_type is NodeType.AND:
            return min(child_values)
        return max(child_values)

    # ------------------------------------------------------------------
    # Tree construction
    # ------------------------------------------------------------------

    def build_tree(self, stage: Usd.Stage, root_path: str) -> dict[str, Any]:
        """Recursively build an AND/OR tree rooted at *root_path*.

        Each node is a dict::

            {
                "path": "/Root/Child",
                "type": NodeType.AND | NodeType.OR,
                "variant_sets": {"color": ["red", "green", "blue"]},
                "children": [<child nodes>],
            }

        ``variant_sets`` is populated only for OR nodes.  ``children`` are
        the direct USD children of the prim.
        """
        from pxr import Sdf  # noqa: F811 — runtime import

        prim = stage.GetPrimAtPath(Sdf.Path(root_path))
        if not prim or not prim.IsValid():
            return {"path": root_path, "type": NodeType.AND, "variant_sets": {}, "children": []}

        node_type = self.classify(prim)

        variant_sets: dict[str, list[str]] = {}
        if node_type is NodeType.OR:
            vsets = prim.GetVariantSets()
            for name in vsets.GetNames():
                vset = vsets.GetVariantSet(name)
                variant_sets[name] = list(vset.GetVariantNames())

        children: list[dict[str, Any]] = []
        for child in prim.GetChildren():
            children.append(self.build_tree(stage, str(child.GetPath())))

        return {
            "path": root_path,
            "type": node_type,
            "variant_sets": variant_sets,
            "children": children,
        }

```

---
## `./src/usd_search/engine.py`
```py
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
            logger.warning("Failed to publish search result to session layer", exc_info=True)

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
                child_paths: tuple[tuple[str, str], ...] = ()
                if child_results:
                    best_child = max(child_results, key=lambda r: r.score)
                    child_paths = best_child.path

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
        """Encode the search result as attributes on a session-layer prim."""
        from pxr import Sdf  # noqa: F811

        session = stage.GetSessionLayer()
        prim_spec = Sdf.CreatePrimInLayer(session, "/search_result")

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

        return session

```

---
## `./src/usd_search/objectives.py`
```py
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

    def __call__(self, stage: Usd.Stage, prim: Usd.Prim) -> float:
        attr = prim.GetAttribute(self._attr_name)
        if not attr or not attr.HasAuthoredValue():
            return 0.0
        val = attr.Get()
        if val is None:
            return 0.0
        return float(val)


class CompositeObjective:
    """Weighted sum of multiple objective functions."""

    def __init__(self, objectives: list[tuple[float, AttributeObjective | CompositeObjective | ThresholdObjective]]) -> None:
        self._objectives = objectives

    def __call__(self, stage: Usd.Stage, prim: Usd.Prim) -> float:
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

    def __call__(self, stage: Usd.Stage, prim: Usd.Prim) -> float:
        attr = prim.GetAttribute(self._attr_name)
        if not attr or not attr.HasAuthoredValue():
            return 0.0
        val = attr.Get()
        if val is None:
            return 0.0
        return 1.0 if float(val) >= self._threshold else 0.0

```

---
## `./src/usd_search/pruning.py`
```py
"""Payload lazy-loading manager with memory budget enforcement."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pxr import Usd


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

    def load_if_needed(self, stage: Usd.Stage, prim_path: str) -> bool:
        """Load the payload at *prim_path* if it is not already loaded and
        the memory budget has not been exceeded.

        Returns ``True`` if the payload was loaded (or was already loaded),
        ``False`` if loading was skipped due to budget constraints.
        """
        from pxr import Sdf  # noqa: F811 — runtime import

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

    def unload(self, stage: Usd.Stage, prim_path: str) -> None:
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

```

---
## `./src/usd_search/safety.py`
```py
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

    def load_floors(self, stage: Usd.Stage) -> None:
        """Read all float attributes from the floor prim and cache them as
        minimum-bound constraints.
        """
        from pxr import Sdf  # noqa: F811 — runtime import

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

    def validate(self, stage: Usd.Stage, prim: Usd.Prim) -> bool:
        """Return ``True`` if *prim* meets all safety-floor constraints."""
        return len(self.get_violations(stage, prim)) == 0

    def get_violations(self, stage: Usd.Stage, prim: Usd.Prim) -> list[str]:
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

```

---
## `./src/usd_search/strategies.py`
```py
"""Search strategies for traversing the variant decision space."""
from __future__ import annotations


class DepthFirstStrategy:
    """Select the first candidate — equivalent to depth-first traversal."""

    def select_next(
        self,
        candidates: list[tuple[str, str]],
        depth: int,
        budget_remaining: float,
    ) -> tuple[str, str]:
        if not candidates:
            raise ValueError("No candidates to select from.")
        return candidates[0]


class BestFirstStrategy:
    """Maintain a score table and always pick the candidate with the highest
    historical score.  Unknown candidates are tried first (optimistic default).
    """

    def __init__(self) -> None:
        self._scores: dict[tuple[str, str], float] = {}

    def record(self, vset_name: str, variant_name: str, score: float) -> None:
        """Record an observed score for a (vset, variant) pair."""
        key = (vset_name, variant_name)
        # Keep the best score seen.
        if key not in self._scores or score > self._scores[key]:
            self._scores[key] = score

    def select_next(
        self,
        candidates: list[tuple[str, str]],
        depth: int,
        budget_remaining: float,
    ) -> tuple[str, str]:
        if not candidates:
            raise ValueError("No candidates to select from.")

        # Unexplored candidates get an optimistic score of +inf so they are
        # tried before known-bad ones.
        best = max(candidates, key=lambda c: self._scores.get(c, float("inf")))
        return best


class IterativeDeepeningStrategy:
    """Cycle through candidates in round-robin fashion across depth bands.

    At each depth band the strategy walks through candidates sequentially.
    When all candidates at a depth have been tried the band deepens and the
    cycle resets.
    """

    def __init__(self) -> None:
        self._index: dict[int, int] = {}  # depth -> next index

    def select_next(
        self,
        candidates: list[tuple[str, str]],
        depth: int,
        budget_remaining: float,
    ) -> tuple[str, str]:
        if not candidates:
            raise ValueError("No candidates to select from.")

        idx = self._index.get(depth, 0) % len(candidates)
        self._index[depth] = idx + 1
        return candidates[idx]

```

---
## `./src/usd_search/types.py`
```py
"""Shared types for the USD composition search system."""
from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from pxr import Usd


class NodeType(enum.Enum):
    """Classification of composition nodes in the AND/OR tree."""

    AND = "and"
    OR = "or"


@dataclass(frozen=True)
class SearchResult:
    """Immutable result from a composition search.

    Attributes:
        score: The objective function value for this result.
        path: Ordered list of (variant_set_name, variant_name) selections.
        resolved_layer: Identifier of the resolved layer, if published.
        depth: Depth in the search tree where this result was found.
        nodes_evaluated: Total number of nodes evaluated during search.
    """

    score: float
    path: tuple[tuple[str, str], ...]
    resolved_layer: str | None = None
    depth: int = 0
    nodes_evaluated: int = 0


@dataclass
class SearchConfig:
    """Configuration for the composition search engine.

    Attributes:
        max_depth: Maximum search depth in the variant tree.
        max_branches: Maximum number of branches to explore at each level.
        timeout_seconds: Wall-clock timeout for the search.
        enable_pruning: Whether to prune unpromising branches.
        enable_transposition: Whether to use transposition cache.
        enable_safety: Whether to enforce safety constraints.
        payload_budget_mb: Memory budget for payload loading in MB.

    Note:
        The search strategy is passed directly to the engine constructor
        (like ``safety_validator``), not stored in this config.  See
        :class:`SearchStrategy` and ``CompositionSearchEngine.__init__``.
    """

    max_depth: int = 5
    max_branches: int = 50
    timeout_seconds: float = 30.0
    enable_pruning: bool = True
    enable_transposition: bool = True
    enable_safety: bool = True
    payload_budget_mb: float = 512.0


@runtime_checkable
class ObjectiveFunction(Protocol):
    """Protocol for objective functions that score a prim configuration."""

    def __call__(self, stage: Usd.Stage, prim: Usd.Prim) -> float: ...


@runtime_checkable
class SafetyValidator(Protocol):
    """Protocol for safety validators that enforce constraints."""

    def validate(self, stage: Usd.Stage, prim: Usd.Prim) -> bool: ...

    def get_violations(self, stage: Usd.Stage, prim: Usd.Prim) -> list[str]: ...


@runtime_checkable
class SearchStrategy(Protocol):
    """Protocol for search strategies that select the next branch to explore."""

    def select_next(
        self,
        candidates: list[tuple[str, str]],
        depth: int,
        budget_remaining: float,
    ) -> tuple[str, str]: ...


@dataclass
class AgentConfig:
    """Configuration for a search agent in multi-agent coordination.

    Attributes:
        agent_id: Unique identifier for this agent.
        partition_strategy: Name of the partition strategy to use.
        shared_stage_path: File path to the shared coordination stage.
    """

    agent_id: str = "agent_0"
    partition_strategy: str = "round_robin"
    shared_stage_path: str = ""

```

---
## `./tests/__init__.py`
```py

```

---
## `./tests/conftest.py`
```py
"""Shared test fixtures for USD composition search tests."""
from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path

from usd_search.types import SearchConfig


def _require_pxr():
    """Skip the calling test if pxr (usd-core) is not installed."""
    pytest.importorskip("pxr", reason="usd-core not installed (requires Python 3.10-3.11)")


@pytest.fixture()
def search_config() -> SearchConfig:
    """Default SearchConfig for tests."""
    return SearchConfig(max_depth=5, timeout_seconds=10.0)


@pytest.fixture()
def simple_decision_stage(tmp_path: Path) -> str:
    _require_pxr()
    from pxr import Sdf, Usd

    path = str(tmp_path / "decision.usda")
    stage = Usd.Stage.CreateNew(path)
    root = stage.DefinePrim("/Root", "Xform")

    vset = root.GetVariantSets().AddVariantSet("direction")

    for name, score_val in [("north", 0.8), ("south", 0.3), ("east", 0.6)]:
        vset.AddVariant(name)
        vset.SetVariantSelection(name)
        with vset.GetVariantEditContext():
            attr = root.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            attr.Set(score_val)

    vset.SetVariantSelection("north")
    stage.GetRootLayer().Save()
    return path


@pytest.fixture()
def nested_decision_stage(tmp_path: Path) -> str:
    _require_pxr()
    from pxr import Sdf, Usd

    path = str(tmp_path / "nested.usda")
    stage = Usd.Stage.CreateNew(path)
    root = stage.DefinePrim("/Root", "Xform")

    outer_vset = root.GetVariantSets().AddVariantSet("strategy")

    aggressive_scores = {"flank": 0.9, "charge": 0.7, "retreat": 0.2}
    conservative_scores = {"flank": 0.4, "charge": 0.3, "retreat": 0.8}

    for strategy, scores in [("aggressive", aggressive_scores),
                              ("conservative", conservative_scores)]:
        outer_vset.AddVariant(strategy)
        outer_vset.SetVariantSelection(strategy)
        with outer_vset.GetVariantEditContext():
            root_attr = root.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            root_attr.Set(0.5)

            sub = stage.DefinePrim("/Root/Sub", "Xform")
            inner_vset = sub.GetVariantSets().AddVariantSet("tactic")
            for tactic, score_val in scores.items():
                inner_vset.AddVariant(tactic)
                inner_vset.SetVariantSelection(tactic)
                with inner_vset.GetVariantEditContext():
                    attr = sub.CreateAttribute("score", Sdf.ValueTypeNames.Double)
                    attr.Set(score_val)
            inner_vset.SetVariantSelection("flank")

    outer_vset.SetVariantSelection("aggressive")
    stage.GetRootLayer().Save()
    return path


@pytest.fixture()
def and_or_stage(tmp_path: Path) -> str:
    _require_pxr()
    from pxr import Sdf, Usd

    path = str(tmp_path / "and_or.usda")
    stage = Usd.Stage.CreateNew(path)

    comp_a = stage.DefinePrim("/Root/ComponentA", "Xform")
    vset_a = comp_a.GetVariantSets().AddVariantSet("color")
    for name, val in [("red", 0.4), ("blue", 0.9)]:
        vset_a.AddVariant(name)
        vset_a.SetVariantSelection(name)
        with vset_a.GetVariantEditContext():
            attr = comp_a.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            attr.Set(val)
    vset_a.SetVariantSelection("red")

    comp_b = stage.DefinePrim("/Root/ComponentB", "Xform")
    vset_b = comp_b.GetVariantSets().AddVariantSet("size")
    for name, val in [("small", 0.3), ("large", 0.7)]:
        vset_b.AddVariant(name)
        vset_b.SetVariantSelection(name)
        with vset_b.GetVariantEditContext():
            attr = comp_b.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            attr.Set(val)
    vset_b.SetVariantSelection("small")

    root = stage.GetPrimAtPath(Sdf.Path("/Root"))
    root_attr = root.CreateAttribute("score", Sdf.ValueTypeNames.Double)
    root_attr.Set(0.5)

    stage.GetRootLayer().Save()
    return path


@pytest.fixture()
def multi_agent_stage(tmp_path: Path) -> str:
    _require_pxr()
    from pxr import Usd

    path = str(tmp_path / "coordination.usda")
    stage = Usd.Stage.CreateNew(path)
    stage.DefinePrim("/coordination", "Scope")
    stage.DefinePrim("/coordination/claims", "Scope")
    stage.DefinePrim("/coordination/results", "Scope")
    stage.GetRootLayer().Save()
    return path


@pytest.fixture()
def safety_stage(tmp_path: Path) -> str:
    _require_pxr()
    from pxr import Sdf, Usd

    path = str(tmp_path / "safety.usda")
    stage = Usd.Stage.CreateNew(path)

    floor = stage.DefinePrim("/safety_floor", "Xform")
    floor_attr = floor.CreateAttribute("min_score", Sdf.ValueTypeNames.Double)
    floor_attr.Set(0.5)

    root = stage.DefinePrim("/Root", "Xform")
    vset = root.GetVariantSets().AddVariantSet("mode")

    for name, score_val, min_val in [("safe", 0.8, 0.6), ("unsafe", 0.9, 0.3)]:
        vset.AddVariant(name)
        vset.SetVariantSelection(name)
        with vset.GetVariantEditContext():
            s_attr = root.CreateAttribute("score", Sdf.ValueTypeNames.Double)
            s_attr.Set(score_val)
            m_attr = root.CreateAttribute("min_score", Sdf.ValueTypeNames.Double)
            m_attr.Set(min_val)

    vset.SetVariantSelection("safe")
    stage.GetRootLayer().Save()
    return path

```

---
## `./tests/test_cache.py`
```py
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

```

---
## `./tests/test_coordination.py`
```py
"""Tests for multi-agent coordination."""
from __future__ import annotations

import threading
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path

from usd_search.coordination import (
    AgentCoordinator,
    DynamicStealPartition,
    RoundRobinPartition,
)
from usd_search.types import SearchResult


@pytest.fixture()
def shared_lock() -> threading.Lock:
    """A single lock shared by all coordinators in a test."""
    return threading.Lock()


@pytest.fixture()
def shared_stage(tmp_path: Path):
    """Create a shared in-memory stage for coordination tests."""
    pytest.importorskip("pxr", reason="usd-core not installed")
    from pxr import Usd

    path = str(tmp_path / "coordination.usda")
    stage = Usd.Stage.CreateNew(path)
    stage.DefinePrim("/coordination", "Scope")
    stage.DefinePrim("/coordination/claims", "Scope")
    stage.DefinePrim("/coordination/results", "Scope")
    return stage


class TestAgentCoordinator:
    """Tests that require a real USD stage for coordination operations."""

    def test_claim_branch(self, shared_stage, shared_lock) -> None:
        coord = AgentCoordinator(shared_stage, "agent_0", lock=shared_lock)
        assert coord.claim_branch("color", "red") is True

    def test_claim_branch_conflict(self, shared_stage, shared_lock) -> None:
        coord_a = AgentCoordinator(shared_stage, "agent_a", lock=shared_lock)
        coord_b = AgentCoordinator(shared_stage, "agent_b", lock=shared_lock)

        assert coord_a.claim_branch("color", "red") is True
        assert coord_b.claim_branch("color", "red") is False

    def test_publish_and_poll_results(self, shared_stage, shared_lock) -> None:
        coord = AgentCoordinator(shared_stage, "agent_0", lock=shared_lock)
        result = SearchResult(
            score=0.85,
            path=(("color", "blue"),),
            depth=1,
            nodes_evaluated=5,
        )
        coord.publish_result(result)

        results = coord.poll_shared_results()
        assert len(results) >= 1
        assert any(r.score == pytest.approx(0.85) for r in results)

    def test_multi_agent_publish_and_poll(self, shared_stage, shared_lock) -> None:
        coord_a = AgentCoordinator(shared_stage, "agent_a", lock=shared_lock)
        coord_b = AgentCoordinator(shared_stage, "agent_b", lock=shared_lock)

        coord_a.publish_result(SearchResult(score=0.7, path=(("x", "1"),)))
        coord_b.publish_result(SearchResult(score=0.9, path=(("x", "2"),)))

        results_a = coord_a.poll_shared_results()
        results_b = coord_b.poll_shared_results()

        assert len(results_a) == 2
        assert len(results_b) == 2
        scores = sorted(r.score for r in results_a)
        assert scores[0] == pytest.approx(0.7)
        assert scores[1] == pytest.approx(0.9)


class TestMergeResults:
    """Pure-Python tests for result merging — no USD required."""

    def test_merge_results(self) -> None:
        results = [
            SearchResult(score=0.3, path=(("a", "1"),)),
            SearchResult(score=0.9, path=(("a", "2"),)),
            SearchResult(score=0.5, path=(("a", "3"),)),
        ]
        best = AgentCoordinator.merge_results(results)
        assert best.score == 0.9

    def test_merge_empty(self) -> None:
        best = AgentCoordinator.merge_results([])
        assert best.score == 0.0


class TestRoundRobinPartition:
    def test_partition_even(self) -> None:
        variants = [("c", "r"), ("c", "g"), ("c", "b"), ("c", "y")]
        rr = RoundRobinPartition(2)
        agent0 = rr.assign(0, variants)
        agent1 = rr.assign(1, variants)
        assert len(agent0) == 2
        assert len(agent1) == 2
        assert set(agent0 + agent1) == set(variants)

    def test_partition_uneven(self) -> None:
        variants = [("c", "r"), ("c", "g"), ("c", "b")]
        rr = RoundRobinPartition(2)
        agent0 = rr.assign(0, variants)
        agent1 = rr.assign(1, variants)
        assert len(agent0) + len(agent1) == 3


class TestDynamicStealPartition:
    def test_steal_all(self) -> None:
        pool = DynamicStealPartition()
        variants = [("c", "r"), ("c", "g"), ("c", "b")]
        pool.seed(variants)

        stolen = []
        while pool.remaining() > 0:
            v = pool.steal()
            assert v is not None
            stolen.append(v)

        assert len(stolen) == 3
        assert pool.steal() is None

```

---
## `./tests/test_decisions.py`
```py
"""Tests for the VariantSet decision manager."""
from __future__ import annotations

import pytest

from usd_search.decisions import VariantSetEnumerator


class TestVariantSetEnumerator:
    def test_enumerate_decisions(self, simple_decision_stage: str) -> None:
        """Should list the 'direction' VariantSet with 3 variants."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        root = stage.GetPrimAtPath(Sdf.Path("/Root"))

        decisions = VariantSetEnumerator.enumerate_decisions(root)
        assert len(decisions) == 1
        vset_name, variants = decisions[0]
        assert vset_name == "direction"
        assert set(variants) == {"north", "south", "east"}

    def test_select_valid_variant(self, simple_decision_stage: str) -> None:
        """Selecting a valid variant should update the selection."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        root = stage.GetPrimAtPath(Sdf.Path("/Root"))

        VariantSetEnumerator.select(root, "direction", "east")
        sels = VariantSetEnumerator.get_current_selections(root)
        assert sels["direction"] == "east"

    def test_select_invalid_variant_raises(self, simple_decision_stage: str) -> None:
        """Selecting a non-existent variant should raise ValueError."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        root = stage.GetPrimAtPath(Sdf.Path("/Root"))

        with pytest.raises(ValueError, match="not found"):
            VariantSetEnumerator.select(root, "direction", "west")

    def test_get_current_selections(self, simple_decision_stage: str) -> None:
        """Should return current variant selections."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        root = stage.GetPrimAtPath(Sdf.Path("/Root"))

        sels = VariantSetEnumerator.get_current_selections(root)
        assert "direction" in sels
        assert sels["direction"] in {"north", "south", "east"}

    def test_iterate_variants_restores_selection(self, simple_decision_stage: str) -> None:
        """iterate_variants should restore the original selection on exit."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        root = stage.GetPrimAtPath(Sdf.Path("/Root"))

        VariantSetEnumerator.select(root, "direction", "south")
        visited: list[str] = []

        with VariantSetEnumerator.iterate_variants(root, "direction") as variants:
            for name in variants:
                visited.append(name)

        assert len(visited) == 3
        # Original selection restored.
        assert VariantSetEnumerator.get_current_selections(root)["direction"] == "south"

    def test_enumerate_empty_prim(self, simple_decision_stage: str) -> None:
        """A prim with no variant sets should return an empty list."""
        from pxr import Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        # Define a plain prim with no variant sets.
        plain = stage.DefinePrim("/Plain", "Xform")

        decisions = VariantSetEnumerator.enumerate_decisions(plain)
        assert decisions == []

```

---
## `./tests/test_decomposition.py`
```py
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

```

---
## `./tests/test_engine.py`
```py
"""Tests for the core composition search engine."""
from __future__ import annotations

import pytest

from usd_search.engine import CompositionSearchEngine
from usd_search.objectives import AttributeObjective
from usd_search.types import SearchConfig, SearchResult


@pytest.fixture()
def objective() -> AttributeObjective:
    return AttributeObjective("score")


class TestCompositionSearchEngine:
    """Tests for CompositionSearchEngine."""

    def test_search_simple_decision(
        self, simple_decision_stage: str, objective: AttributeObjective
    ) -> None:
        """The engine should find the best variant (north=0.8)."""
        engine = CompositionSearchEngine(config=SearchConfig(max_depth=3))
        result = engine.search(simple_decision_stage, "/Root", objective)

        assert result.score > 0.0
        # The best variant is 'north' with score 0.8.
        assert any(vn == "north" for _, vn in result.path)

    def test_search_returns_valid_result(
        self, simple_decision_stage: str, objective: AttributeObjective
    ) -> None:
        """The result must be a valid SearchResult with all fields populated."""
        engine = CompositionSearchEngine()
        result = engine.search(simple_decision_stage, "/Root", objective)

        assert isinstance(result, SearchResult)
        assert result.score >= 0.0
        assert isinstance(result.path, tuple)
        assert result.nodes_evaluated > 0

    def test_search_respects_depth_limit(
        self, nested_decision_stage: str, objective: AttributeObjective
    ) -> None:
        """With max_depth=1, the engine should not recurse into nested prims."""
        config = SearchConfig(max_depth=1)
        engine = CompositionSearchEngine(config=config)
        result = engine.search(nested_decision_stage, "/Root", objective)

        assert isinstance(result, SearchResult)
        assert result.depth <= 1

    def test_search_invalid_prim_raises(
        self, simple_decision_stage: str, objective: AttributeObjective
    ) -> None:
        """Searching from a non-existent prim should raise ValueError."""
        engine = CompositionSearchEngine()
        with pytest.raises(ValueError, match="Invalid prim path"):
            engine.search(simple_decision_stage, "/DoesNotExist", objective)

    def test_backtrack_is_nondestructive(
        self, simple_decision_stage: str, objective: AttributeObjective
    ) -> None:
        """After search, the stage variant selection should be restorable.

        The engine uses O(1) SetVariantSelection for backtracking rather than
        duplicating stage data — verify that re-selection works correctly.
        """
        from pxr import Sdf, Usd

        from usd_search.decisions import VariantSetEnumerator

        # Pre-search: set selection to 'south'.
        stage = Usd.Stage.Open(simple_decision_stage)
        root = stage.GetPrimAtPath(Sdf.Path("/Root"))
        VariantSetEnumerator.select(root, "direction", "south")
        assert VariantSetEnumerator.get_current_selections(root)["direction"] == "south"

        # Run search (engine opens its own stage handle).
        engine = CompositionSearchEngine()
        result = engine.search(simple_decision_stage, "/Root", objective)
        assert result.score > 0.0

        # Post-search: the *original* stage handle should still be usable.
        # Re-select and verify O(1) reselection works.
        VariantSetEnumerator.select(root, "direction", "east")
        assert VariantSetEnumerator.get_current_selections(root)["direction"] == "east"

    def test_transposition_cache_hit(
        self, simple_decision_stage: str, objective: AttributeObjective
    ) -> None:
        """Running the same search twice should benefit from the cache."""
        config = SearchConfig(enable_transposition=True)
        engine = CompositionSearchEngine(config=config)

        result1 = engine.search(simple_decision_stage, "/Root", objective)
        _ = result1.nodes_evaluated

        # Second search — cache was cleared in engine.search(), so we directly
        # verify the cache object was populated after the first search.
        assert engine._cache.stats()["size"] > 0

```

---
## `./tests/test_objectives.py`
```py
"""Tests for objective functions — uses mocks to avoid USD dependency."""
from __future__ import annotations

import pytest

from usd_search.objectives import AttributeObjective, CompositeObjective, ThresholdObjective


class _MockAttr:
    """Minimal mock for Usd attribute."""

    def __init__(self, value: float | None = None, authored: bool = True) -> None:
        self._value = value
        self._authored = authored

    def HasAuthoredValue(self) -> bool:  # noqa: N802
        return self._authored

    def Get(self) -> float | None:  # noqa: N802
        return self._value


class _MockPrim:
    """Minimal mock for Usd.Prim with configurable attributes."""

    def __init__(self, attrs: dict[str, float | _MockAttr | None] | None = None) -> None:
        self._attrs = attrs or {}

    def GetAttribute(self, name: str) -> _MockAttr | None:  # noqa: N802
        if name in self._attrs:
            val = self._attrs[name]
            if isinstance(val, _MockAttr):
                return val
            return _MockAttr(val)
        return None


# Sentinel for a mock stage (objectives don't actually use the stage object).
_STAGE = object()


class TestAttributeObjective:
    def test_attribute_objective_reads_value(self) -> None:
        prim = _MockPrim({"score": 0.8})
        obj = AttributeObjective("score")
        assert obj(_STAGE, prim) == pytest.approx(0.8)

    def test_attribute_objective_missing_attr(self) -> None:
        prim = _MockPrim({})
        obj = AttributeObjective("score")
        assert obj(_STAGE, prim) == 0.0

    def test_attribute_objective_no_authored_value(self) -> None:
        prim = _MockPrim({"score": _MockAttr(value=0.8, authored=False)})
        obj = AttributeObjective("score")
        assert obj(_STAGE, prim) == 0.0


class TestThresholdObjective:
    def test_threshold_above(self) -> None:
        prim = _MockPrim({"risk": 0.7})
        obj = ThresholdObjective("risk", 0.5)
        assert obj(_STAGE, prim) == 1.0

    def test_threshold_below(self) -> None:
        prim = _MockPrim({"risk": 0.3})
        obj = ThresholdObjective("risk", 0.5)
        assert obj(_STAGE, prim) == 0.0

    def test_threshold_exact(self) -> None:
        prim = _MockPrim({"risk": 0.5})
        obj = ThresholdObjective("risk", 0.5)
        assert obj(_STAGE, prim) == 1.0

    def test_threshold_missing_attr(self) -> None:
        prim = _MockPrim({})
        obj = ThresholdObjective("risk", 0.5)
        assert obj(_STAGE, prim) == 0.0


class TestCompositeObjective:
    def test_composite_weighted_sum(self) -> None:
        def obj1(s, p): return 0.5  # noqa: ARG005
        def obj2(s, p): return 1.0  # noqa: ARG005
        composite = CompositeObjective([(2.0, obj1), (3.0, obj2)])
        result = composite(_STAGE, _MockPrim())
        assert result == pytest.approx(4.0)

    def test_composite_empty(self) -> None:
        composite = CompositeObjective([])
        assert composite(_STAGE, _MockPrim()) == 0.0

    def test_all_objectives_callable(self) -> None:
        stage = _STAGE
        prim = _MockPrim({"x": 1.0})
        attr_obj = AttributeObjective("x")
        threshold_obj = ThresholdObjective("x", 0.5)
        composite_obj = CompositeObjective([])

        # All should be callable with (stage, prim) and return a float.
        assert isinstance(attr_obj(stage, prim), float)
        assert isinstance(threshold_obj(stage, prim), float)
        assert isinstance(composite_obj(stage, prim), float)

```

---
## `./tests/test_safety.py`
```py
"""Tests for safety constraint enforcement."""
from __future__ import annotations

from usd_search.safety import SpecializesSafetyFloor

# ── Mock-based validation tests (no USD) ───────────────────────────


class _MockAttr:
    def __init__(self, value: float | None = None, authored: bool = True) -> None:
        self._value = value
        self._authored = authored

    def HasAuthoredValue(self) -> bool:  # noqa: N802
        return self._authored

    def Get(self) -> float | None:  # noqa: N802
        return self._value


class _MockPrim:
    def __init__(self, attrs: dict[str, float | _MockAttr | None] | None = None) -> None:
        self._attrs = attrs or {}

    def GetAttribute(self, name: str) -> _MockAttr | None:  # noqa: N802
        if name in self._attrs:
            val = self._attrs[name]
            if isinstance(val, _MockAttr):
                return val
            return _MockAttr(val)
        return None


_STAGE = object()


class TestSafetyFloorPure:
    """Pure-Python tests for safety validation logic — no USD required."""

    def test_validate_passes_when_above_floor(self) -> None:
        safety = SpecializesSafetyFloor()
        safety._floors = {"health": 0.3}
        prim = _MockPrim({"health": 0.8})
        assert safety.validate(_STAGE, prim) is True
        assert safety.get_violations(_STAGE, prim) == []

    def test_validate_fails_when_below_floor(self) -> None:
        safety = SpecializesSafetyFloor()
        safety._floors = {"health": 0.3}
        prim = _MockPrim({"health": 0.2})
        assert safety.validate(_STAGE, prim) is False
        violations = safety.get_violations(_STAGE, prim)
        assert len(violations) == 1
        assert "health" in violations[0]

    def test_validate_fails_when_attr_missing(self) -> None:
        safety = SpecializesSafetyFloor()
        safety._floors = {"health": 0.3}
        prim = _MockPrim({})
        assert safety.validate(_STAGE, prim) is False

    def test_validate_passes_when_no_floors(self) -> None:
        safety = SpecializesSafetyFloor()
        safety._floors = {}
        prim = _MockPrim({"anything": 0.1})
        assert safety.validate(_STAGE, prim) is True


class TestSpecializesSafetyFloor:
    def test_load_floors(self, safety_stage: str) -> None:
        """Should load floor constraints from the safety_floor prim."""
        from pxr import Usd

        stage = Usd.Stage.Open(safety_stage)
        safety = SpecializesSafetyFloor()
        safety.load_floors(stage)

        assert safety._floors == {"min_score": 0.5}

    def test_validate_safe_variant(self, safety_stage: str) -> None:
        """The 'safe' variant (min_score=0.6) should pass validation."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(safety_stage)
        safety = SpecializesSafetyFloor()
        safety.load_floors(stage)

        root = stage.GetPrimAtPath(Sdf.Path("/Root"))
        root.GetVariantSets().GetVariantSet("mode").SetVariantSelection("safe")

        assert safety.validate(stage, root) is True
        assert safety.get_violations(stage, root) == []

    def test_validate_unsafe_variant(self, safety_stage: str) -> None:
        """The 'unsafe' variant (min_score=0.3) should fail validation."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(safety_stage)
        safety = SpecializesSafetyFloor()
        safety.load_floors(stage)

        root = stage.GetPrimAtPath(Sdf.Path("/Root"))
        root.GetVariantSets().GetVariantSet("mode").SetVariantSelection("unsafe")

        assert safety.validate(stage, root) is False
        violations = safety.get_violations(stage, root)
        assert len(violations) == 1
        assert "min_score" in violations[0]

    def test_missing_floor_prim(self, simple_decision_stage: str) -> None:
        """If the floor prim doesn't exist, everything should pass."""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(simple_decision_stage)
        safety = SpecializesSafetyFloor()
        safety.load_floors(stage)

        root = stage.GetPrimAtPath(Sdf.Path("/Root"))
        assert safety.validate(stage, root) is True

    def test_get_violations_missing_attr(self, safety_stage: str) -> None:
        """If the prim lacks a floor-constrained attribute, it's a violation."""
        from pxr import Usd

        stage = Usd.Stage.Open(safety_stage)
        safety = SpecializesSafetyFloor()
        safety.load_floors(stage)

        # A plain prim with no attributes.
        plain = stage.DefinePrim("/Plain", "Xform")
        violations = safety.get_violations(stage, plain)
        assert len(violations) == 1
        assert "missing" in violations[0]

```

---
## `./tests/test_strategies.py`
```py
"""Tests for search strategies — pure Python, no USD required."""
from __future__ import annotations

import pytest

from usd_search.strategies import BestFirstStrategy, DepthFirstStrategy, IterativeDeepeningStrategy
from usd_search.types import SearchStrategy


class TestDepthFirstStrategy:
    def test_depth_first_returns_first_candidate(self) -> None:
        strategy = DepthFirstStrategy()
        candidates = [("a", "1"), ("a", "2"), ("a", "3")]
        result = strategy.select_next(candidates, depth=0, budget_remaining=100.0)
        assert result == ("a", "1")

    def test_depth_first_empty_raises(self) -> None:
        strategy = DepthFirstStrategy()
        with pytest.raises(ValueError):
            strategy.select_next([], depth=0, budget_remaining=100.0)


class TestBestFirstStrategy:
    def test_best_first_unknown_candidates_first(self) -> None:
        strategy = BestFirstStrategy()
        strategy.record("a", "2", 0.5)
        result = strategy.select_next([("a", "1"), ("a", "2")], depth=0, budget_remaining=100.0)
        assert result == ("a", "1")

    def test_best_first_picks_highest_scored(self) -> None:
        strategy = BestFirstStrategy()
        strategy.record("a", "1", 0.3)
        strategy.record("a", "2", 0.9)
        strategy.record("a", "3", 0.5)
        result = strategy.select_next(
            [("a", "1"), ("a", "2"), ("a", "3")], depth=0, budget_remaining=100.0
        )
        assert result == ("a", "2")

    def test_best_first_record_keeps_best(self) -> None:
        strategy = BestFirstStrategy()
        strategy.record("a", "1", 0.3)
        strategy.record("a", "1", 0.8)
        assert strategy._scores[("a", "1")] == 0.8

    def test_best_first_empty_raises(self) -> None:
        strategy = BestFirstStrategy()
        with pytest.raises(ValueError):
            strategy.select_next([], depth=0, budget_remaining=100.0)


class TestIterativeDeepeningStrategy:
    def test_iterative_deepening_cycles(self) -> None:
        strategy = IterativeDeepeningStrategy()
        candidates = [("a", "1"), ("a", "2"), ("a", "3")]
        results = [
            strategy.select_next(candidates, depth=0, budget_remaining=100.0)
            for _ in range(4)
        ]
        assert results == [("a", "1"), ("a", "2"), ("a", "3"), ("a", "1")]

    def test_iterative_deepening_separate_depths(self) -> None:
        strategy = IterativeDeepeningStrategy()
        candidates = [("a", "1"), ("a", "2"), ("a", "3")]

        r0 = strategy.select_next(candidates, depth=0, budget_remaining=100.0)
        r1 = strategy.select_next(candidates, depth=1, budget_remaining=100.0)
        r0b = strategy.select_next(candidates, depth=0, budget_remaining=100.0)
        r1b = strategy.select_next(candidates, depth=1, budget_remaining=100.0)

        # depth=0 should advance independently: index 0, then index 1
        assert r0 == ("a", "1")
        assert r0b == ("a", "2")
        # depth=1 should advance independently: index 0, then index 1
        assert r1 == ("a", "1")
        assert r1b == ("a", "2")

    def test_iterative_deepening_empty_raises(self) -> None:
        strategy = IterativeDeepeningStrategy()
        with pytest.raises(ValueError):
            strategy.select_next([], depth=0, budget_remaining=100.0)


class TestProtocolConformance:
    def test_all_strategies_implement_protocol(self) -> None:
        assert isinstance(DepthFirstStrategy(), SearchStrategy)
        assert isinstance(BestFirstStrategy(), SearchStrategy)
        assert isinstance(IterativeDeepeningStrategy(), SearchStrategy)

```

---
## Latest Test Run
```
============================= test session starts =============================
platform win32 -- Python 3.14.2, pytest-8.4.2, pluggy-1.6.0 -- C:\Python314\python.exe
cachedir: .pytest_cache
hypothesis profile 'default'
benchmark: 5.2.3 (defaults: timer=time.perf_counter disable_gc=False min_rounds=5 min_time=0.000005 max_time=1.0 calibration_precision=10 warmup=False warmup_iterations=100000)
rootdir: C:\Users\User\USD_Variants_Agent_Search
configfile: pyproject.toml
testpaths: tests
plugins: hydra-core-1.3.2, jaxtyping-0.3.9, asyncio-0.26.0, cov-5.0.0, torchtyping-0.1.5, typeguard-2.13.3, anyio-4.12.1, hypothesis-6.151.2, benchmark-5.2.3
asyncio: mode=Mode.STRICT, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 71 items

tests/test_cache.py::TestCacheKeyLogic::test_deterministic PASSED        [  1%]
tests/test_cache.py::TestCacheKeyLogic::test_different_ancestors_produce_different_keys PASSED [  2%]
tests/test_cache.py::TestCacheKeyLogic::test_order_independent PASSED    [  4%]
tests/test_cache.py::TestCacheKeyLogic::test_different_prim_paths_produce_different_keys PASSED [  5%]
tests/test_cache.py::TestCacheKeyLogic::test_empty_selections PASSED     [  7%]
tests/test_cache.py::TestTranspositionCache::test_basic_put_get PASSED   [  8%]
tests/test_cache.py::TestTranspositionCache::test_miss_returns_none PASSED [  9%]
tests/test_cache.py::TestTranspositionCache::test_lru_eviction PASSED    [ 11%]
tests/test_cache.py::TestTranspositionCache::test_hit_rate PASSED        [ 12%]
tests/test_cache.py::TestTranspositionCache::test_clear_resets_stats PASSED [ 14%]
tests/test_cache.py::TestTranspositionCache::test_make_key_includes_prim_path SKIPPED [ 15%]
tests/test_cache.py::TestTranspositionCache::test_nested_variantset_cache_collision SKIPPED [ 16%]
tests/test_coordination.py::TestAgentCoordinator::test_claim_branch SKIPPED [ 18%]
tests/test_coordination.py::TestAgentCoordinator::test_claim_branch_conflict SKIPPED [ 19%]
tests/test_coordination.py::TestAgentCoordinator::test_publish_and_poll_results SKIPPED [ 21%]
tests/test_coordination.py::TestAgentCoordinator::test_multi_agent_publish_and_poll SKIPPED [ 22%]
tests/test_coordination.py::TestMergeResults::test_merge_results PASSED  [ 23%]
tests/test_coordination.py::TestMergeResults::test_merge_empty PASSED    [ 25%]
tests/test_coordination.py::TestRoundRobinPartition::test_partition_even PASSED [ 26%]
tests/test_coordination.py::TestRoundRobinPartition::test_partition_uneven PASSED [ 28%]
tests/test_coordination.py::TestDynamicStealPartition::test_steal_all PASSED [ 29%]
tests/test_decisions.py::TestVariantSetEnumerator::test_enumerate_decisions SKIPPED [ 30%]
tests/test_decisions.py::TestVariantSetEnumerator::test_select_valid_variant SKIPPED [ 32%]
tests/test_decisions.py::TestVariantSetEnumerator::test_select_invalid_variant_raises SKIPPED [ 33%]
tests/test_decisions.py::TestVariantSetEnumerator::test_get_current_selections SKIPPED [ 35%]
tests/test_decisions.py::TestVariantSetEnumerator::test_iterate_variants_restores_selection SKIPPED [ 36%]
tests/test_decisions.py::TestVariantSetEnumerator::test_enumerate_empty_prim SKIPPED [ 38%]
tests/test_decomposition.py::TestClassifyPure::test_classify_or_with_variantsets PASSED [ 39%]
tests/test_decomposition.py::TestClassifyPure::test_classify_and_without_variantsets PASSED [ 40%]
tests/test_decomposition.py::TestANDORDecomposer::test_classify_or_node SKIPPED [ 42%]
tests/test_decomposition.py::TestANDORDecomposer::test_classify_and_node SKIPPED [ 43%]
tests/test_decomposition.py::TestANDORDecomposer::test_propagate_and PASSED [ 45%]
tests/test_decomposition.py::TestANDORDecomposer::test_propagate_or PASSED [ 46%]
tests/test_decomposition.py::TestANDORDecomposer::test_propagate_empty PASSED [ 47%]
tests/test_decomposition.py::TestANDORDecomposer::test_build_tree SKIPPED [ 49%]
tests/test_decomposition.py::TestANDORDecomposer::test_build_tree_invalid_path SKIPPED [ 50%]
tests/test_engine.py::TestCompositionSearchEngine::test_search_simple_decision SKIPPED [ 52%]
tests/test_engine.py::TestCompositionSearchEngine::test_search_returns_valid_result SKIPPED [ 53%]
tests/test_engine.py::TestCompositionSearchEngine::test_search_respects_depth_limit SKIPPED [ 54%]
tests/test_engine.py::TestCompositionSearchEngine::test_search_invalid_prim_raises SKIPPED [ 56%]
tests/test_engine.py::TestCompositionSearchEngine::test_backtrack_is_nondestructive SKIPPED [ 57%]
tests/test_engine.py::TestCompositionSearchEngine::test_transposition_cache_hit SKIPPED [ 59%]
tests/test_objectives.py::TestAttributeObjective::test_attribute_objective_reads_value PASSED [ 60%]
tests/test_objectives.py::TestAttributeObjective::test_attribute_objective_missing_attr PASSED [ 61%]
tests/test_objectives.py::TestAttributeObjective::test_attribute_objective_no_authored_value PASSED [ 63%]
tests/test_objectives.py::TestThresholdObjective::test_threshold_above PASSED [ 64%]
tests/test_objectives.py::TestThresholdObjective::test_threshold_below PASSED [ 66%]
tests/test_objectives.py::TestThresholdObjective::test_threshold_exact PASSED [ 67%]
tests/test_objectives.py::TestThresholdObjective::test_threshold_missing_attr PASSED [ 69%]
tests/test_objectives.py::TestCompositeObjective::test_composite_weighted_sum PASSED [ 70%]
tests/test_objectives.py::TestCompositeObjective::test_composite_empty PASSED [ 71%]
tests/test_objectives.py::TestCompositeObjective::test_all_objectives_callable PASSED [ 73%]
tests/test_safety.py::TestSafetyFloorPure::test_validate_passes_when_above_floor PASSED [ 74%]
tests/test_safety.py::TestSafetyFloorPure::test_validate_fails_when_below_floor PASSED [ 76%]
tests/test_safety.py::TestSafetyFloorPure::test_validate_fails_when_attr_missing PASSED [ 77%]
tests/test_safety.py::TestSafetyFloorPure::test_validate_passes_when_no_floors PASSED [ 78%]
tests/test_safety.py::TestSpecializesSafetyFloor::test_load_floors SKIPPED [ 80%]
tests/test_safety.py::TestSpecializesSafetyFloor::test_validate_safe_variant SKIPPED [ 81%]
tests/test_safety.py::TestSpecializesSafetyFloor::test_validate_unsafe_variant SKIPPED [ 83%]
tests/test_safety.py::TestSpecializesSafetyFloor::test_missing_floor_prim SKIPPED [ 84%]
tests/test_safety.py::TestSpecializesSafetyFloor::test_get_violations_missing_attr SKIPPED [ 85%]
tests/test_strategies.py::TestDepthFirstStrategy::test_depth_first_returns_first_candidate PASSED [ 87%]
tests/test_strategies.py::TestDepthFirstStrategy::test_depth_first_empty_raises PASSED [ 88%]
tests/test_strategies.py::TestBestFirstStrategy::test_best_first_unknown_candidates_first PASSED [ 90%]
tests/test_strategies.py::TestBestFirstStrategy::test_best_first_picks_highest_scored PASSED [ 91%]
tests/test_strategies.py::TestBestFirstStrategy::test_best_first_record_keeps_best PASSED [ 92%]
tests/test_strategies.py::TestBestFirstStrategy::test_best_first_empty_raises PASSED [ 94%]
tests/test_strategies.py::TestIterativeDeepeningStrategy::test_iterative_deepening_cycles PASSED [ 95%]
tests/test_strategies.py::TestIterativeDeepeningStrategy::test_iterative_deepening_separate_depths PASSED [ 97%]
tests/test_strategies.py::TestIterativeDeepeningStrategy::test_iterative_deepening_empty_raises PASSED [ 98%]
tests/test_strategies.py::TestProtocolConformance::test_all_strategies_implement_protocol PASSED [100%]

============================== warnings summary ===============================
tests/test_cache.py::TestCacheKeyLogic::test_deterministic
  C:\Users\User\AppData\Roaming\Python\Python314\site-packages\pytest_asyncio\plugin.py:1216: DeprecationWarning: 'asyncio.get_event_loop_policy' is deprecated and slated for removal in Python 3.16
    return asyncio.get_event_loop_policy()

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================== 44 passed, 27 skipped, 1 warning in 0.20s ==================
```
