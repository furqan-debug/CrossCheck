# CrossCheck

**Coding agents generate code. CrossCheck proves it works, with any model and no vendor lock-in.**

CrossCheck is a model-agnostic, multi-agent verification harness. One model writes code, a
*different* model from a *different vendor* tries to break it with adversarial tests it writes
blind, and the code runs in a sandbox. Only code that passes is stamped VERIFIED, and when the
cheap model can't get there, CrossCheck escalates to a stronger model, so you pay for the big
model only on the tasks that need it.

```
 task / docstring ─┬─► Writer (cheap model) ──────► code ─┐
                   └─► Tester(s) (other vendor) ─► tests ─┴─► Sandbox ─► all pass? ─► ✅ VERIFIED + report
                         ▲ never sees the code               │ no
                         └─ re-checks / votes on disputed    ▼
                            tests, drops its own mistakes    Repair loop (best attempt so far,
                                                             fresh rewrite when stuck)
                                                             │ still failing
                                                             ▼
                                                             Escalate failing tests to a big model
```

## Results
<!-- RESULTS -->
Writer: Llama 3.1 8B (Meta) · Tester: Gemini 3.5 Flash (Google) · escalation / big model: Claude Sonnet 5.5 (Anthropic).
Scored on **hidden tests** no agent ever saw.

| Problem set | Llama alone | + CrossCheck | + escalation | Claude alone | Big model used on |
|---|---|---|---|---|---|
| Hard (16 problems) | 31.2% | 50.0% | **87.5%** | 100% | 37.5% of tasks |
| Standard (24 of 30 run*) | 70.8% | 79.2% | **87.5%** | 100% | 20.8% of tasks |

CrossCheck never broke a passing draft (0 regressions in both sets).
\* the standard run stopped at 24 problems when the API key hit its usage limit.

![Hard benchmark](benchmark/results_hard/benchmark.png)

**Demo video:** [demo/crosscheck_demo.mp4](demo/crosscheck_demo.mp4) (3 min, captions).

## Why
| | Coding agents (OpenCode, Claude Code, Cursor) | CrossCheck |
|---|---|---|
| Role | the player | the referee |
| Who checks | same agent / same model | independent model(s), other vendors, optional voting |
| How | mostly model judgment | tests executed in a sandbox |
| Works with other tools | it *is* the tool | verifies any tool's output (`verify`, `diff`, GitHub Action) |
| Claim | write code with AI | make cheap models trustworthy, pay for big ones only when needed |

## Quick start (Windows / PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\pip install -e .
copy .env.example .env                       # paste your OPENROUTER_API_KEY into .env
.venv\Scripts\Activate.ps1
crosscheck doctor                            # checks models, API key, sandbox
crosscheck serve                             # opens the web app at http://localhost:8765
```
One OpenRouter key reaches every vendor, so the Writer, Tester(s) and escalation model can all
come from different companies with no extra setup.

## What you can do
| Command | What it does |
|---|---|
| `crosscheck serve` | Web app: live pipeline, test grid, trust gauge, code diff, PR check, benchmark charts |
| `crosscheck run tasks/lru_cache.md` | Writer generates, Tester attacks, sandbox runs, repair loop, escalation |
| `crosscheck verify tasks/rate_limiter.md --code samples/rate_limiter_buggy.py --fix` | Verify (and optionally repair) code written by any other tool |
| `crosscheck diff --base origin/main` | Verify every changed function/class in a Git diff, using its docstring as the spec |
| `crosscheck diff --files examples/shop/shop/pricing.py --comment report.md` | Same without Git; writes a ready-to-post PR comment |
| `crosscheck bench --problems benchmark/problems_hard.json` | Benchmark: alone vs + CrossCheck vs + escalation vs big model |

Every run writes `runs/<time>-<task>/` with `report.md`, `report.json`, the final `solution.py`
and a pytest-compatible `test_solution.py`.

## Pull requests: GitHub Action
`action.yml` + `.github/workflows/crosscheck.yml` run `crosscheck diff` on every pull request.
Each changed public function/class with a docstring gets independent tests executed against the
real code; failures are re-checked before reporting, and the result is posted as a PR comment
and job summary. Add `OPENROUTER_API_KEY` as a repository secret. Other repositories can use it with
`uses: <owner>/crosscheck@main`.

## Configuration: one file
`crosscheck.toml`:

| Setting | Default | Why |
|---|---|---|
| `generator` | `openrouter/meta-llama/llama-3.1-8b-instruct` | small, cheap model: the one we make trustworthy |
| `verifier` | `openrouter/google/gemini-3.5-flash` | another vendor, different blind spots. Use a list for **multi-verifier voting** |
| `escalate_to` | `openrouter/anthropic/claude-sonnet-5.5` | called only when the cheap model can't get verified |
| `big_model` | `openrouter/anthropic/claude-sonnet-5.5` | benchmark comparison bar |

Voting example: `verifier = ["openrouter/google/gemini-3.5-flash", "openrouter/openai/gpt-5-mini"]`.
Each Tester writes its own tests, and a disputed test is dropped only if the majority votes it wrong.

Other prefixes work too: `ollama/…` (local, offline, free), `gemini/…`, `openai/…`, `anthropic/…`
with direct keys, plus anything LiteLLM supports if installed.

## Writing a task
Functions and classes are both supported.
~~~markdown
# Title
Plain-English spec. Every rule you write here becomes something the Tester attacks.

## Signature            (a `def`, or a `class` with method stubs)
```python
class LRUCache:
    def get(self, key): ...
```

## Examples             (trusted tests: always run, never dropped; setup lines allowed)
```python
c = LRUCache(2)
assert c.get("x") is None
```

## Reference            (optional known-correct code; tests that fail on it are dropped)
~~~

## How trust is earned
* **Independence**: Testers see only the spec, never the code or the Writer's reasoning.
* **Evidence**: verdicts come from executing tests (Docker: no network, 256 MB, 1 CPU, 64 processes;
  or an isolated subprocess with per-test time limits when Docker isn't installed).
* **Testers can be wrong too**: a test that crashes on its own, fails a reference solution, or
  keeps failing and is voted wrong on re-check is dropped and listed in the report.
* **No snowballing**: repairs start from the best attempt so far; when patching stalls the
  Writer is asked for a fresh rewrite; nothing is VERIFIED without independent tests.
* **Trust score (0–100)** = pass rate × test depth × independence (same model 0.8, same vendor 0.9,
  other vendor 1.0). Code that still fails is capped at LOW (≤ 50); failing a task example caps it at 30.

## Benchmarks
Two hand-built problem sets, each with plain-English specs, visible examples and **hidden tests
that no agent ever sees** (used only for scoring). Every reference solution passes its hidden tests
(self-checked by the build scripts).

* `benchmark/problems.json`: 30 MBPP-style problems with edge-case traps (`build_problems.py`)
* `benchmark/problems_hard.json`: 16 harder problems: 5 stateful classes, an expression parser,
  wildcard matching, CSV parsing, money rounding, shortest path, … (`build_hard.py`)

"Alone" is the Writer's first draft inside the same run, so the comparison is paired: the only
difference is what CrossCheck did afterwards. Results and charts: `benchmark/results*/`.

## Project layout
```
crosscheck/llm.py           one complete() for every provider (built-in client or LiteLLM)
crosscheck/agents.py        Writer and Tester prompts, code/test extraction
crosscheck/sandbox.py       Docker / subprocess runner with per-test timeouts
crosscheck/orchestrator.py  generate → test → run → review → repair → escalate → best attempt
crosscheck/diffcheck.py     verify changed functions in a git diff (docstring = spec)
crosscheck/report.py        markdown + JSON verification report
crosscheck/benchmark.py     benchmark runner and chart
crosscheck/server.py        web app backend (stdlib, streaming)
crosscheck/web/index.html   web app frontend
action.yml                  GitHub Action
tasks/ samples/ examples/   demo tasks, buggy AI-written samples, example project for PR checks
```
