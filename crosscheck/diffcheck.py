"""Verify the Python functions and classes changed in a Git diff (or in given files).

For every changed public function/class that has a docstring, the docstring is the
spec: the verifier writes adversarial tests from it (never seeing the code), the
tests run against the REAL module, and disputed failures are re-checked by the
verifier(s) before being reported, so a PR comment contains real bugs, not noise.

    crosscheck diff --base origin/main          # inside a git repo
    crosscheck diff --files src/pricing.py      # no git needed
"""
from __future__ import annotations

import ast
import re
import subprocess
import textwrap
import time
from dataclasses import dataclass, field
from pathlib import Path

from .config import Config
from .orchestrator import Verification, crosscheck
from .task import Task


@dataclass
class Target:
    file: Path
    module: str
    name: str
    kind: str              # function | class
    doc: str
    signature: str
    lines: tuple[int, int]


@dataclass
class DiffReport:
    root: Path
    base: str
    targets: list[Target] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)   # (name, reason)
    results: list[tuple[Target, Verification]] = field(default_factory=list)
    seconds: float = 0.0

    @property
    def failed(self) -> list[tuple[Target, Verification]]:
        return [(t, v) for t, v in self.results if not v.verified]


# --------------------------------------------------------------------- git
def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                          check=True, encoding="utf-8").stdout


def changed_lines(root: Path, base: str) -> dict[Path, set[int]]:
    """Changed (added/modified) line numbers per .py file, base vs working tree."""
    out = _git(root, "diff", "-U0", "--no-color", base, "--", "*.py")
    result: dict[Path, set[int]] = {}
    current = None
    for line in out.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            current = None if path == "/dev/null" else root / path.removeprefix("b/")
            if current:
                result.setdefault(current, set())
        elif line.startswith("@@") and current:
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            start, count = int(m.group(1)), int(m.group(2) or 1)
            result[current].update(range(start, start + max(count, 1)))
    # untracked new files count as fully changed
    for path in _git(root, "ls-files", "--others", "--exclude-standard", "--", "*.py").split():
        p = root / path
        result[p] = set(range(1, len(p.read_text(encoding="utf-8").splitlines()) + 1))
    return result


# --------------------------------------------------------------------- targets
def module_name(root: Path, file: Path) -> str:
    rel = file.resolve().relative_to(root.resolve()).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _interface(node: ast.AST, src: str) -> str:
    """Signature-only view: the def/class lines and method signatures, no bodies."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        head = ast.get_source_segment(src, node).split(":\n", 1)[0]
        return head.strip() + ":"
    lines = [f"class {node.name}:"]
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and \
                (not item.name.startswith("_") or item.name in ("__init__", "__len__", "__contains__",
                                                                 "__iter__", "__getitem__", "__eq__")):
            sig = ast.get_source_segment(src, item).split(":\n", 1)[0].strip()
            lines.append(f"    {sig}: ...")
            d = ast.get_docstring(item)
            if d:
                lines.append(textwrap.indent(f'"""{d}"""', "        "))
    return "\n".join(lines)


def find_targets(root: Path, files: dict[Path, set[int] | None]) -> tuple[list[Target], list]:
    targets, skipped = [], []
    for file, lines in files.items():
        if not file.exists() or file.name.startswith("test_") or "/tests/" in file.as_posix():
            continue
        src = file.read_text(encoding="utf-8")
        try:
            tree = ast.parse(src)
        except SyntaxError as e:
            skipped.append((str(file), f"syntax error: {e}"))
            continue
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            span = (node.lineno, node.end_lineno or node.lineno)
            if lines is not None and not any(span[0] <= ln <= span[1] for ln in lines):
                continue
            label = f"{file.name}::{node.name}"
            if node.name.startswith("_"):
                continue
            doc = ast.get_docstring(node) or ""
            if not doc:
                skipped.append((label, "no docstring, so there is no spec to verify against"))
                continue
            targets.append(Target(file, module_name(root, file), node.name,
                                  "class" if isinstance(node, ast.ClassDef) else "function",
                                  doc, _interface(node, src), span))
    return targets, skipped


def doctest_asserts(doc: str) -> list[str]:
    """`>>> f(2)` followed by `4` becomes `assert f(2) == 4` (trusted examples)."""
    out, lines = [], doc.splitlines()
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith(">>> ") and i + 1 < len(lines):
            expected = lines[i + 1].strip()
            if expected and not expected.startswith((">>>", "Traceback", "...")):
                out.append(f"assert {s[4:]} == {expected}")
    return out


def to_task(t: Target, context: str = "") -> Task:
    desc = t.doc + (f"\n\nContext from the pull request:\n{context}" if context else "")
    return Task(id=f"{t.module}.{t.name}", title=f"{t.module}.{t.name}", description=desc,
                signature=t.signature, entry_point=t.name, examples=doctest_asserts(t.doc))


def shim(root: Path, t: Target) -> str:
    """The 'solution' the sandbox imports: the real code, straight from the repo."""
    return (f"import sys\nsys.path.insert(0, {str(root.resolve())!r})\n"
            f"from {t.module} import {t.name}\n")


# --------------------------------------------------------------------- run
def run_diff(cfg: Config, root: Path, base: str | None, files: list[str] | None,
             context: str = "", on_event=None) -> DiffReport:
    t0 = time.time()
    root = root.resolve()
    if files:
        selected = {Path(f).resolve(): None for f in files}
    else:
        selected = changed_lines(root, base or "HEAD")
    rep = DiffReport(root=root, base="files" if files else (base or "HEAD"))
    rep.targets, rep.skipped = find_targets(root, selected)
    if cfg.sandbox == "docker":
        cfg.sandbox = "subprocess"  # the repo is imported in place
    for t in rep.targets:
        if on_event:
            on_event("target", {"target": t})
        v = crosscheck(to_task(t, context), cfg, on_event=on_event,
                       initial_code=shim(root, t), repair=False)
        rep.results.append((t, v))
    rep.seconds = round(time.time() - t0, 1)
    return rep


def to_markdown(rep: DiffReport) -> str:
    ok = len(rep.results) - len(rep.failed)
    head = "✅" if not rep.failed and rep.results else ("❌" if rep.failed else "⚠️")
    L = [f"## {head} CrossCheck: {ok}/{len(rep.results)} changed units verified", "",
         "Tests were written by an independent model from each docstring (it never saw the code), "
         "then executed against the real code. Failing tests were re-checked by the verifier "
         "before being reported.", ""]
    if rep.results:
        L += ["| Unit | Verdict | Tests | Trust |", "|---|---|---|---|"]
        for t, v in rep.results:
            verdict = "✅ verified" if v.verified else ("⚠️ no tests" if not v.n_adversarial else "❌ failing")
            L.append(f"| `{t.module}.{t.name}` | {verdict} | {v.passed}/{v.total} | {v.trust_score} |")
        L.append("")
    for t, v in rep.failed:
        L += [f"### ❌ `{t.module}.{t.name}` ({t.file.name}, lines {t.lines[0]}-{t.lines[1]})", ""]
        for r in v.final_results():
            if not r.passed:
                L += [f"<details><summary><code>{r.name}</code>: {r.status}</summary>", "",
                      "```python", v.tests[r.name], "```", "```", r.message, "```", "</details>", ""]
    if rep.skipped:
        L += ["<details><summary>Skipped</summary>", ""]
        L += [f"- `{n}`: {why}" for n, why in rep.skipped]
        L += ["", "</details>", ""]
    if rep.results:
        _, v0 = rep.results[0]
        L.append(f"_Verifier: `{v0.verifier}` · {rep.seconds}s_")
    return "\n".join(L)
