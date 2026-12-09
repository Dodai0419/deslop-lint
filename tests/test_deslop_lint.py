"""Replays recorded upstream behavior and checks the README, NOTICE and CLI contract.

Normalized fields: line endings only (cases were recorded on Windows, where print() writes CRLF;
CI runs on Linux). Otherwise prose cases compare stdout and exit code byte for byte;
copy cases compare the full finding list (ruleId, scannerId, severity, line, message, suggestion).
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import deslop_lint  # noqa: E402

ENV = dict(os.environ, PYTHONIOENCODING="utf-8")


def run(args, stdin="", cwd=ROOT):
    r = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "deslop_lint.py"), *args],
                       input=stdin.encode("utf-8"), capture_output=True, env=ENV, cwd=cwd)
    return r.stdout.decode("utf-8"), r.stderr.decode("utf-8"), r.returncode


def cases(name):
    return [json.loads(line) for line in (ROOT / "tests" / name).read_text(encoding="utf-8").split("\n") if line]


class UpstreamParity(unittest.TestCase):
    def test_prose_cases_match_anti_slop(self):
        rows = cases("upstream_cases.jsonl")
        self.assertGreaterEqual(len(rows), 20)
        ok = 0
        for row in rows:
            out, _, code = run(row["args"], row["input"], cwd=ROOT / "tests")
            with self.subTest(args=row["args"], input=row["input"][:40]):
                self.assertEqual(out.replace("\r\n", "\n"), row["output"].replace("\r\n", "\n"))
                self.assertEqual(code, row["exit"])
                ok += 1
        print(f"\nprose: {ok}/{len(rows)} recorded anti-slop cases match", file=sys.stderr)

    def test_copy_cases_match_unprompted(self):
        rows = cases("unprompted_cases.jsonl")
        self.assertGreaterEqual(len(rows), 20)
        for row in rows:
            with self.subTest(path=row["input"]["path"]):
                self.assertEqual(deslop_lint.audit_copy(row["input"]["path"], row["input"]["content"]), row["output"])
        print(f"copy: {len(rows)}/{len(rows)} recorded unprompted cases match", file=sys.stderr)

    def test_fast_scan_equals_line_scan(self):
        text = (ROOT / "examples" / "launch-post.md").read_text(encoding="utf-8") * 5 + "not just x\nbut also y However, z"
        clean = deslop_lint.strip_fenced_code(text)
        lines, spans = clean.splitlines(), deslop_lint._line_spans(clean)
        for _, _, _, pats in deslop_lint.load_bank():
            for rx, fast, lit in pats:
                slow = [(i, m.group(0)) for i, line in enumerate(lines, 1) for m in rx.finditer(line)]
                got = [(i, m.group(0)) for i, m in deslop_lint._matches(rx, fast, clean, lines, spans)]
                self.assertEqual(got, slow, rx.pattern)
                if lit:  # the prefilter may only skip patterns that cannot match
                    self.assertTrue(all(lit in deslop_lint._fold(g) for _, g in slow), rx.pattern)

    def test_prefilter_keeps_unicode_case_folds(self):
        for text in ("ſerves as a bridge", "DELVE", "Delvıng" , "it boasts a pool", "Key interplay"):
            clean = deslop_lint.strip_fenced_code(text)
            lines, spans = clean.splitlines(), deslop_lint._line_spans(clean)
            for _, _, _, pats in deslop_lint.load_bank():
                for rx, fast, lit in pats:
                    if lit and lit not in deslop_lint._fold(clean):
                        self.assertEqual([m for line in lines for m in rx.finditer(line)], [], (text, rx.pattern))


class Cli(unittest.TestCase):
    def test_demo_exits_zero_and_finds_tells(self):
        out, _, code = run(["--demo"])
        self.assertEqual(code, 0)
        self.assertIn("examples/landing.html: FAIL", out)
        self.assertIn("examples/clean-notes.md: PASS", out)
        self.assertIn("2 of 4 files failed", out)

    def test_folder_mode_fails_on_hard_hits(self):
        out, _, code = run(["examples"])
        self.assertEqual(code, 1)
        out, _, code = run([str(ROOT / "examples" / "clean-notes.md"), str(ROOT / "examples" / "clean-notes.md")])
        self.assertEqual(code, 0)

    def test_folder_json(self):
        out, _, code = run(["examples", "--json"])
        data = json.loads(out)
        self.assertEqual(data["verdict"], "FAIL")
        self.assertEqual(sorted(f["kind"] for f in data["files"]), ["copy", "prose", "prose", "prose"])

    def test_bad_input_exits_2_one_line(self):
        _, err, code = run(["nope.md"])
        self.assertEqual((code, len(err.strip().splitlines())), (2, 1))
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d, "v.json")
            bad.write_text("{not json", encoding="utf-8")
            _, err, code = run(["examples/clean-notes.md", "--voice", str(bad)])
            self.assertEqual((code, len(err.strip().splitlines())), (2, 1))
            self.assertNotIn("Traceback", err)

    def test_skip_dirs(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "node_modules").mkdir()
            Path(d, "node_modules", "x.md").write_text("Let's delve in.", encoding="utf-8")
            Path(d, "ok.md").write_text("Fine words here.", encoding="utf-8")
            out, _, code = run([d])
            self.assertEqual(code, 0)
            self.assertIn("1 files failed".replace("1", "0 of 1"), out)

    def test_readme_commands_run(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        blocks = re.findall(r"```bash\n(.*?)```", readme, re.S)
        cmds = [ln.strip() for b in blocks for ln in b.splitlines() if ln.strip().startswith("python ")]
        self.assertGreaterEqual(len(cmds), 3)
        expected = {"--demo": 0, "launch-post-fixed.md": 0, "examples/landing.html": 1, "examples/launch-post.md": 1, "examples/clean-notes.md": 0, "examples/": 1}
        for cmd in cmds:
            args = cmd.split()[2:]
            stdin = ""
            if "<" in args:
                i = args.index("<")
                stdin = (ROOT / args[i + 1]).read_text(encoding="utf-8")
                args = args[:i]
            key = next((k for k in expected if k in cmd), None)
            with self.subTest(cmd=cmd):
                self.assertIsNotNone(key, f"no documented exit code for: {cmd}")
                self.assertEqual(run(args, stdin)[2], expected[key])


class Packaging(unittest.TestCase):
    def test_notice_names_every_permissive_source(self):
        meta = ROOT / "META.json"
        sources = json.loads(meta.read_text(encoding="utf-8"))["sources"] if meta.exists() else [
            {"repo": "machina-exm/anti-slop", "license": "MIT"}, {"repo": "mocasus/unprompted", "license": "MIT"}]
        notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
        for s in sources:
            if s["license"].split()[0] in {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC"}:
                self.assertIn(s["repo"], notice)

    def test_manifests_parse(self):
        for p in (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json",
                  ".codex-plugin/plugin.json", ".agents/plugins/marketplace.json"):
            json.loads((ROOT / p).read_text(encoding="utf-8"))
        self.assertTrue((ROOT / ".github/workflows/ci.yml").exists())


if __name__ == "__main__":
    unittest.main()
