"""Tiny test runner executed INSIDE the sandbox (copied next to the code).

Usage: python _runner.py test_module name1 name2 ...
Prints one JSON line per event so the host can enforce a per-test timeout:
    {"event": "start", "name": ...}
    {"event": "result", "name": ..., "status": "pass|fail|error", "message": ...}
    {"event": "import_error", "message": ...}
Plain `assert` tests, compatible with pytest.
"""
import ast
import importlib
import json
import linecache
import os
import sys
import traceback


def emit(**kw):
    sys.__stdout__.write(json.dumps(kw) + "\n")
    sys.__stdout__.flush()


def is_solution(filename):
    return os.path.basename(filename) == "solution.py"


def short(v, n=200):
    s = repr(v)
    return s if len(s) <= n else s[:n] + "..."


def explain_assert(tb):
    """Turn a failing `assert a == b` into 'expected b, got a'."""
    frame_tb = tb
    while frame_tb.tb_next:
        frame_tb = frame_tb.tb_next
    frame, lineno = frame_tb.tb_frame, frame_tb.tb_lineno
    src = linecache.getline(frame.f_code.co_filename, lineno).strip()
    msg = src
    try:
        node = ast.parse(src).body[0]
        if isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare) \
                and len(node.test.ops) == 1:
            g, l = frame.f_globals, frame.f_locals
            left = eval(compile(ast.Expression(node.test.left), "<a>", "eval"), g, l)
            right = eval(compile(ast.Expression(node.test.comparators[0]), "<a>", "eval"), g, l)
            msg = f"{src}\n    got:      {short(left)}\n    expected: {short(right)}"
    except Exception:
        pass
    return msg


def main():
    sys.stdout = open("_stdout.log", "w")  # user prints must not break the protocol
    sys.setrecursionlimit(3000)
    mod_name, names = sys.argv[1], sys.argv[2:]
    try:
        mod = importlib.import_module(mod_name)
    except BaseException as e:
        msg = "".join(traceback.format_exception_only(type(e), e)).strip()
        emit(event="import_error", message=msg.replace(os.getcwd() + os.sep, "")[-1500:])
        return
    for name in names:
        emit(event="start", name=name)
        fn = getattr(mod, name, None)
        if fn is None:
            emit(event="result", name=name, status="error", message="test not found")
            continue
        try:
            fn()
            emit(event="result", name=name, status="pass", message="")
        except AssertionError as e:
            detail = str(e) or explain_assert(e.__traceback__)
            emit(event="result", name=name, status="fail", message=detail[-1500:])
        except BaseException as e:
            tb = traceback.extract_tb(e.__traceback__)
            where = next((f"solution.py line {f.lineno}: {f.line}"
                          for f in reversed(tb) if is_solution(f.filename)), "")
            msg = f"{type(e).__name__}: {e}"
            if where:
                msg += f"\n    at {where}"
            origin = "solution" if any(is_solution(f.filename) for f in tb) else "test"
            emit(event="result", name=name, status="error", message=msg[-1500:],
                 etype=type(e).__name__, origin=origin)


if __name__ == "__main__":
    main()
