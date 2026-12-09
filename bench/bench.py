"""Benchmark deslop-lint against the original anti-slop linter. Standard library only, < 60 s.

  python bench/bench.py

Rows (min-median of 5 runs, same input for both sides):
  1. one 720-line Markdown file, warm in-process call (lint_text)
  2. a folder of 12 Markdown files from the command line, cold: the original CLI takes one
     file per process, so it runs 12 times; deslop-lint runs once on the folder.
Exit 3 = NOISY MACHINE (A/A spread > 15% three times).
"""
import importlib.util
import json
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import deslop_lint  # noqa: E402

spec = importlib.util.spec_from_file_location("ref", ROOT / "bench" / "reference_slop_lint.py")
ref = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ref)

CFG = json.loads((ROOT / "data" / "patterns.json").read_text(encoding="utf-8"))
ALLOW = ref.load_voice_allowances(None)
POST = (ROOT / "examples" / "launch-post.md").read_text(encoding="utf-8")
BIG = POST * 60
RUNS = 5


def times(fn, runs=RUNS):
    out = []
    for _ in range(runs):
        t = time.perf_counter()
        fn()
        out.append(time.perf_counter() - t)
    return min(out), statistics.median(out)


def aa_check():
    for attempt in range(3):
        a = times(lambda: ref.lint_text(BIG, CFG, ALLOW))[0]
        b = times(lambda: ref.lint_text(BIG, CFG, ALLOW))[0]
        spread = abs(a - b) / min(a, b)
        print(f"A/A check (original vs itself, min of {RUNS}): spread {spread:.1%}")
        if spread <= 0.15:
            return
        time.sleep(2)
    print("NOISY MACHINE: re-run later")
    sys.exit(3)


def ms(t):
    return f"{t * 1000:,.0f} ms"


def main():
    t0 = time.perf_counter()
    assert ref.lint_text(BIG, CFG, ALLOW) == deslop_lint.lint_text(BIG), "outputs differ"
    aa_check()
    lines = len(BIG.splitlines())
    o = times(lambda: ref.lint_text(BIG, CFG, ALLOW))
    n = times(lambda: deslop_lint.lint_text(BIG))
    print(f"| one {lines:,}-line .md, warm call | {ms(o[0])}-{ms(o[1])} | {ms(n[0])}-{ms(n[1])} | {o[0] / n[0]:.1f}x faster |")

    with tempfile.TemporaryDirectory() as d:
        files = []
        for i in range(12):
            p = Path(d, f"post{i:02}.md")
            p.write_text(POST * 3, encoding="utf-8")
            files.append(p)
        py = [sys.executable, "-X", "utf8"]
        orig = lambda: [subprocess.run(py + [str(ROOT / "bench" / "reference_slop_lint.py"), str(f)],
                                       capture_output=True) for f in files]
        ours = lambda: subprocess.run(py + [str(ROOT / "deslop_lint.py"), d], capture_output=True)
        o = times(orig)
        n = times(ours)
    print(f"| 12 .md files from the CLI, cold | {ms(o[0])}-{ms(o[1])} | {ms(n[0])}-{ms(n[1])} | {o[0] / n[0]:.1f}x faster |")
    print(f"(min-median of {RUNS} runs; Python {sys.version.split()[0]}; total bench time {time.perf_counter() - t0:.0f} s)")


if __name__ == "__main__":
    main()
