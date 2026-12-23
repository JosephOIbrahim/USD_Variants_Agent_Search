# Full guide

[Back to the README](../README.md)

The complete reference. The README is the short version.

---

## USD Composition Search

**Use USD's composition system as structured memory for AI agents.**

AI agents need to explore possibilities. "What if I go north? What if I go north *and then* flank? What happens if I try a completely different plan?" Every decision branches into more decisions, and the agent needs to remember where it's been, backtrack instantly when a path is bad, and never violate its core safety rules — no matter what.

Most agent frameworks build this from scratch: custom trees, custom state management, custom backtracking. But Pixar already solved this problem. **USD's composition engine — built to manage complex 3D scenes — turns out to be a near-perfect substrate for agent memory and decision exploration.**

This library makes that connection explicit. It gives AI agents a structured memory scaffold where:

- **Every possible state the agent can consider** is a VariantSet selection
- **Branching decisions** are nested VariantSets — choices within choices
- **Switching between world-states is instant** — USD flips a pointer, not a copy
- **Safety invariants can never be overridden** — Specializes provides a floor that survives all composition
- **Knowledge loads on demand** — Payloads defer reasoning about irrelevant branches
- **Multiple agents share one stage** — thread-safe branch claiming. Reading each other's results doesn't work yet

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

- **Python 3.11 to 3.14** for the current `usd-core` (26.11)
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

> **Note:** Each `usd-core` release supports a set range of Python versions. Outside it, the library installs but USD-dependent features are unavailable. Pure-Python components (decomposition logic, cache, strategies, partitioning) work on any Python 3.10+.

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
all_results = coord.poll_shared_results()  # Known problem: this is always empty in v0.1.0
best = coord.merge_results(all_results)
```

### CLI

```bash
# Search a stage for the best variant selections
usd-search search --stage scene.usda --root-prim /Root --objective score --max-depth 5

# Inspect the AND/OR structure of a stage
usd-search info --stage scene.usda --root-prim /Root

# Run benchmarks (known problem: this command finds no tests, so call pytest)
pytest benchmarks/bench_backtracking.py benchmarks/bench_memory.py benchmarks/bench_determinism.py
```

---

## Examples

### Agent Demo

The `examples/` directory contains working demos that exercise the full search engine through real USD composition:

```bash
# Run the traced search demo (requires Python 3.11-3.14 + usd-core)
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

| File | What It Demonstrates |
|------|---------------------|
| `agent_demo.usda` | VariantSets as OR-nodes, nested decisions, safety floor |
| `supply_check.usda` | AND-node via Reference (all sub-tasks must resolve) |
| `east_subtree.usda` | Payload-deferred lazy evaluation |
| `multi_agent_demo.usda` | Multi-agent coordination via shared stage |
| `agent_demo.py` | Traced search through the full 7-step cycle |
| `multi_agent_demo.py` | Multi-agent coordination demo |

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

**PERF** — benchmarking:
```
You are PERF. Run benchmarks/ and verify: (1) SetVariantSelection is O(1)
across state sizes, (2) copy-revert is O(n), (3) search is deterministic.
The backtracking and resolution benchmarks MUST be measured separately.
Run: pytest benchmarks/bench_backtracking.py benchmarks/bench_memory.py benchmarks/bench_determinism.py -v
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

The [Cognitive Bridge](https://github.com/JosephOIbrahim/Cognitive-Bridge) MCP server implements LIVRPS composition arcs as a formal argumentation framework — the same composition semantics this library uses for search. Where this library provides the **search engine** (explore the decision tree, find the best path), Cognitive Bridge provides the **reasoning layer** (structure arguments, detect conflicts, resolve them via LIVRPS priority). They are two sides of the same coin: structured agent cognition built on USD composition.

**Setup in Claude Desktop** (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "cognitive-bridge": {
      "command": "/path/to/Cognitive-Bridge/.venv/bin/python",
      "args": ["-m", "cognitive_bridge.server"]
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
pytest benchmarks/bench_backtracking.py benchmarks/bench_memory.py benchmarks/bench_determinism.py -v

# Type checking
mypy --strict src/

# Linting
ruff check src/ tests/
```

### Test Coverage by Module

| Test File | Module | Tests |
| --- | --- | --- |
| `test_engine.py` | `engine.py` | 6 |
| `test_decisions.py` | `decisions.py` | 6 |
| `test_decomposition.py` | `decomposition.py` | 11 |
| `test_cache.py` | `cache.py` | 12 |
| `test_safety.py` | `safety.py` | 11 |
| `test_coordination.py` | `coordination.py` | 10 |
| `test_strategies.py` | `strategies.py` | 10 |
| `test_objectives.py` | `objectives.py` | 10 |
| **Total** |  | **76** |

### Benchmark Suite

| Benchmark | What It Proves |
|-----------|---------------|
| `bench_backtracking.py` | `SetVariantSelection` is O(1) across state sizes 100-100K |
| `bench_backtracking.py` | Resolution cost (attr read) is separate from backtrack cost |
| `bench_backtracking.py` | Copy-and-revert is O(n) — the baseline this system avoids |
| `bench_memory.py` | Payload budget enforcement works correctly |
| `bench_determinism.py` | Same inputs produce identical paths across 100 runs |

---

## Engineering Constraints

These constraints are enforced across the codebase. Violating any of them produces subtle bugs or invalidates benchmarks.

| # | Constraint | Why |
|---|-----------|-----|
| 1 | **Python 3.11 to 3.14** | The range the current `usd-core` (26.11) supports. Checked on 3.11 and 3.13 |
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
- [x] Thread-safe branch claiming between agents
- [ ] Reading shared results between agents (published, but always read back empty)
- [x] 3 search strategies
- [x] CLI tool
- [x] 76 tests (73 pass, 3 fail on shared results) + 3 benchmark suites
- [x] Agent demo with traced search through full 7-step cycle
- [ ] Cross-process multi-agent coordination (v0.2)
- [ ] MCTS strategy with UCB1 (v0.2)
- [ ] REST API via FastAPI (v0.2)
- [ ] Benchmark visualization / report generation (v0.2)

## License

See repository for license information.
