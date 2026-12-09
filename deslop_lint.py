#!/usr/bin/env python3
"""deslop-lint: one linter for AI-writing tells in prose (.md/.txt) and UI copy (.html/.jsx/...).

Prose rules: machina-exm/anti-slop slop_lint.py (MIT), same output, faster scan.
Copy rules:  mocasus/unprompted slop-audit.mjs copy domain (MIT), ported to Python.
Standard library only. Exit 0 = PASS, 1 = FAIL, 2 = bad input.

  python deslop_lint.py draft.md [--voice voice-dna.json] [--json]
  python deslop_lint.py docs/ site/        # whole folders, one report
  cat draft.md | python deslop_lint.py --json
"""
import argparse
import json
import math
import os
import re
import sys
from bisect import bisect_right
from pathlib import Path

HERE = Path(__file__).resolve().parent
PATTERNS_PATH = HERE / "data" / "patterns.json"
PROSE_EXT = {".md", ".mdx", ".markdown", ".txt", ".rst"}
MARKUP_EXT = {".html", ".htm", ".jsx", ".tsx", ".vue", ".svelte", ".astro"}  # unprompted MARKUP_EXTENSIONS
SKIP_DIRS = {"node_modules", ".git", "dist", "build", ".next", "out", "coverage", "vendor", ".venv", "venv",
             "__pycache__", ".agents", ".claude", ".cursor", ".qwen"}

# ---------------------------------------------------------------- prose (anti-slop)

_BREAK = re.compile(r"\r\n|[\n\r\v\f\x1c\x1d\x1e\x85  ]")  # exactly what str.splitlines() splits on


def _required_literal(p):
    """Lowercase ASCII text every match must contain, or '' if unsure (then the pattern always runs)."""
    depth = 0
    for i, ch in enumerate(p):
        if ch == "\\":
            continue
        depth += (ch == "(") - (ch == ")")
        if ch == "|" and depth == 0 and (i == 0 or p[i - 1] != "\\"):
            return ""  # top-level alternation: nothing is mandatory
    m = re.match(r"(?:\\b)?([a-z ]+)", p)
    lit = m.group(1) if m else ""
    if p[m.end():m.end() + 1] in ("?", "*", "{") if m else False:
        lit = lit[:-1]  # last char is optional
    return lit if len(lit) >= 3 else ""


def _fold(text):
    # re.I also matches long s, Kelvin sign and dotless/dotted i against ASCII s, k, i
    return text.casefold().replace("ı", "i")


def _compile_bank(cfg):
    bank = []
    for cat_name, cat in cfg["categories"].items():
        pats = []
        for p in cat["patterns"]:
            # whole-text scan is only safe without anchors/lookarounds; others stay per line
            fast = "^" not in p.replace("[^", "") and "$" not in p and not re.search(r"\(\?[^:]", p)
            pats.append((re.compile(p, re.I), fast, _required_literal(p)))
        bank.append((cat_name, cat["severity"], cat["why"], pats))
    return bank


_BANK = None


def load_bank():
    global _BANK
    if _BANK is None:
        _BANK = _compile_bank(json.loads(PATTERNS_PATH.read_text(encoding="utf-8")))
    return _BANK


def load_voice_allowances(voice_path):
    allow = {"em_dashes": False, "semicolons": False, "exclamations": False, "banned_words": []}
    if not voice_path or not Path(voice_path).exists():
        return allow
    data = json.loads(Path(voice_path).read_text(encoding="utf-8"))
    ps = data.get("rhythmic_dna", {}).get("punctuation_signature", {})
    for key, floor in (("em_dashes", 3.0), ("semicolons", 2.0), ("exclamations", 3.0)):
        if ps.get(key, {}).get("per_1000_words", 0) >= floor:
            allow[key] = True
    allow["banned_words"] = (data.get("semantic_dna", {}).get("banned_words", [])
                             + data.get("anti_patterns", {}).get("forbidden_words", []))
    return allow


def strip_fenced_code(text):
    return re.sub(r"```[\s\S]*?```", lambda m: "\n" * m.group(0).count("\n"), text)


def _line_spans(clean):
    starts, ends, pos = [], [], 0
    for m in _BREAK.finditer(clean):
        starts.append(pos)
        ends.append(m.start())
        pos = m.end()
    if pos < len(clean):
        starts.append(pos)
        ends.append(len(clean))
    return starts, ends


def _matches(rx, fast, clean, lines, spans):
    """Yield (line_no, match) in the same order as upstream's per-line loop."""
    if fast:
        starts, ends = spans
        out = []
        for m in rx.finditer(clean):
            i = bisect_right(starts, m.start()) - 1
            if i < 0 or m.end() > ends[i]:
                break  # match crosses a line break: redo this pattern line by line
            out.append((i + 1, m))
        else:
            return out
    return [(i, m) for i, line in enumerate(lines, 1) for m in rx.finditer(line)]


WORD = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z]+)?")


def lint_text(text, voice_allow=None):
    voice_allow = voice_allow or load_voice_allowances(None)
    clean = strip_fenced_code(text)
    lines = clean.splitlines()
    spans = _line_spans(clean)
    folded = _fold(clean)
    hard_hits, soft_hits = [], []

    for cat_name, sev, why, pats in load_bank():
        target = hard_hits if sev == "hard" else soft_hits
        for rx, fast, lit in pats:
            if lit and lit not in folded:
                continue
            for idx, m in _matches(rx, fast, clean, lines, spans):
                target.append({"line": idx, "category": cat_name, "severity": sev,
                               "match": m.group(0).strip(), "why": why})

    for bw in sorted(set(w.strip() for w in voice_allow.get("banned_words", []) if isinstance(w, str) and w.strip())):
        if len(bw) < 3 or len(bw) > 40:
            continue
        rx = re.compile(r"\b" + re.escape(bw) + r"\b", re.I)
        for idx, line in enumerate(lines, 1):
            for m in rx.finditer(line):
                hard_hits.append({"line": idx, "category": "voice_dna_banned_word", "severity": "hard",
                                  "match": m.group(0),
                                  "why": "Explicitly banned in the author's voice-dna.json profile."})

    word_count = len(WORD.findall(clean))
    em_dash_count = clean.count("—")
    semicolon_count = clean.count(";")

    if not voice_allow["em_dashes"] and em_dash_count > 0:
        per_1k = round(em_dash_count * 1000.0 / max(1, word_count), 1)
        sev = "hard" if (em_dash_count >= 2 or per_1k >= 6.0) else "soft"
        (hard_hits if sev == "hard" else soft_hits).append({
            "line": 0, "category": "em_dash_overuse", "severity": sev,
            "match": f"{em_dash_count} em dash(es) ({per_1k}/1k words)",
            "why": "Wikipedia WP:AISIGNS: overuse of em dashes is a high-frequency LLM tell; replace with periods, commas, or parentheses unless part of the author's voice."})

    if not voice_allow["semicolons"] and semicolon_count > 0:
        soft_hits.append({"line": 0, "category": "semicolon_tell", "severity": "soft",
                          "match": f"{semicolon_count} semicolon(s)",
                          "why": "Semicolons make social and conversational copy read stiff; split into two sentences."})

    sent_chunks = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n{2,}", re.sub(r"https?://\S+", "", clean))
                   if re.search(r"[A-Za-z0-9]", s)]
    sent_lens = [n for n in (len(WORD.findall(s)) for s in sent_chunks) if n > 0]
    avg_len = round(sum(sent_lens) / len(sent_lens), 1) if sent_lens else 0.0
    sd_len = round(math.sqrt(sum((x - avg_len) ** 2 for x in sent_lens) / len(sent_lens)), 1) if len(sent_lens) > 1 else 0.0

    if len(sent_lens) >= 5 and sd_len < 3.5:
        soft_hits.append({"line": 0, "category": "monotone_rhythm", "severity": "soft",
                          "match": f"avg {avg_len}w, sd {sd_len}w across {len(sent_lens)} sentences",
                          "why": "Pangram rhythm tell: sentences are too uniform in length. Mix short 3-8 word punches with longer explanatory sentences."})

    soft_vocab = [h for h in soft_hits if h["category"] == "pangram_soft_vocabulary"]
    if len(soft_vocab) >= 3 and word_count <= 400:
        hard_hits.append({"line": 0, "category": "ai_vocab_cluster", "severity": "hard",
                          "match": ", ".join(h["match"] for h in soft_vocab[:6]),
                          "why": f"{len(soft_vocab)} Pangram soft AI words clustered in {word_count} words; rewrite into plain everyday English."})

    return {"verdict": "PASS" if not hard_hits else "FAIL", "word_count": word_count,
            "sentence_count": len(sent_lens), "avg_sentence_words": avg_len, "sentence_sd_words": sd_len,
            "hard_count": len(hard_hits), "soft_count": len(soft_hits),
            "hard_hits": hard_hits, "soft_hits": soft_hits}


def format_prose(report):
    out = [f"anti-slop: {report['verdict']} · {report['hard_count']} hard · {report['soft_count']} soft · "
           f"avg {report['avg_sentence_words']}w/sentence (sd {report['sentence_sd_words']}w)"]
    for tag, key in (("HARD", "hard_hits"), ("SOFT", "soft_hits")):
        for h in report[key]:
            loc = f"L{h['line']}" if h["line"] else "DOC"
            out.append(f"  [{tag}] {loc} ({h['category']}): {h['match']} -> {h['why']}")
    return "\n".join(out)

# ---------------------------------------------------------------- UI copy (unprompted)

# JS regexes are ASCII for \b \d and /i, but Unicode for \s: mirror that exactly.
JS_S = r"\t\n\v\f\r    -     　﻿"
_A = re.A
BUZZWORDS = ["supercharge your", "turbocharge your", "unlock the power", "unleash the power",
             "seamlessly integrate", "revolutionize your", "next-generation", "cutting-edge",
             "game-changing", "elevate your", "paradigm shift", "all-in-one platform for modern"]
PLACEHOLDERS = [re.compile(p, re.I | _A) for p in (r"\blorem ipsum\b", r"\bacme corp\b", r"\bjohn doe\b",
                                                    r"\bjane doe\b", r"\b(?:user|jane|john)@example\.com\b")]
PROOF = [re.compile(rf"\b(?:trusted|loved)[{JS_S}]+by[{JS_S}]+\d[\d,+]*[{JS_S}]*(?:world-class[{JS_S}]+|modern[{JS_S}]+|happy[{JS_S}]+)?(?:teams|developers|companies|users|enterprises)\b", re.I | _A),
         re.compile(rf"\b10,000%[{JS_S}]*ROI\b", re.I | _A),
         re.compile(rf"\b0\.000\d+[{JS_S}]*ms\b", re.I | _A),
         re.compile(rf">[A-Z0-9][A-Z0-9{JS_S}-]{{2,}}[{JS_S}]*//[{JS_S}]*[A-Z0-9][A-Z0-9.{JS_S}-]{{2,}}<", _A)]
CADENCE = re.compile(rf"\b(?:isn['’]t just a|is not just a|more than just a|in today['’]s fast-paced|whether you['’]re a startup or|take your [a-z{JS_S}]{{2,24}} to the next level)\b", re.I | _A)
VAGUE_CTA = re.compile(rf"<(?:a|button)\b[^>]*>[{JS_S}]*(?:get started(?:[{JS_S}]+for[{JS_S}]+free|[{JS_S}]+free)?|learn more|click here)[{JS_S}]*</(?:a|button)>", re.I | _A)
COPY_RULES = {
    "SLOP-CPY-001": ("W-01", "ERROR", "Banned AI marketing cliché detected: \"{0}\".", "State the concrete mechanism and measurable outcome in plain prose."),
    "SLOP-CPY-002": ("W-06", "ERROR", "Decorative AI emoji crutch (✨ / 🚀 / ⚡ / 🔥) detected in UI markup.", "Remove decorative emojis; use typographic indices (`01`, `02`) or clean 1.5px SVGs."),
    "SLOP-CPY-003": ("W-05", "ERROR", "Raw placeholder copy (`Lorem ipsum` / `Acme Corp` / `John Doe` / `example.com`) detected.", "Replace with domain-accurate sample identifiers and realistic copy."),
    "SLOP-CPY-004": ("W-02", "WARN", "Invented social proof, implausible benchmark claim, or `ALL CAPS // SLASH` pseudo-technical eyebrow.", "Cite only verified numbers and write plain human labels instead of `CATEGORY // TAG`."),
    "SLOP-CPY-005": ("W-04", "WARN", "LLM rhetorical cadence cliché ('isn't just a...', 'in today's fast-paced...') detected.", "Cut rhetorical warm-ups; state what the software does directly in the first clause."),
    "SLOP-CPY-006": ("W-03", "WARN", "Generic vague CTA microcopy ('Get Started' / 'Learn More' / 'Click Here') detected.", "Use concrete verb-object outcomes ('Provision cluster', 'Read wire protocol', 'Export .csv')."),
}


def _has_emoji_crutch(line):
    # upstream /[✨🚀⚡🔥]/ has no `u` flag, so it matches UTF-16 code units: any char whose
    # surrogate pair shares a half with 🚀 or 🔥 counts (e.g. 😀). Kept on purpose for parity.
    for ch in line:
        o = ord(ch)
        if o in (0x2728, 0x26A1, 0xD83D, 0xDE80, 0xDD25):
            return True
        if o > 0xFFFF:
            o -= 0x10000
            if 0xD800 + (o >> 10) == 0xD83D or 0xDC00 + (o & 0x3FF) in (0xDE80, 0xDD25):
                return True
    return False


def audit_copy(path, content):
    """unprompted auditFileContent(path, content, {domain: 'copy'}) for one file."""
    if Path(path).suffix.lower() not in MARKUP_EXT:
        return []
    found = []

    def add(sid, line_no, arg=""):
        rule, sev, msg, fix = COPY_RULES[sid]
        found.append({"ruleId": rule, "scannerId": sid, "severity": sev, "line": line_no,
                      "message": msg.format(arg), "suggestion": fix})

    for i, line in enumerate(re.split(r"\r?\n", content), 1):
        if "slop-audit-ignore" in line:
            continue
        low = line.lower()
        hit = next((p for p in BUZZWORDS if p in low), None)
        if hit:
            add("SLOP-CPY-001", i, hit)
        if _has_emoji_crutch(line):
            add("SLOP-CPY-002", i)
        if any(p.search(line) for p in PLACEHOLDERS):
            add("SLOP-CPY-003", i)
        if any(p.search(line) for p in PROOF):
            add("SLOP-CPY-004", i)
        if CADENCE.search(line):
            add("SLOP-CPY-005", i)
        if VAGUE_CTA.search(line):
            add("SLOP-CPY-006", i)
    return found

# ---------------------------------------------------------------- CLI


def collect(paths):
    files = []
    for p in map(Path, paths):
        if p.is_dir():
            for root, dirs, names in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                files += [Path(root, n) for n in sorted(names) if Path(n).suffix.lower() in PROSE_EXT | MARKUP_EXT]
        else:
            files.append(p)
    return files


def lint_files(files, voice_allow):
    results = []
    for f in files:
        text = f.read_text(encoding="utf-8", errors="ignore")
        if f.suffix.lower() in MARKUP_EXT:
            found = audit_copy(str(f), text)
            errors = sum(x["severity"] == "ERROR" for x in found)
            results.append({"path": f.as_posix(), "kind": "copy", "verdict": "FAIL" if errors else "PASS",
                            "hard_count": errors, "soft_count": len(found) - errors, "findings": found})
        else:
            rep = lint_text(text, voice_allow)
            results.append({"path": f.as_posix(), "kind": "prose", **rep})
    return results


def format_files(results):
    out = []
    for r in results:
        out.append(f"{r['path']}: {r['verdict']} · {r['hard_count']} hard · {r['soft_count']} soft")
        if r["kind"] == "copy":
            for x in r["findings"]:
                tag = "HARD" if x["severity"] == "ERROR" else "SOFT"
                out.append(f"  [{tag}] L{x['line']} ({x['ruleId']} {x['scannerId']}): {x['message']} -> {x['suggestion']}")
        else:
            out += format_prose(r).splitlines()[1:]
    failed = sum(r["verdict"] == "FAIL" for r in results)
    out.append(f"deslop-lint: {'FAIL' if failed else 'PASS'} · {failed} of {len(results)} files failed · "
               f"{sum(r['hard_count'] for r in results)} hard · {sum(r['soft_count'] for r in results)} soft")
    return "\n".join(out), failed


def main(argv=None):
    ap = argparse.ArgumentParser(description="Lint prose and UI copy for AI-writing tells.")
    ap.add_argument("paths", nargs="*", help="files or folders (reads stdin as prose if omitted)")
    ap.add_argument("--voice", help="optional voice-dna.json (machina-exm/dna-extractor format)")
    ap.add_argument("--json", action="store_true", help="emit JSON")
    ap.add_argument("--demo", action="store_true", help="lint the bundled examples/ folder and exit 0")
    args = ap.parse_args(argv)
    if args.demo:
        args.paths = [str(HERE / "examples")]

    for p in args.paths:
        if not Path(p).exists():
            print(f"Error: file not found: {p}", file=sys.stderr)
            return 2
    if args.voice and Path(args.voice).exists():
        try:
            json.loads(Path(args.voice).read_text(encoding="utf-8"))
        except ValueError:
            print(f"Error: --voice is not valid JSON: {args.voice}", file=sys.stderr)
            return 2
    voice_allow = load_voice_allowances(args.voice)

    # one prose file or stdin: byte-for-byte the anti-slop output
    if not args.paths or (len(args.paths) == 1 and Path(args.paths[0]).is_file()
                          and Path(args.paths[0]).suffix.lower() not in MARKUP_EXT):
        text = Path(args.paths[0]).read_text(encoding="utf-8", errors="ignore") if args.paths else sys.stdin.read()
        report = lint_text(text, voice_allow)
        print(json.dumps(report, indent=2) if args.json else format_prose(report))
        return 0 if report["verdict"] == "PASS" else 1

    results = lint_files(collect(args.paths), voice_allow)
    text, failed = format_files(results)
    if args.json:
        print(json.dumps({"verdict": "FAIL" if failed else "PASS", "files": results}, indent=2))
    else:
        if args.demo:
            text = text.replace(HERE.as_posix() + "/", "")
        print(text)
    return 0 if args.demo or not failed else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
