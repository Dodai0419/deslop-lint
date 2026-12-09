# Verbatim copy of machina-exm/anti-slop scripts/slop_lint.py at ea91f46 (MIT, see NOTICE).
# Used only by bench/bench.py as the "original" column. Do not edit.
#!/usr/bin/env python3
"""Deterministic AI-writing pattern linter grounded in Wikipedia WP:AISIGNS and Pangram.

Zero external dependencies (Python 3 standard library only).
Exit code 0 = PASS (0 hard hits), Exit code 1 = FAIL (1+ hard hits).

Usage:
  python3 slop_lint.py draft.md [--voice voice-dna.json] [--json]
  cat draft.md | python3 slop_lint.py --json
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

PATTERNS_PATH = Path(__file__).resolve().parent.parent / "references" / "patterns.json"


def load_voice_allowances(voice_path: str | None) -> dict:
    allow = {"em_dashes": False, "semicolons": False, "exclamations": False, "banned_words": []}
    if not voice_path:
        return allow
    p = Path(voice_path)
    if not p.exists():
        return allow
    data = json.loads(p.read_text(encoding="utf-8"))
    ps = data.get("rhythmic_dna", {}).get("punctuation_signature", {})
    if ps.get("em_dashes", {}).get("per_1000_words", 0) >= 3.0:
        allow["em_dashes"] = True
    if ps.get("semicolons", {}).get("per_1000_words", 0) >= 2.0:
        allow["semicolons"] = True
    if ps.get("exclamations", {}).get("per_1000_words", 0) >= 3.0:
        allow["exclamations"] = True
    allow["banned_words"] = (
        data.get("semantic_dna", {}).get("banned_words", [])
        + data.get("anti_patterns", {}).get("forbidden_words", [])
    )
    return allow


def strip_fenced_code(text: str) -> str:
    # Preserve line count so reported line numbers stay exact
    def repl(m: re.Match) -> str:
        return "\n" * m.group(0).count("\n")
    return re.sub(r"```[\s\S]*?```", repl, text)


def lint_text(text: str, patterns_cfg: dict, voice_allow: dict) -> dict:
    clean = strip_fenced_code(text)
    lines = clean.splitlines()
    hard_hits = []
    soft_hits = []

    # 1. Regex pattern bank (Wikipedia + Pangram)
    for cat_name, cat in patterns_cfg["categories"].items():
        sev = cat["severity"]
        why = cat["why"]
        for raw_pat in cat["patterns"]:
            rx = re.compile(raw_pat, re.I)
            for idx, line in enumerate(lines, 1):
                for m in rx.finditer(line):
                    hit = {
                        "line": idx,
                        "category": cat_name,
                        "severity": sev,
                        "match": m.group(0).strip(),
                        "why": why,
                    }
                    (hard_hits if sev == "hard" else soft_hits).append(hit)

    # 2. Voice-profile custom banned words (if --voice provided)
    for bw in sorted(set(w.strip() for w in voice_allow.get("banned_words", []) if isinstance(w, str) and w.strip())):
        if len(bw) < 3 or len(bw) > 40:
            continue
        rx = re.compile(r"\b" + re.escape(bw) + r"\b", re.I)
        for idx, line in enumerate(lines, 1):
            for m in rx.finditer(line):
                hard_hits.append({
                    "line": idx,
                    "category": "voice_dna_banned_word",
                    "severity": "hard",
                    "match": m.group(0),
                    "why": "Explicitly banned in the author's voice-dna.json profile.",
                })

    # 3. Punctuation density checks (Wikipedia em-dash tell & semicolon tell)
    words = re.findall(r"[A-Za-z0-9]+(?:['’][A-Za-z]+)?", clean)
    word_count = len(words)
    em_dash_count = len(re.findall(r"—", clean))
    semicolon_count = clean.count(";")

    if not voice_allow["em_dashes"] and em_dash_count > 0:
        per_1k = round(em_dash_count * 1000.0 / max(1, word_count), 1)
        sev = "hard" if (em_dash_count >= 2 or per_1k >= 6.0) else "soft"
        target = hard_hits if sev == "hard" else soft_hits
        target.append({
            "line": 0,
            "category": "em_dash_overuse",
            "severity": sev,
            "match": f"{em_dash_count} em dash(es) ({per_1k}/1k words)",
            "why": "Wikipedia WP:AISIGNS: overuse of em dashes is a high-frequency LLM tell; replace with periods, commas, or parentheses unless part of the author's voice.",
        })

    if not voice_allow["semicolons"] and semicolon_count > 0:
        soft_hits.append({
            "line": 0,
            "category": "semicolon_tell",
            "severity": "soft",
            "match": f"{semicolon_count} semicolon(s)",
            "why": "Semicolons make social and conversational copy read stiff; split into two sentences.",
        })

    # 4. Rhythm uniformity / monotony check (Pangram repetition + Gary Provost rhythm)
    sent_chunks = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n{2,}", re.sub(r"https?://\S+", "", clean)) if re.search(r"[A-Za-z0-9]", s)]
    sent_lens = [len(re.findall(r"[A-Za-z0-9]+(?:['’][A-Za-z]+)?", s)) for s in sent_chunks]
    sent_lens = [n for n in sent_lens if n > 0]
    avg_len = round(sum(sent_lens) / len(sent_lens), 1) if sent_lens else 0.0
    sd_len = round(math.sqrt(sum((x - avg_len) ** 2 for x in sent_lens) / len(sent_lens)), 1) if len(sent_lens) > 1 else 0.0

    if len(sent_lens) >= 5 and sd_len < 3.5:
        soft_hits.append({
            "line": 0,
            "category": "monotone_rhythm",
            "severity": "soft",
            "match": f"avg {avg_len}w, sd {sd_len}w across {len(sent_lens)} sentences",
            "why": "Pangram rhythm tell: sentences are too uniform in length. Mix short 3-8 word punches with longer explanatory sentences.",
        })

    # 5. Soft vocabulary clustering escalation (3+ soft Pangram words in short copy -> hard)
    soft_vocab = [h for h in soft_hits if h["category"] == "pangram_soft_vocabulary"]
    if len(soft_vocab) >= 3 and word_count <= 400:
        hard_hits.append({
            "line": 0,
            "category": "ai_vocab_cluster",
            "severity": "hard",
            "match": ", ".join(h["match"] for h in soft_vocab[:6]),
            "why": f"{len(soft_vocab)} Pangram soft AI words clustered in {word_count} words; rewrite into plain everyday English.",
        })

    verdict = "PASS" if len(hard_hits) == 0 else "FAIL"
    return {
        "verdict": verdict,
        "word_count": word_count,
        "sentence_count": len(sent_lens),
        "avg_sentence_words": avg_len,
        "sentence_sd_words": sd_len,
        "hard_count": len(hard_hits),
        "soft_count": len(soft_hits),
        "hard_hits": hard_hits,
        "soft_hits": soft_hits,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic anti-slop AI writing linter.")
    ap.add_argument("file", nargs="?", help="Draft file to lint (reads stdin if omitted)")
    ap.add_argument("--voice", help="Optional voice-dna.json from dna-extractor")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()

    if args.file:
        p = Path(args.file)
        if not p.exists():
            print(f"Error: file not found: {args.file}", file=sys.stderr)
            return 2
        text = p.read_text(encoding="utf-8", errors="ignore")
    else:
        text = sys.stdin.read()

    patterns_cfg = json.loads(PATTERNS_PATH.read_text(encoding="utf-8"))
    voice_allow = load_voice_allowances(args.voice)
    report = lint_text(text, patterns_cfg, voice_allow)

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"anti-slop: {report['verdict']} · {report['hard_count']} hard · "
            f"{report['soft_count']} soft · avg {report['avg_sentence_words']}w/sentence "
            f"(sd {report['sentence_sd_words']}w)"
        )
        for h in report["hard_hits"]:
            loc = f"L{h['line']}" if h["line"] else "DOC"
            print(f"  [HARD] {loc} ({h['category']}): {h['match']} -> {h['why']}")
        for h in report["soft_hits"]:
            loc = f"L{h['line']}" if h["line"] else "DOC"
            print(f"  [SOFT] {loc} ({h['category']}): {h['match']} -> {h['why']}")

    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
