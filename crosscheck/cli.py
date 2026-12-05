"""Command line interface.

    crosscheck run tasks/rle.md --gen openrouter/meta-llama/llama-3.1-8b-instruct --verify openrouter/google/gemini-3.5-flash
    crosscheck verify tasks/rle.md --code my_solution.py [--fix]
    crosscheck bench --limit 10
    crosscheck doctor
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.syntax import Syntax
from rich.table import Table

from .config import load_config
from .orchestrator import crosscheck
from .report import save
from .task import load_task

console = Console()

STATUS_STYLE = {"pass": "green", "fail": "red", "error": "red", "timeout": "yellow"}


def live_printer(show_code: bool = True):
    def on_event(kind: str, d: dict):
        if kind == "start":
            src = "external code" if d["external"] else f"[cyan]{d['generator']}[/]"
            console.print(Panel.fit(f"Task:      {d['task']}\nGenerator: {src}\n"
                                    f"Verifier:  [magenta]{d['verifier']}[/]",
                                    title="CrossCheck", border_style="blue"))
        elif kind == "generating":
            console.print("[cyan]▶ Generator[/] is writing code…  "
                          "[magenta]▶ Verifier[/] is writing tests (independently)…")
        elif kind == "code" and show_code:
            console.print(Rule(f"code, round {d['round']}", style="cyan"))
            console.print(Syntax(d["code"], "python", line_numbers=True, theme="ansi_dark"))
        elif kind == "tests":
            console.print(Rule("tests", style="magenta"))
            console.print(f"  {len(d['trusted'])} trusted example(s) from the task, "
                          f"[magenta]{len(d['tests'])} adversarial test(s)[/] from the verifier")
            for name in d["tests"]:
                by = d.get("origin", {}).get(name, "")
                tag = f"  (by {by.split('/')[-1]})" if by and len(set(d["origin"].values())) > 1 else ""
                console.print(f"    · {name}{tag}", style="dim", markup=False)
        elif kind == "dropped":
            console.print(f"  [yellow]⚠ dropped {d['name']}[/]: {d['reason']}")
        elif kind == "running":
            console.print(Rule(f"sandbox run, round {d['round']} ({d['n_tests']} tests)", style="white"))
        elif kind == "result":
            run = d["run"]
            for r in run.results:
                mark = "✔" if r.passed else "✘"
                console.print(f"  [{STATUS_STYLE[r.status]}]{mark} {r.name}[/]")
                if not r.passed and r.message:
                    console.print("      " + r.message.replace("\n", "\n      "), style="dim")
            style = "green" if run.all_passed else "red"
            console.print(f"  [{style}]{run.passed}/{run.total} passed[/] [dim]({run.mode}, {run.seconds}s)[/]")
        elif kind == "reviewing":
            who = "verifier" if len(d["reviewers"]) == 1 else f"{len(d['reviewers'])} verifiers voting"
            console.print(f"  [magenta]? {who}: re-checking disputed test {d['name']}[/]")
        elif kind == "kept":
            console.print(f"  [magenta]  test upheld[/] [dim](votes keep/drop: "
                          f"{d['votes'].count(True)}/{d['votes'].count(False)})[/]")
        elif kind == "repairing":
            console.print(f"\n[cyan]↻ Repair round {d['round']}[/]: sending "
                          f"{d['failures']} failure(s) back to the generator…")
        elif kind == "escalating":
            console.print(f"\n[yellow]⇪ Escalating[/]: the small model could not get verified; handing "
                          f"{d['failures']} failing test(s) to [yellow]{d['model']}[/]…")
        elif kind == "fresh":
            console.print("  [cyan]  no progress: asking for a fresh rewrite instead of a patch[/]")
        elif kind == "warning":
            console.print(f"[yellow]warning:[/] {d['message']}")
    return on_event


def print_verdict(v, out: Path | None):
    color = "green" if v.verified else "red"
    t = Table(show_header=False, box=None)
    verdict = "VERIFIED" if v.verified else (
        "UNVERIFIED (no independent tests ran)" if not v.n_adversarial else "NOT VERIFIED")
    t.add_row("Verdict", f"[bold {color}]{verdict}[/]")
    t.add_row("Trust score", f"[bold]{v.trust_score}/100[/] ({v.grade})")
    t.add_row("Tests passed", f"{v.passed}/{v.total}")
    t.add_row("Bugs found / fixed", f"{v.bugs_found} / {v.bugs_caught}")
    t.add_row("Repair rounds", str(len(v.attempts) - 1))
    t.add_row("Independence", v.independence[1])
    if v.escalated:
        t.add_row("Escalated to", v.escalated_to)
    t.add_row("Time", f"{v.seconds}s")
    if out:
        t.add_row("Report", str(out / "report.md"))
    console.print(Panel(t, title="Verification report", border_style=color))


def _cfg(args):
    return load_config(args.config, generator=getattr(args, "gen", None),
                       verifier=getattr(args, "verify", None),
                       max_rounds=getattr(args, "rounds", None),
                       sandbox=getattr(args, "sandbox", None),
                       num_tests=getattr(args, "tests", None))


def cmd_run(args):
    cfg = _cfg(args)
    task = load_task(args.task)
    v = crosscheck(task, cfg, on_event=live_printer(not args.quiet))
    out = save(v, args.out)
    print_verdict(v, out)
    return 0 if v.verified else 1


def cmd_verify(args):
    cfg = _cfg(args)
    task = load_task(args.task)
    code = Path(args.code).read_text(encoding="utf-8")
    v = crosscheck(task, cfg, on_event=live_printer(not args.quiet),
                   initial_code=code, repair=args.fix)
    out = save(v, args.out)
    print_verdict(v, out)
    return 0 if v.verified else 1


def cmd_diff(args):
    from .diffcheck import run_diff, to_markdown
    cfg = _cfg(args)
    printer = live_printer(False)

    def on_event(kind, d):
        if kind == "target":
            t = d["target"]
            console.print(Rule(f"[bold]{t.module}.{t.name}[/] ({t.kind}, {t.file.name}:{t.lines[0]})"))
        elif kind != "start":
            printer(kind, d)

    rep = run_diff(cfg, Path(args.repo), args.base, args.files, args.context or "", on_event)
    md = to_markdown(rep)
    if args.comment:
        Path(args.comment).write_text(md, encoding="utf-8")
    console.print(Rule("summary"))
    for name, why in rep.skipped:
        console.print(f"  [yellow]skipped[/] {name}: {why}")
    for t, v in rep.results:
        style = "green" if v.verified else "red"
        console.print(f"  [{style}]{'✔' if v.verified else '✘'} {t.module}.{t.name}[/]  "
                      f"{v.passed}/{v.total} tests · trust {v.trust_score}")
    if not rep.results:
        console.print("  [yellow]No changed public functions/classes with docstrings found.[/]")
    if args.comment:
        console.print(f"PR comment written to {args.comment}")
    return 1 if rep.failed else 0


def cmd_bench(args):
    from .benchmark import run_benchmark
    cfg = _cfg(args)
    if args.big is not None:
        cfg.big_model = args.big
    if args.out is None:  # problems.json -> benchmark/results, problems_hard.json -> benchmark/results_hard
        suffix = Path(args.problems).stem.replace("problems", "")
        args.out = f"benchmark/results{suffix}"
    run_benchmark(cfg, args.problems, args.limit, args.out, console, args.ids)
    return 0


def cmd_doctor(args):
    from .llm import complete
    from .sandbox import docker_available
    cfg = _cfg(args)
    console.print(f"Docker sandbox: {'[green]available[/]' if docker_available() else '[yellow]not found → subprocess fallback[/]'}")
    for var in ("OPENROUTER_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        console.print(f"{var}: {'[green]set[/]' if os.getenv(var) else '[dim]not set[/]'}")
    for role, m in (("generator", cfg.generator), ("verifier", cfg.verifier), ("big_model", cfg.big_model)):
        if not m:
            continue
        try:
            reply = complete(m, [{"role": "user", "content": "Reply with the word OK."}],
                             max_tokens=1000, retries=0, timeout=120)
            console.print(f"{role} [cyan]{m}[/]: [green]reachable[/] ({reply.strip()[:30]!r})")
        except Exception as e:
            console.print(f"{role} [cyan]{m}[/]: [red]{e}[/]")
    return 0


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="crosscheck",
                                description="Independent, execution-based verification of AI-written code.")
    p.add_argument("--config", default="crosscheck.toml")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--gen", help="generator model, e.g. openrouter/meta-llama/llama-3.1-8b-instruct")
        sp.add_argument("--verify", help="verifier model, e.g. openrouter/google/gemini-3.5-flash")
        sp.add_argument("--rounds", type=int, help="max repair rounds")
        sp.add_argument("--tests", type=int, help="number of adversarial tests to request")
        sp.add_argument("--sandbox", choices=["auto", "docker", "subprocess"])
        sp.add_argument("--out", default="runs")
        sp.add_argument("--quiet", action="store_true", help="don't print code")

    r = sub.add_parser("run", help="generate code for a task and verify it")
    r.add_argument("task")
    common(r)
    r.set_defaults(fn=cmd_run)

    v = sub.add_parser("verify", help="verify code written by another tool")
    v.add_argument("task")
    v.add_argument("--code", required=True, help="python file to verify")
    v.add_argument("--fix", action="store_true", help="let the generator repair it")
    common(v)
    v.set_defaults(fn=cmd_verify)

    w = sub.add_parser("serve", help="open the CrossCheck web app")
    w.add_argument("--port", type=int, default=8765)
    w.add_argument("--no-browser", action="store_true")
    w.set_defaults(fn=lambda a: __import__("crosscheck.server", fromlist=["serve"]).serve(
        a.port, not a.no_browser) or 0)

    g = sub.add_parser("diff", help="verify functions/classes changed in a git diff or given files")
    g.add_argument("--repo", default=".", help="repository root")
    g.add_argument("--base", default="HEAD", help="git ref to diff against, e.g. origin/main")
    g.add_argument("--files", nargs="*", help="check these files fully instead of a git diff")
    g.add_argument("--context", help="extra spec text, e.g. the PR title and description")
    g.add_argument("--comment", help="write a markdown PR comment to this file")
    common(g)
    g.set_defaults(fn=cmd_diff)

    b = sub.add_parser("bench", help="benchmark: model alone vs model + CrossCheck vs big model")
    b.add_argument("--problems", default="benchmark/problems.json")
    b.add_argument("--limit", type=int, default=0)
    b.add_argument("--ids", nargs="*", help="only these problem ids")
    b.add_argument("--big", help="large model for the comparison bar ('' to skip)")
    common(b)
    b.set_defaults(fn=cmd_bench, out=None)

    d = sub.add_parser("doctor", help="check models, keys and sandbox")
    common(d)
    d.set_defaults(fn=cmd_doctor)

    args = p.parse_args(argv)
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
