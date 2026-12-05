"""CrossCheck web app:  crosscheck serve  ->  http://localhost:8765

Standard library only. The browser POSTs a job and reads newline-delimited JSON
events while the pipeline runs, so every step shows up live.
"""
from __future__ import annotations

import json
import os
import queue
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .config import load_config
from .diffcheck import run_diff, to_markdown as diff_markdown
from .orchestrator import Verification, crosscheck
from .report import save, to_dict, to_markdown
from .sandbox import RunResult, docker_available
from .task import load_task

ROOT = Path.cwd()
WEB = Path(__file__).with_name("web")


# ------------------------------------------------------------------ helpers
def _run_json(run: RunResult) -> dict:
    return {"passed": run.passed, "total": run.total, "mode": run.mode, "seconds": run.seconds,
            "import_error": run.import_error,
            "results": [{"name": r.name, "status": r.status, "message": r.message} for r in run.results]}


def _verification_json(v: Verification) -> dict:
    d = to_dict(v)
    d.update({
        "verdict": "VERIFIED" if v.verified else ("UNVERIFIED" if not v.n_adversarial else "NOT VERIFIED"),
        "escalated_to": v.escalated_to,
        "bugs_found": v.bugs_found, "bugs_fixed": v.bugs_caught, "n_adversarial": v.n_adversarial,
        "tests": v.tests, "trusted": sorted(v.trusted), "origin": v.origin,
        "dropped_src": v.dropped_src, "votes": v.votes,
        "rounds": [{"round": a.round, "code": a.code, "run": _run_json(a.run)} for a in v.attempts],
        "markdown": to_markdown(v),
    })
    return d


def _event_json(kind: str, d: dict) -> dict:
    out = {"kind": kind}
    for k, val in d.items():
        if isinstance(val, RunResult):
            out[k] = _run_json(val)
        elif isinstance(val, Verification):
            out[k] = _verification_json(val)
        elif k == "target":
            out[k] = {"module": val.module, "name": val.name, "kind": val.kind,
                      "file": val.file.name, "lines": list(val.lines), "doc": val.doc}
        else:
            out[k] = val
    return out


def _list(folder: str, pattern: str) -> list[dict]:
    items = []
    for p in sorted((ROOT / folder).glob(pattern)):
        text = p.read_text(encoding="utf-8")
        title = next((ln[2:].strip() for ln in text.splitlines() if ln.startswith("# ")), p.stem)
        items.append({"file": p.name, "title": title, "text": text})
    return items


def _bench(name: str) -> dict | None:
    p = ROOT / "benchmark" / name / "results.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


# ------------------------------------------------------------------ handler
class Handler(BaseHTTPRequestHandler):
    server_version = "CrossCheck"

    def log_message(self, fmt, *args):  # quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj).encode(), "application/json")

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            return self._send(200, (WEB / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/state":
            cfg = load_config(ROOT / "crosscheck.toml")
            return self._json({
                "generator": cfg.generator, "verifiers": cfg.verifiers, "big_model": cfg.big_model,
                "max_rounds": cfg.max_rounds, "num_tests": cfg.num_tests,
                "key_set": bool(os.getenv("OPENROUTER_API_KEY")), "docker": docker_available(),
                "tasks": _list("tasks", "*.md"),
                "samples": [{"file": p.name, "text": p.read_text(encoding="utf-8")}
                            for p in sorted((ROOT / "samples").glob("*.py"))],
                "pr_files": [str(p.relative_to(ROOT)).replace("\\", "/")
                             for p in sorted((ROOT / "examples").rglob("*.py")) if p.name != "__init__.py"],
                "bench": {"standard": _bench("results"), "hard": _bench("results_hard")},
            })
        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        if self.path == "/api/run":
            return self._stream(lambda emit: self._job_run(body, emit))
        if self.path == "/api/diff":
            return self._stream(lambda emit: self._job_diff(body, emit))
        self._send(404, b"not found", "text/plain")

    # -------------------------------------------------------------- jobs
    @staticmethod
    def _cfg(body):
        return load_config(ROOT / "crosscheck.toml",
                           generator=body.get("generator") or None,
                           verifier=body.get("verifier") or None,
                           max_rounds=body.get("rounds"), num_tests=body.get("tests"))

    def _job_run(self, body, emit):
        tmp = ROOT / "runs" / "_web_task.md"
        tmp.parent.mkdir(exist_ok=True)
        tmp.write_text(body["task"], encoding="utf-8")
        task = load_task(tmp)
        code = (body.get("code") or "").strip() or None
        v = crosscheck(task, self._cfg(body), on_event=emit, initial_code=code,
                       repair=body.get("repair", True))
        out = save(v, ROOT / "runs")
        emit("saved", {"path": str(out.relative_to(ROOT))})

    def _job_diff(self, body, emit):
        files = [str(ROOT / f) for f in body.get("files", [])]
        repo = ROOT / body.get("repo", "examples/shop")
        rep = run_diff(self._cfg(body), repo, None, files, body.get("context", ""), on_event=emit)
        emit("diff_done", {"markdown": diff_markdown(rep),
                           "units": [{"name": f"{t.module}.{t.name}", "kind": t.kind, "file": t.file.name,
                                      "lines": list(t.lines), "verdict": v.verified,
                                      "passed": v.passed, "total": v.total, "trust": v.trust_score}
                                     for t, v in rep.results],
                           "skipped": rep.skipped, "seconds": rep.seconds})

    def _stream(self, job):
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        q: queue.Queue = queue.Queue()

        def emit(kind, d):
            q.put(_event_json(kind, d))

        def worker():
            try:
                job(emit)
            except Exception as e:
                traceback.print_exc()
                q.put({"kind": "error", "message": f"{type(e).__name__}: {e}"})
            q.put(None)

        threading.Thread(target=worker, daemon=True).start()
        while True:
            ev = q.get()
            if ev is None:
                break
            try:
                self.wfile.write((json.dumps(ev) + "\n").encode())
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                break


def serve(port: int = 8765, open_browser: bool = True):
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://localhost:{port}"
    print(f"CrossCheck is running at {url}  (Ctrl+C to stop)")
    if open_browser:
        import webbrowser
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
