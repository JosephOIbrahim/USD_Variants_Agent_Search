<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/readme/wordmark-dark.svg">
    <img src="assets/readme/wordmark.svg" alt="USD Composition Search" width="480">
  </picture>
</p>

# Let an AI agent try its options, then pick the best.

Describe the choices in a USD file. This library tries each one, skips the unsafe ones, and returns the best path.

<br>

<a href="#01-demo"><img src="assets/readme/run-the-demo.svg" alt="Run the demo" height="64"></a>

<sub>v0.1.0 · Works with Python 3.11 to 3.14 and today's `usd-core`.</sub>

<br>

> [!WARNING]
> **From Python, safety is off unless you pass it in.** Without it, the search can return an unsafe option. [Turn it on](#03-your-own-file)

<br>

| Go to | When you want to |
|:---|:---|
| **[01 Demo](#01-demo)** | Watch an agent choose |
| **[02 How it works](#02-how-it-works)** | Understand how it searches |
| **[03 Your own file](#03-your-own-file)** | Search your own USD file |
| **[04 Limits](#04-limits)** | Know what doesn't work yet |
| **[05 Reference](#05-reference)** | Read the design |

<img src="assets/readme/section-1.svg" alt="Section 1 of 5" width="100%" height="80">

## 01 Demo

```bash
git clone https://github.com/JosephOIbrahim/USD_Variants_Agent_Search.git
cd USD_Variants_Agent_Search
pip install usd-core
pip install -e ".[dev]"
python examples/agent_demo.py
```

<br>

An agent picks a direction, then an action. One option scores 0.90 but breaks a health rule, so it is skipped.

```text
Optimal path : action=scout
Score         : 0.85
```

The demo then runs once more with safety off and prints 0.90. That is expected.

<img src="assets/readme/section-2.svg" alt="Section 2 of 5" width="100%" height="80">

## 02 How it works

```mermaid
flowchart TD
    accTitle: How the search picks a path
    accDescr: You describe choices in a USD file. The search switches to one, checks it is safe, scores it, and tries the next. You get the best path.
    A["You list<br/>the choices"] --> B["Switch<br/>to one"]
    B --> C["Safe?"]
    C --> D["Score it"]
    D --> E["Try the<br/>next"]
    E --> F["You get the<br/>best path"]
    classDef default fill:#CFCFCF,stroke:#0A0A0A,stroke-width:1.5px,color:#0A0A0A
    classDef software fill:#FF7759,stroke:#0A0A0A,stroke-width:2.5px,color:#0A0A0A
    class B,C,D,E software
    linkStyle default stroke:#808080,stroke-width:2px
```

<sub>Orange is the search. Gray is you.</sub>

<br>

**It switches instead of copying.** USD changes one setting and the scene follows. That takes about as long with 100 values as with 100,000.

<br>

| In USD | In the search |
|:---|:---|
| **Variant sets** | Choices. The best one wins |
| **References** | Parts that must all work. The weakest one sets the score |
| **Payloads** | Parts that load only when needed |
| **Specializes** | Safety limits |

<img src="assets/readme/section-3.svg" alt="Section 3 of 5" width="100%" height="80">

## 03 Your own file

**From the command line**

```bash
usd-search search --stage examples/agent_demo.usda --root-prim /agent/plan --objective score
```

`score` is the attribute to make as high as possible. The command turns safety on for you.

<br>

**From Python, with safety on**

```python
from pxr import Usd
from usd_search.engine import CompositionSearchEngine
from usd_search.objectives import AttributeObjective
from usd_search.safety import SpecializesSafetyFloor

path = "examples/agent_demo.usda"
safety = SpecializesSafetyFloor(floor_prim_path="/safety_floor")
safety.load_floors(Usd.Stage.Open(path))

engine = CompositionSearchEngine(safety_validator=safety)
result = engine.search(path, "/agent/plan", AttributeObjective("score"))
print(result.score, result.path)
```

<br>

**Keep the safety lines.** Without them, the same search picks the unsafe 0.90 option.

<img src="assets/readme/section-4.svg" alt="Section 4 of 5" width="100%" height="80">

## 04 Limits

| Limit | What happens |
|:---|:---|
| **Sharing results** | `poll_shared_results()` always returns an empty list. Three tests fail because of it |
| **It stops at 50** | It tries up to 50 choices at each step, 5 steps deep. Change `max_branches` and `max_depth` in `SearchConfig` |
| **One process only** | Agents run as threads. Separate programs can't share a search |
| **`usd-search benchmark`** | It finds no tests. Run `pytest benchmarks/bench_backtracking.py` instead |

<br>

**[Report a problem](https://github.com/JosephOIbrahim/USD_Variants_Agent_Search/issues)**

<img src="assets/readme/section-5.svg" alt="Section 5 of 5" width="100%" height="80">

## 05 Reference

| Page | What it holds |
|:---|:---|
| **[Full guide](docs/guide.md)** | The ideas, modules, tests and prompts for Claude |
| **[Examples](examples/)** | Small USD files you can read and run |
| **[Project rules](CLAUDE.md)** | Limits that keep the search correct |

<br>

### License

**There is no license file, so default copyright applies.**
