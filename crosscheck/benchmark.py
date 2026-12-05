"""Benchmark: does CrossCheck make a small model more trustworthy?

For each problem we measure, on HIDDEN tests that no agent ever sees:
  1. small model alone        - the generator's first draft (round 0)
  2. small model + CrossCheck - the code CrossCheck finally accepts
  3. big model alone          - one draft from a large model (optional)

Bars 1 and 2 come from the same run, so the comparison is paired: the only
difference is what CrossCheck did after the first draft.
Results are saved after every problem, so an interrupted run resumes.
"""
from __future__ import annotations

import json
import textwrap
import time
from pathlib import Path

from .agents import Generator
from .config import Config
from .orchestrator import crosscheck
from .sandbox import run_tests
from .task import Task, entry_point_of


def load_problems(path: str) -> list[Task]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Task(id=p["id"], title=p["title"], description=p["description"],
                 signature=p["signature"], entry_point=entry_point_of(p["signature"]),
                 examples=p["examples"], reference="",  # never given to the agents
                 hidden_tests=p["examples"] + p["hidden_tests"]) for p in data]


def hidden_score(code: str, task: Task, cfg: Config) -> dict:
    tests = {f"test_hidden_{i}": f"def test_hidden_{i}():\n" + textwrap.indent(t, "    ")
             for i, t in enumerate(task.hidden_tests)}
    r = run_tests(code, tests, cfg.sandbox, cfg.timeout, cfg.memory_mb)
    return {"passed": r.passed, "total": len(tests), "solved": r.all_passed}


def _key(cfg: Config) -> str:
    return f"{cfg.generator}|{cfg.verifier}|{cfg.max_rounds}|{cfg.num_tests}|{cfg.escalate_to}"


def run_benchmark(cfg: Config, problems_path: str, limit: int, out_dir: str, console,
                  ids: list[str] | None = None) -> dict:
    tasks = load_problems(problems_path)
    if ids:
        tasks = [t for t in tasks if t.id in ids]
    if limit:
        tasks = tasks[:limit]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    res_path = out / "results.json"
    saved = json.loads(res_path.read_text(encoding="utf-8")) if res_path.exists() else {}
    if saved.get("key") != _key(cfg):
        saved = {"key": _key(cfg), "generator": cfg.generator, "verifier": cfg.verifier,
                 "big_model": cfg.big_model, "problems": {}}
    saved["big_model"] = cfg.big_model or saved.get("big_model", "")
    probs = saved["problems"]

    def persist():
        res_path.write_text(json.dumps(saved, indent=2), encoding="utf-8")

    big = Generator(cfg.big_model, cfg.temperature) if cfg.big_model else None
    console.print(f"[bold]Benchmark[/]: {len(tasks)} problems · generator [cyan]{cfg.generator}[/] · "
                  f"verifier [magenta]{cfg.verifier}[/] · big [yellow]{cfg.big_model or '-'}[/]")
    for i, task in enumerate(tasks, 1):
        rec = probs.setdefault(task.id, {})
        label = f"[{i}/{len(tasks)}] {task.id}"
        if "crosscheck" not in rec:
            t0 = time.time()
            try:
                v = crosscheck(task, cfg)
                rec["alone"] = hidden_score(v.attempts[0].code, task, cfg)
                own = v.best_without_escalation  # what the small model achieved by itself
                rec["crosscheck"] = hidden_score(own.code, task, cfg)
                if cfg.escalate_to:
                    rec["escalated"] = hidden_score(v.best.code, task, cfg) if v.escalated else rec["crosscheck"]
                    rec["used_big"] = v.escalated
                rec["verified"] = v.verified
                rec["trust"] = v.trust_score
                rec["rounds"] = len(v.attempts) - 1
                rec["dropped_tests"] = len(v.dropped)
                rec["seconds"] = round(time.time() - t0, 1)
            except Exception as e:
                console.print(f"{label}: [red]error[/] {e}")
                probs.pop(task.id, None)
                continue
            persist()
        if big and "big" not in rec:
            try:
                rec["big"] = hidden_score(big.generate(task), task, cfg)
            except Exception as e:
                console.print(f"{label}: [red]big model error[/] {e}")
            persist()
        mark = lambda k: ("[green]✔[/]" if rec[k]["solved"] else "[red]✘[/]") if k in rec else "·"
        esc = f"escalated {mark('escalated')}  " if rec.get("used_big") else ""
        console.print(f"{label:32} alone {mark('alone')}  crosscheck {mark('crosscheck')}  {esc}"
                      f"big {mark('big')}  [dim]trust={rec.get('trust')} rounds={rec.get('rounds')} "
                      f"{rec.get('seconds')}s[/]")

    summary = summarize(saved, [t.id for t in tasks])
    saved["summary"] = summary
    persist()
    chart = make_chart(summary, out / "benchmark.png")
    console.print_json(json.dumps(summary))
    console.print(f"Chart: {chart}")
    return summary


def summarize(saved: dict, ids: list[str]) -> dict:
    probs = {k: v for k, v in saved["problems"].items() if k in ids and "crosscheck" in v}
    n = len(probs)

    def rate(key):
        rows = [p[key] for p in probs.values() if key in p]
        return round(100 * sum(r["solved"] for r in rows) / len(rows), 1) if rows else None

    # how trustworthy is the VERIFIED stamp? (precision of the verdict)
    final = lambda p: p.get("escalated", p["crosscheck"])  # noqa: E731
    stamped = [p for p in probs.values() if p.get("verified")]
    precision = round(100 * sum(final(p)["solved"] for p in stamped) / len(stamped), 1) \
        if stamped else None
    # of the problems whose final code is WRONG, how many did CrossCheck refuse to verify?
    wrong = [p for p in probs.values() if not final(p)["solved"]]
    flagged = round(100 * sum(not p.get("verified") for p in wrong) / len(wrong), 1) if wrong else None
    has_esc = any("escalated" in p for p in probs.values())
    return {"problems": n, "generator": saved["generator"], "verifier": saved["verifier"],
            "big_model": saved.get("big_model", ""),
            "pass_rate_alone": rate("alone"), "pass_rate_crosscheck": rate("crosscheck"),
            "pass_rate_big": rate("big"),
            "fixed_by_crosscheck": sum(1 for p in probs.values()
                                       if not p["alone"]["solved"] and p["crosscheck"]["solved"]),
            "broken_by_crosscheck": sum(1 for p in probs.values()
                                        if p["alone"]["solved"] and not p["crosscheck"]["solved"]),
            "verified_stamps": len(stamped), "verified_stamp_precision": precision,
            "wrong_code_flagged": flagged,
            "pass_rate_escalated": rate("escalated") if has_esc else None,
            "escalation_rate": round(100 * sum(bool(p.get("used_big")) for p in probs.values()) / n, 1)
            if has_esc and n else None}


def short_name(model: str) -> str:
    """openrouter/meta-llama/llama-3.1-8b-instruct -> llama-3.1-8b"""
    name = model.split("/")[-1]
    for junk in ("-instruct", "-preview", ":free"):
        name = name.replace(junk, "")
    return name


def make_chart(summary: dict, path: Path) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
    BLUE, NEUTRAL = "#257de0", "#9c9c9c"
    gen = short_name(summary["generator"])
    bars = [(f"{gen}\nalone", summary["pass_rate_alone"], NEUTRAL),
            (f"{gen}\n+ CrossCheck", summary["pass_rate_crosscheck"], BLUE)]
    if summary.get("pass_rate_escalated") is not None:
        bars.append((f"+ escalation\n(big model on {summary['escalation_rate']:.0f}%)",
                     summary["pass_rate_escalated"], "#1757ac"))
    if summary.get("pass_rate_big") is not None:
        bars.append((f"{short_name(summary['big_model'])}\nalone (large model)",
                     summary["pass_rate_big"], NEUTRAL))

    fig, ax = plt.subplots(figsize=(7.2, 4.6), dpi=200)
    fig.patch.set_facecolor("white")
    xs = range(len(bars))
    vals = [b[1] or 0 for b in bars]
    ax.bar(xs, vals, width=0.5, color=[b[2] for b in bars], linewidth=0)
    for x, val in zip(xs, vals):
        ax.text(x, val + 2, f"{val:.0f}%", ha="center", va="bottom", fontsize=15,
                fontweight="bold", color=INK)
    ax.set_xticks(list(xs), [b[0] for b in bars], fontsize=10, color=INK)
    ax.set_ylim(0, 110)
    ax.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"], fontsize=9, color=INK2)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#cccccc")
    ax.tick_params(length=0)
    fig.text(0.04, 0.95, "Problems solved, scored on hidden tests", fontsize=14,
             fontweight="bold", color=INK, ha="left")
    fig.text(0.04, 0.905, f"{summary['problems']} coding problems · verifier: "
             f"{short_name(summary['verifier'])} · neither agent ever saw the scoring tests",
             fontsize=9, color=INK2, ha="left")
    fig.subplots_adjust(top=0.84, bottom=0.16, left=0.1, right=0.97)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    return path
