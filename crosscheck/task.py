"""A coding task, read from a small markdown file.

    # Title
    What the function must do, in plain words.

    ## Signature
    ```python
    def name(arg: type) -> type:
    ```

    ## Examples            (trusted: always run, never dropped)
    ```python
    assert name(1) == 2
    ```

    ## Reference           (optional known-correct code, used to drop bad tests)
    ```python
    ...
    ```
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

CODE_RE = re.compile(r"```(?:python|py)?[ \t]*\n(.*?)```", re.S)


@dataclass
class Task:
    title: str
    description: str
    signature: str
    entry_point: str
    examples: list[str] = field(default_factory=list)   # assert lines
    reference: str = ""
    hidden_tests: list[str] = field(default_factory=list)  # benchmark only, never shown to agents
    id: str = ""

    def prompt_text(self) -> str:
        ex = "\n".join(self.examples) or "(none)"
        kind = "Class interface" if is_class_task(self.signature) else "Signature"
        return (f"Task: {self.title}\n\n{self.description}\n\n"
                f"{kind}:\n{self.signature}\n\nExamples:\n{ex}\n")


def _code(block: str) -> str:
    m = CODE_RE.search(block)
    return (m.group(1) if m else block).strip()


def _asserts(code: str) -> list[str]:
    """Split an Examples block into trusted tests.

    Plain asserts become one test each. If the block also has setup lines
    (e.g. `c = LRUCache(2)`), each test is the script up to and including its
    assert, so stateful examples keep their context.
    """
    lines = [ln for ln in code.splitlines() if ln.strip()]
    starts = [i for i, ln in enumerate(lines) if ln.startswith("assert")]
    if not starts:
        return []
    # an assert may continue on the following indented/bracketed lines
    ends = starts[1:] + [len(lines)]
    has_setup = any(not ln.startswith(("assert", " ", "\t", ")", "]", "}")) for ln in lines)
    if not has_setup:
        return ["\n".join(lines[s:e]) for s, e in zip(starts, ends)]
    # stateful: test i replays the whole script up to its assert (earlier asserts
    # may have side effects, e.g. a get() that refreshes recency)
    return ["\n".join(lines[:e]) for e in ends]


def entry_point_of(signature: str) -> str:
    """The first top-level `class Name` or `def name(` in the signature."""
    m = re.search(r"^(?:class|def)\s+(\w+)", signature, re.M)
    if not m:
        raise ValueError("Signature must contain a `def name(...)` or `class Name` line")
    return m.group(1)


def is_class_task(signature: str) -> bool:
    return bool(re.search(r"^class\s+\w+", signature, re.M))


def load_task(path: str | Path) -> Task:
    text = Path(path).read_text(encoding="utf-8")
    title_m = re.search(r"^#\s+(.+)$", text, re.M)
    title = title_m.group(1).strip() if title_m else Path(path).stem
    parts = re.split(r"^##\s+", text, flags=re.M)
    head = parts[0]
    desc = head[title_m.end():].strip() if title_m else head.strip()
    sections = {}
    for p in parts[1:]:
        name, _, body = p.partition("\n")
        sections[name.strip().lower()] = body
    signature = _code(sections.get("signature", ""))
    if not signature:
        raise ValueError(f"{path}: missing '## Signature' section")
    return Task(
        id=Path(path).stem,
        title=title,
        description=desc,
        signature=signature,
        entry_point=entry_point_of(signature),
        examples=_asserts(_code(sections.get("examples", ""))),
        reference=_code(sections["reference"]) if "reference" in sections else "",
    )
