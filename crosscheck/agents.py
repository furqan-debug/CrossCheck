"""The two agents. They never share reasoning:

Generator - writes the solution, and later repairs it from failing tests.
Verifier  - sees only the task (never the generator's code or reasoning) and
            writes adversarial tests. It may later be asked whether a disputed
            test is actually correct per the task.
"""
from __future__ import annotations

import ast
import re
import textwrap

from .llm import complete
from .sandbox import TestResult
from .task import Task

THINK_RE = re.compile(r"<think>.*?</think>", re.S)
BLOCK_RE = re.compile(r"```(?:python|py|Python)?[ \t]*\n(.*?)```", re.S)


def _clean(text: str) -> str:
    return THINK_RE.sub("", text or "")


def extract_code(text: str, must_define: str | None = None) -> str:
    """Pull the most useful python code out of a model reply."""
    text = _clean(text)
    blocks = BLOCK_RE.findall(text)
    if not blocks:  # unterminated fence or bare code
        stripped = re.sub(r"^```\w*\s*", "", text.strip())
        blocks = [stripped.rstrip("`")]
    if must_define:
        defining = [b for b in blocks
                    if re.search(rf"(?:def|class)\s+{re.escape(must_define)}\b", b)]
        if defining:
            # keep helper blocks too, as long as they parse together
            joined = "\n\n".join(blocks)
            try:
                ast.parse(joined)
                if len(defining) == 1:
                    return joined.strip()
            except SyntaxError:
                pass
            return defining[-1].strip()
    return max(blocks, key=len).strip()


def strip_tests_and_main(code: str) -> str:
    """Remove `if __name__ == '__main__'` blocks, prints and test functions."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    keep = []
    for node in tree.body:
        if isinstance(node, ast.If) and "__main__" in ast.unparse(node.test):
            continue
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            continue  # top-level calls like print(...) or main()
        if isinstance(node, ast.Assert):
            continue
        keep.append(node)
    tree.body = keep
    return ast.unparse(tree)


# --------------------------------------------------------------------- Generator
GEN_SYSTEM = """You are a careful senior Python engineer.
Write a correct, complete implementation for the task.
Rules:
- Reply with ONE ```python code block containing the full solution.
- Keep the exact function/class name, method names and parameters from the signature.
- For a class, implement every method in the interface (you may add private helpers).
- Standard library only. Include any imports and helper functions you need.
- Do not include tests, example usage, input() or print statements.
- Handle edge cases described in the task (empty inputs, boundaries, invalid values)."""


class Generator:
    def __init__(self, model: str, temperature: float = 0.2):
        self.model = model
        self.temperature = temperature

    def generate(self, task: Task) -> str:
        msgs = [{"role": "system", "content": GEN_SYSTEM},
                {"role": "user", "content": task.prompt_text()}]
        return self._ask(msgs, task)

    def repair(self, task: Task, code: str, failures: list[tuple[str, TestResult]],
               fresh: bool = False) -> str:
        report = []
        for src, res in failures[:8]:
            report.append(f"--- {res.name} ({res.status})\n{src}\nResult:\n{res.message}")
        if fresh:  # patching isn't working: rewrite from scratch, keeping the lessons
            msgs = [
                {"role": "system", "content": GEN_SYSTEM},
                {"role": "user", "content": (
                    f"{task.prompt_text()}\nPrevious implementations kept failing these "
                    "independent tests:\n\n" + "\n\n".join(report) +
                    "\n\nDo NOT patch old code. Re-read the task carefully, rule by rule, and "
                    "write a new implementation from scratch that satisfies every rule.")},
            ]
            return self._ask(msgs, task)
        msgs = [
            {"role": "system", "content": GEN_SYSTEM},
            {"role": "user", "content": (
                f"{task.prompt_text()}\nYour previous code:\n```python\n{code}\n```\n\n"
                "It was run against independent tests in a sandbox and these FAILED:\n\n"
                + "\n\n".join(report) +
                "\n\nFind the root cause and return the full corrected code. "
                "Follow the task description; it is the source of truth.")},
        ]
        return self._ask(msgs, task)

    def _ask(self, msgs, task: Task) -> str:
        reply = complete(self.model, msgs, temperature=self.temperature)
        return strip_tests_and_main(extract_code(reply, task.entry_point))


# --------------------------------------------------------------------- Verifier
VER_SYSTEM = """You are an adversarial QA engineer. Your job is to break code.
You will NOT see the implementation. From the task description alone, write
pytest test functions that a buggy implementation would likely fail.

Cover: normal cases, edge cases (empty, single element, zero, negatives,
duplicates, very large values), boundary values, and invalid input ONLY when
the task says what must happen for it.

Write at least one test for EVERY explicit requirement in the task text. Example:
if the task says "do not modify the input", pass a list, call the function, then
assert the list is unchanged.

Rules:
- Reply with ONE ```python code block of test functions named test_<something>.
- The function or class under test is already imported; use it directly. Do not import it.
- For a class, each test builds a fresh instance and checks behaviour through its methods.
- One focused behaviour per test, plain `assert` statements.
- Compute every expected value by hand, carefully. A wrong expected value is worse
  than a missing test. If unsure about a case, leave it out.
- For expected exceptions use `with pytest.raises(ValueError):`.
- For floats use `pytest.approx`. Never test behaviour the task leaves unspecified.
- No fixtures, no parametrize, no classes, no helper code outside tests."""


class Verifier:
    def __init__(self, model: str, temperature: float = 0.3):
        self.model = model
        self.temperature = temperature

    def write_tests(self, task: Task, n: int = 8) -> dict[str, str]:
        msgs = [{"role": "system", "content": VER_SYSTEM},
                {"role": "user", "content": (
                    f"{task.prompt_text()}\nWrite {n} test functions for `{task.entry_point}`.")}]
        reply = complete(self.model, msgs, temperature=self.temperature)
        return parse_tests(extract_code(reply), task.entry_point, limit=int(n * 1.5))

    def review(self, task: Task, test_src: str, result: TestResult) -> bool:
        """Ask the verifier to re-check a disputed test. True = keep the test."""
        msgs = [{"role": "system", "content": (
                    "You review unit tests for correctness against a task specification. "
                    "Be strict and honest: tests can be wrong too.")},
                {"role": "user", "content": (
                    f"{task.prompt_text()}\nThis test keeps failing:\n```python\n{test_src}\n```\n"
                    f"Sandbox result:\n{result.message}\n\n"
                    "Work out by hand what the task says the correct result is. "
                    "Is the TEST itself correct according to the task description? "
                    "End your answer with exactly one line: VERDICT: KEEP (test is correct, "
                    "the code is wrong) or VERDICT: DROP (the test's expectation is wrong "
                    "or tests unspecified behaviour).")}]
        reply = _clean(complete(self.model, msgs, temperature=0.0))
        m = re.findall(r"VERDICT:\s*(KEEP|DROP)", reply, re.I)
        return not (m and m[-1].upper() == "DROP")


def parse_tests(code: str, entry_point: str, limit: int = 12) -> dict[str, str]:
    """Split verifier output into independent, syntactically valid test functions."""
    tests: dict[str, str] = {}
    try:
        tree = ast.parse(code)
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        chunks = [ast.get_source_segment(code, n) or ast.unparse(n) for n in nodes]
    except SyntaxError:
        # salvage: split on top-level defs and keep the ones that parse
        chunks = re.split(r"\n(?=def )", "\n" + code)
    for chunk in chunks:
        chunk = textwrap.dedent(chunk).strip()
        if not chunk.startswith("def test"):
            continue
        try:
            fn = ast.parse(chunk).body[0]
        except SyntaxError:
            continue
        if not isinstance(fn, ast.FunctionDef) or fn.args.args:
            continue  # fixtures / parametrize not supported
        if entry_point not in chunk:
            continue
        name, i = fn.name, 2
        while name in tests:
            name, i = f"{fn.name}_{i}", i + 1
        if name != fn.name:
            chunk = chunk.replace(f"def {fn.name}(", f"def {name}(", 1)
        # drop decorators like @pytest.mark.parametrize that need fixtures
        tests[name] = chunk
        if len(tests) >= limit:
            break
    return tests


def example_tests(task: Task) -> dict[str, str]:
    """The task's own examples become trusted tests."""
    return {f"test_example_{i + 1}": f"def test_example_{i + 1}():\n" + textwrap.indent(a, "    ")
            for i, a in enumerate(task.examples)}
