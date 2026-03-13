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
