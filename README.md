# USD Composition Search

**Automatically find the best combination of variants in any USD scene.**

You already use VariantSets to organize choices in your scenes — material options, character rigs, lighting setups, LOD levels, simulation parameters. But as your scene grows, the number of possible combinations explodes. Five VariantSets with ten options each means 100,000 configurations. No one is clicking through all of those.

This library treats your USD scene as what it already is — **a decision tree** — and searches it. You tell it what "best" means (highest quality? lowest render time? best physics score?), set your constraints (never drop below this safety threshold), and the engine explores your variant space automatically, returning the optimal combination it can find within your time and memory budget.

### What would I use this for?

- **Look-dev**: You have 12 material variants across 8 assets in a set. Which combination maximizes the art-direction score while keeping texture memory under budget?
- **Game AI**: A character has 3 possible actions, each with 4 tactics. Which action/tactic chain produces the highest expected reward without violating safety constraints?
- **Pipeline optimization**: Your render farm has VariantSets for quality, resolution, and denoiser. Find the cheapest configuration that stays above the quality floor.
- **Robotics / simulation**: A USD-based digital twin encodes possible states as variants. Search the state space for optimal plans.
- **Any "which combination is best?" problem** that lives in a USD stage.

### Why USD is secretly a search engine

The magic is that **USD already solved the hard part.** When you call `SetVariantSelection`, USD doesn't copy your scene — it flips a pointer. Your entire scene reconfigures *instantly*, regardless of how many properties exist. A scene with 100 properties and a scene with 100,000 properties switch variants at the same speed.

Traditional search has to copy the whole state, change it, evaluate it, then throw the copy away — and that gets slower as your scene gets bigger. USD doesn't have that problem:

```
Traditional search:  copy state -> modify -> evaluate -> throw away copy     (slow for big scenes)
USD-native search:   flip variant pointer -> resolve -> flip again            (same speed, any scene size)
```

This library rides that capability. It turns the composition engine you already use every day into a proper search algorithm — no copies, no export, no flattening.

### How it maps to what you already know

| You already know this as... | The search engine sees it as... |
|---|---|
| **VariantSets** — pick a material, pick a rig | A choice point: try each option, keep the best |
| **Nested VariantSets** — pick an action, *then* a tactic | A chain of decisions: choices inside choices |
| **References** — assemble a set from multiple assets | A requirement: all the pieces must work together |
| **Payloads** — load heavy data on demand | Lazy evaluation: don't load what you haven't chosen yet |
| **Specializes** — fallback defaults that always apply | Safety floor: these values can never be violated |

---

## Architecture

> The sections below are for engineers and TDs who want to understand the internals. If you just want to use the library, skip to [Quick Start](#quick-start).

### Formal mapping: USD arcs as search primitives

| USD Arc | Search Role | Semantics |
|---------|-------------|-----------|
| **VariantSets** | OR-nodes | Agent chooses among discrete actions. Value = max(children). |
| **Nested VariantSets** | AND-OR trees | Sequential decisions with contingent plans. |
| **References** | AND-nodes | Delegate to sub-stages. All must resolve. Value = min(children). |
| **Payloads** | Lazy evaluation | Don't load subtree until parent branch is selected. |
| **Inherits** | Transposition table | Shared substates resolved once, cached. |
| **Specializes** | Safety floor | Lowest-priority defaults that survive all overrides. |

### The 7-Step Search Cycle

For every node in the decision tree, the engine runs this cycle:

```
1. LOAD PAYLOADS  — Budget-aware lazy loading of deferred subtrees
2. CLASSIFY       — AND-node (References) or OR-node (VariantSets)
3. CHECK CACHE    — Transposition lookup keyed on full ancestor variant state
4. ENUMERATE      — List available variant selections at this decision point
5. EVALUATE       — Score the resolved configuration via objective function
6. SAFETY CHECK   — Validate against Specializes-based safety floors
7. RECURSE/BACK   — Descend into children or reselect variant (O(1) backtrack)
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

## Using with Claude Code

This project is designed for AI agent orchestration. Claude Code can drive the full build, test, and iteration cycle.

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

Claude Desktop can interact with this project through MCP (Model Context Protocol) servers. Two MCP servers are particularly relevant:

### 1. Cognitive Bridge MCP Server

The [Cognitive Bridge](https://github.com/cognitive-bridge) MCP server implements LIVRPS composition arcs as a formal argumentation framework — the same composition semantics this library uses for search. It provides a complementary reasoning layer.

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
1. "Create a cognitive-bridge project for my robot planning problem.
    The robot has 3 actions (move, grab, wait) each with 2 sub-tactics.
    Model this as nested VariantSets with scores."

2. "Export the project as USDA files."

3. "Now analyze the USDA: which action/tactic combination maximizes score
    while respecting the safety floor of 0.5 on the risk attribute?"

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

| Test File | Module | Tests | Requires USD |
|-----------|--------|-------|-------------|
| `test_engine.py` | `engine.py` | 6 | Yes |
| `test_decisions.py` | `decisions.py` | 6 | Yes |
| `test_decomposition.py` | `decomposition.py` | 7 | Partially (3 pure-Python) |
| `test_cache.py` | `cache.py` | 7 | Partially (5 pure-Python) |
| `test_safety.py` | `safety.py` | 5 | Yes |
| `test_coordination.py` | `coordination.py` | 8 | Yes |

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
- [x] 31 tests + 3 benchmark suites
- [ ] Cross-process multi-agent coordination (v0.2)
- [ ] MCTS strategy with UCB1 (v0.2)
- [ ] REST API via FastAPI (v0.2)
- [ ] Benchmark visualization / report generation (v0.2)

## License

See repository for license information.
