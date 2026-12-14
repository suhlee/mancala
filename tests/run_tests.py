#!/usr/bin/env python3
"""Run the 만칼라 tests with whatever JavaScript runtime is available.

    python3 tests/run_tests.py

Order of preference: `node`, then the `quickjs` Python module. The engine is
extracted from index.html first, so the tests always cover exactly the code the
game ships with.
"""
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def run_with_node(script):
    node = shutil.which("node") or shutil.which("nodejs")
    if not node:
        return None
    proc = subprocess.run([node, "-e", script], cwd=str(ROOT), capture_output=True, text=True)
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    return proc.returncode


def run_with_quickjs(script):
    try:
        import quickjs  # type: ignore
    except Exception:
        return None
    ctx = quickjs.Context()
    try:
        ctx.eval(script)
    except Exception as exc:  # a thrown assertion or a syntax error
        print(f"quickjs error: {exc}")
        return 1
    report = ctx.get("__TEST_REPORT__")
    if report:
        print(report)
    failed = ctx.get("__TEST_FAILED__")
    return 1 if failed else 0


def main():
    subprocess.run([sys.executable, str(ROOT / "tools" / "extract_engine.py")], check=True)
    script = (
        (ROOT / "src" / "kalah.js").read_text(encoding="utf-8")
        + "\n;\n"
        + (ROOT / "tests" / "kalah.test.js").read_text(encoding="utf-8")
    )

    for runner in (run_with_node, run_with_quickjs):
        code = runner(script)
        if code is not None:
            if code != 0:
                print(f"\n{runner.__name__}: tests failed")
            return code
    print("no JavaScript runtime found (need node or `pip install quickjs`)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
