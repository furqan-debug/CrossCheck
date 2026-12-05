"""The orchestrator: generate -> independent tests -> sandbox -> repair loop -> verdict."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

from .agents import Generator, Verifier, example_tests
from .config import Config
from .llm import vendor_of
from .sandbox import RunResult, run_tests
from .task import Task

Event = Callable[[str, dict], None]


@dataclass
class Attempt:
    round: int
    code: str
    run: RunResult
    note: str = ""


@dataclass
class Verification:
    task: Task
    generator: str
    verifier: str
    tests: dict[str, str] = field(default_factory=dict)        # final valid tests
    trusted: set[str] = field(default_factory=set)              # from task examples
    dropped: dict[str, str] = field(default_factory=dict)       # name -> reason
    dropped_src: dict[str, str] = field(default_factory=dict)
    attempts: list[Attempt] = field(default_factory=list)
    origin: dict[str, str] = field(default_factory=dict)        # test -> verifier model
    votes: dict[str, list[bool]] = field(default_factory=dict)  # review votes (True = keep)
    escalated_to: str = ""                                      # big model used, if any

    @property
    def escalated(self) -> bool:
        return bool(self.escalated_to)

    @property
    def best_without_escalation(self) -> "Attempt | None":
        own = [a for a in self.attempts if a.note != "escalated"]
        return max(own, key=lambda a: (_score(a, self.tests, self.trusted), a.round)) if own else None
    best: Attempt | None = None
    seconds: float = 0.0
    sandbox_mode: str = ""

    # ------------------------------------------------------------ results
    def final_results(self):
        if not self.best:
            return []
        by = self.best.run.by_name()
        return [by[n] for n in self.tests if n in by]

    @property
    def passed(self) -> int:
        return sum(r.passed for r in self.final_results())

    @property
    def total(self) -> int:
        return len(self.final_results())

    @property
    def n_adversarial(self) -> int:
        return len([t for t in self.tests if t not in self.trusted])

    @property
    def verified(self) -> bool:
        """Only an independent verifier can verify: examples alone are not enough."""
        return self.n_adversarial > 0 and self.total > 0 and self.passed == self.total

    @property
    def bugs_caught(self) -> int:
        """Tests that failed on the first draft and pass on the accepted code."""
        if not self.best or not self.attempts:
            return 0
        final = {r.name for r in self.final_results() if r.passed}
        first = {r.name for r in self.attempts[0].run.results
                 if not r.passed and r.name in self.tests}
        return len(first & final)

    @property
    def bugs_found(self) -> int:
        """Tests the first draft failed (valid tests only)."""
        return len({r.name for r in self.attempts[0].run.results
                    if not r.passed and r.name in self.tests}) if self.attempts else 0

    @property
    def independence(self) -> tuple[float, str]:
        vers = [m.strip() for m in self.verifier.split(",") if m.strip()]
        outside = [m for m in vers if vendor_of(m) != vendor_of(self.generator)]
        if outside:
            n_vendors = len({vendor_of(m) for m in vers} | {vendor_of(self.generator)})
            label = "different vendors (strongest)" if len(vers) == 1 else                 f"{len(vers)} verifiers, {n_vendors} vendors in total (strongest)"
            return 1.0, label
        if all(m == self.generator for m in vers):
            return 0.8, "same model (weakest: shared blind spots)"
        return 0.9, "different model, same vendor"

    @property
    def trust_score(self) -> int:
        if not self.total:
            return 0
        ratio = self.passed / self.total
        depth = min(1.0, self.n_adversarial / 6)
        score = 100 * ratio * (0.6 + 0.4 * depth) * self.independence[0]
        if not self.n_adversarial:
            score = min(score, 25)  # nobody independent checked it
        by = {r.name: r for r in self.final_results()}
        if any(not by[t].passed for t in self.trusted if t in by):
            score = min(score, 30)  # failing the task's own examples is disqualifying
        if not self.verified:
            score = min(score, 50)  # known-failing code is never more than LOW trust
        return round(score)

    @property
    def grade(self) -> str:
        s = self.trust_score
        return "HIGH" if s >= 85 else "MEDIUM" if s >= 60 else "LOW"


def _tag(model: str) -> str:
    """openrouter/google/gemini-3.5-flash -> gemini"""
    name = model.split("/")[-1].lower()
    return "".join(ch for ch in name.split("-")[0] if ch.isalnum()) or "v"


def _score(attempt: Attempt, tests: dict[str, str], trusted: set[str]) -> tuple[int, int]:
    by = attempt.run.by_name()
    t = sum(1 for n in trusted if n in by and by[n].passed)
    a = sum(1 for n in tests if n not in trusted and n in by and by[n].passed)
    return t, a


def crosscheck(task: Task, cfg: Config, on_event: Event | None = None,
               initial_code: str | None = None, repair: bool = True) -> Verification:
    """Run the full CrossCheck pipeline on one task.

    initial_code: verify code written elsewhere (Claude Code, Cursor, ...) instead
                  of generating it. With repair=False only a verdict is produced.
    """
    emit = on_event or (lambda kind, data: None)
    t0 = time.time()
    gen = Generator(cfg.generator, cfg.temperature)
    vers = [Verifier(m, min(0.7, cfg.temperature + 0.1)) for m in cfg.verifiers]
    v = Verification(task=task, generator=cfg.generator, verifier=", ".join(cfg.verifiers))

    def sandbox(code: str, tests: dict[str, str]) -> RunResult:
        r = run_tests(code, tests, cfg.sandbox, cfg.timeout, cfg.memory_mb)
        v.sandbox_mode = r.mode
        return r

    # 1. generation and test writing run in parallel - and never see each other
    emit("start", {"generator": cfg.generator, "verifier": v.verifier,
                   "verifiers": cfg.verifiers, "external": initial_code is not None,
                   "task": task.title})
    per_verifier = max(3, round(cfg.num_tests / len(vers))) if len(vers) > 1 else cfg.num_tests
    with ThreadPoolExecutor(1 + len(vers)) as pool:
        futures = [(ver, pool.submit(ver.write_tests, task, per_verifier)) for ver in vers]
        emit("writing_tests", {"verifiers": cfg.verifiers})
        if initial_code is None:
            emit("generating", {"round": 0})
            code = gen.generate(task)
        else:
            code = initial_code
        emit("code", {"round": 0, "code": code})
        adv: dict[str, str] = {}
        for ver, fut in futures:
            try:
                got = fut.result()
            except Exception as e:  # one verifier down: continue with the others
                emit("warning", {"message": f"verifier {ver.model} failed: {e}"})
                continue
            for name, src in got.items():
                if len(vers) > 1:  # tag tests with their author so voting is traceable
                    tag = _tag(ver.model)
                    new = name.replace("test_", f"test_{tag}_", 1)
                    src = src.replace(f"def {name}(", f"def {new}(", 1)
                    name = new
                if name not in adv:
                    adv[name] = src
                    v.origin[name] = ver.model

    trusted = example_tests(task)
    v.trusted = set(trusted)
    tests = {**trusted, **{k: s for k, s in adv.items() if k not in trusted}}
    emit("tests", {"tests": adv, "trusted": trusted, "origin": v.origin})

    def drop(name: str, reason: str):
        if name in tests and name not in v.trusted:
            v.dropped_src[name] = tests.pop(name)
            v.dropped[name] = reason
            emit("dropped", {"name": name, "reason": reason})

    # 2. sanity-check the tests themselves against a known-correct reference
    if task.reference and adv:
        ref = sandbox(task.reference, tests)
        for r in ref.results:
            if not r.passed:
                drop(r.name, "fails on the known-correct reference solution")

    # 3. run / repair loop
    prev_failed: set[str] = set()
    for rnd in range(cfg.max_rounds + 1):
        emit("running", {"round": rnd, "n_tests": len(tests)})
        run = sandbox(code, tests)
        for r in run.results:
            if r.broken_test:
                drop(r.name, f"test is broken ({r.etype} inside the test)")
        run.results = [r for r in run.results if r.name in tests]
        attempt = Attempt(rnd, code, run)
        v.attempts.append(attempt)
        emit("result", {"round": rnd, "run": run})
        failed = {r.name for r in run.results if not r.passed}

        # disputed tests: failing twice in a row -> ask the verifier to re-check
        # (check-only runs have no second round, so they review failures straight away)
        disputed = failed if not repair else failed & prev_failed
        if (rnd > 0 or not repair) and not run.import_error:
            for name in sorted(disputed - v.trusted - set(v.votes)):
                emit("reviewing", {"name": name, "reviewers": cfg.verifiers})
                votes = []
                for ver in vers:  # every verifier votes; majority to drop, ties keep
                    try:
                        votes.append(ver.review(task, tests[name], run.by_name()[name]))
                    except Exception:
                        pass
                v.votes[name] = votes
                drops = votes.count(False)
                if votes and drops > len(votes) / 2:
                    who = "verifier withdrew it" if len(votes) == 1 else                         f"{drops}/{len(votes)} verifiers voted it wrong"
                    drop(name, f"{who} on review (expectation was wrong)")
                else:
                    emit("kept", {"name": name, "votes": votes})
            run.results = [r for r in run.results if r.name in tests]
            failed &= set(tests)

        if not failed or not repair or rnd == cfg.max_rounds:
            break
        prev_failed = failed
        emit("repairing", {"round": rnd + 1, "failures": len(failed)})
        # repair from the best attempt so far, so a bad repair can't snowball
        base = max(v.attempts, key=lambda a: (_score(a, tests, v.trusted), a.round))
        if base is not attempt:
            emit("warning", {"message": f"round {rnd} was worse; repairing from round {base.round}"})
        failures = [(tests[r.name], r) for r in base.run.results
                    if not r.passed and r.name in tests]
        # stuck: the last repair made no progress -> start over instead of patching
        fresh = rnd > 0 and _score(attempt, tests, v.trusted) <= _score(v.attempts[-2], tests, v.trusted)
        if fresh:
            emit("fresh", {"round": rnd + 1})
        try:
            code = gen.repair(task, base.code, failures, fresh=fresh)
        except Exception as e:
            emit("warning", {"message": f"generator failed: {e}"})
            break
        emit("code", {"round": rnd + 1, "code": code})

    # 4. escalation: only when the cheap model could not get verified, hand the
    #    failing tests to a stronger model (pay for the big model only when needed)
    def all_pass(a: Attempt) -> bool:
        by = a.run.by_name()
        return bool(tests) and all(n in by and by[n].passed for n in tests)

    if repair and cfg.escalate_to and not any(all_pass(a) for a in v.attempts):
        big = Generator(cfg.escalate_to, cfg.temperature)
        v.escalated_to = cfg.escalate_to
        for k in range(max(1, cfg.escalate_rounds)):
            base = max(v.attempts, key=lambda a: (_score(a, tests, v.trusted), a.round))
            failures = [(tests[r.name], r) for r in base.run.results
                        if not r.passed and r.name in tests]
            rnd = len(v.attempts)
            emit("escalating", {"round": rnd, "model": cfg.escalate_to, "failures": len(failures)})
            try:
                code = big.repair(task, base.code, failures)
            except Exception as e:
                emit("warning", {"message": f"escalation model failed: {e}"})
                break
            emit("code", {"round": rnd, "code": code})
            emit("running", {"round": rnd, "n_tests": len(tests)})
            run = sandbox(code, tests)
            run.results = [r for r in run.results if r.name in tests]
            attempt = Attempt(rnd, code, run, note="escalated")
            v.attempts.append(attempt)
            emit("result", {"round": rnd, "run": run})
            if all_pass(attempt):
                break

    # 5. best attempt against the FINAL test set (bad tests may have been dropped later)
    v.tests = tests
    v.best = max(v.attempts, key=lambda a: (_score(a, tests, v.trusted), a.round))
    v.seconds = round(time.time() - t0, 1)
    emit("done", {"verification": v})
    return v
