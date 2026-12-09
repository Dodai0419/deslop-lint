"""Re-record tests/*_cases.jsonl from the two upstream repos (needs Python, Node and both clones).

  python tests/record_upstream.py <path-to-machina-exm/anti-slop> <path-to-mocasus/unprompted>

Never edit the .jsonl files by hand: re-run this script.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EX = HERE.parent / "examples"
POST = (EX / "launch-post.md").read_text(encoding="utf-8")

PROSE = [
    ([], POST), (["--json"], POST), ([], (EX / "clean-notes.md").read_text(encoding="utf-8")),
    ([], ""), ([], "Delve."), (["--json"], "Hello world."),
    ([], "这是一个测试。我们的产品不仅仅是工具。Our tapestry of features — robust and seamless."),
    ([], "It's not just a feature,\nit's a promise. Not only fast but also cheap."),
    ([], "Line one is fine.\r\nHowever, line two starts stiff.\r\nThat said, ok."),
    ([], "First part However, this follows a separator. not just a fix but also"),
    ([], "However, we start here. Moreover, more. The end; really."),
    ([], "One dash — only."), ([], "Two dashes — here — now."),
    ([], "```\ndelve tapestry robust\n```\nPlain text after code."),
    ([], "It is fast, simple, and reliable. We leverage, harness and navigate the landscape."),
    ([], "Cats sit here. Dogs run there. Birds fly high. Fish swim deep. Cows eat grass. Ants dig holes."),
    ([], "See https://example.com/delve-into-it for more. Real sentence here."),
    ([], "It’s not about speed, it’s about trust. Here’s the thing: let’s dive in."),
    ([], "Most people don't realize this. Many experts say so. In conclusion, overall, this works."),
    ([], POST * 60),
    ([], "a\n\n\nb\n\nThis serves as a reminder, highlighting the risks, paving the way for change."),
    ([], "Ünïcödé façade naïve café — résumé; DELVE Tapestry ROBUST."),
    (["missing-file.md"], ""),
]

COPY = [
    ("landing.html", (EX / "landing.html").read_text(encoding="utf-8")),
    ("empty.html", ""),
    ("one.tsx", "<h1>Unleash the power of data</h1>"),
    ("notes.md", "Supercharge your workflow ✨ lorem ipsum"),
    ("emoji.vue", "<p>Launch 🚀</p>\n<p>Smile 😀</p>\n<p>Flag 🇰🇷</p>\n<p>Fire 🔥 ⚡</p>\n<p>Heart ❤️</p>"),
    ("cta.jsx", '<a href="/x">Learn more</a>\n<button class="b">  Click here </button>\n<a>Get started free</a>\n<a>Get Started</a>'),
    ("proof.svelte", "<p>Loved by 1,200 happy developers</p>\n<p>10,000% ROI guaranteed</p>\n<p>0.0001 ms latency</p>"),
    ("eyebrow.astro", "<span>>SYSTEM // ONLINE<</span>\n<p class=x>AI NATIVE // BUILT FOR SCALE</p>"),
    ("cadence.htm", "<p>In today's fast-paced market</p>\n<p>Whether you're a startup or an enterprise</p>\n<p>Take your sales team to the next level</p>"),
    ("ignore.html", "<p>Supercharge your day</p> <!-- slop-audit-ignore -->\n<p>Supercharge your night</p>"),
    ("crlf.html", "<p>Cutting-edge</p>\r\n<p>John Doe</p>\r\n<p>fine</p>"),
    ("multi.html", "<p>Game-changing, next-generation, cutting-edge ✨ Acme Corp</p>"),
    ("nbsp.html", "<p>Trusted by 500 teams</p>\n<a>Learn more</a>\n<a>Get started</a>"),
    ("unicode.html", "<p>Ünleash the power</p>\n<p>ÉLEVATE YOUR brand</p>\n<p>jane@example.com.br</p>"),
    ("paradigm.HTML", "<p>A Paradigm Shift</p>"),
    ("big.html", "\n".join(f"<p>Row {i}: elevate your craft, lorem ipsum, Learn more</p>" if i % 50 == 0 else f"<p>Row {i}</p>" for i in range(2000))),
    ("styles.css", "/* supercharge your css ✨ */"),
    ("allinone.jsx", "<h2>The all-in-one platform for modern teams</h2>\n<p>isn’t just a CRM</p>"),
    ("tags.tsx", "<Button>Learn more</Button>\n<a\n  href='/'>Learn more</a>"),
    ("users.html", "<p>user@example.com and USER@EXAMPLE.COM</p>\n<p>Trusted by 50+ world-class enterprises</p>"),
    ("lone.html", "<p>zero 0.000ms</p>\n<p>Trusted by teams</p>"),
]

NODE = r"""
import { auditFileContent } from %s;
let raw = ""; process.stdin.on("data", d => raw += d); process.stdin.on("end", () => {
  const out = JSON.parse(raw).map(([p, c]) => auditFileContent(p, c, { domain: "copy" })
    .map(f => ({ ruleId: f.ruleId, scannerId: f.scannerId, severity: f.severity, line: f.line, message: f.message, suggestion: f.suggestion })));
  process.stdout.write(JSON.stringify(out));
});
"""


def main(machina, unprompted):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    lint = Path(machina) / "scripts" / "slop_lint.py"
    with open(HERE / "upstream_cases.jsonl", "w", encoding="utf-8", newline="\n") as fh:
        for args, text in PROSE:
            r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(lint), *args], input=text.encode("utf-8"),
                               capture_output=True, env=env, cwd=HERE)
            fh.write(json.dumps({"source": "machina-exm/anti-slop@ea91f46", "args": args, "input": text,
                                 "output": r.stdout.decode("utf-8"), "exit": r.returncode}, ensure_ascii=False) + "\n")
    audit = (Path(unprompted) / "skills/unprompted/scripts/slop-audit.mjs").resolve().as_uri()
    js = HERE / "_rec.mjs"
    js.write_text(NODE % json.dumps(audit), encoding="utf-8")
    try:
        r = subprocess.run(["node", str(js)], input=json.dumps(COPY).encode("utf-8"), capture_output=True, check=True)
    finally:
        js.unlink()
    with open(HERE / "unprompted_cases.jsonl", "w", encoding="utf-8", newline="\n") as fh:
        for (name, content), found in zip(COPY, json.loads(r.stdout)):
            fh.write(json.dumps({"source": "mocasus/unprompted@f95fbbe", "input": {"path": name, "content": content},
                                 "output": found, "exit": 0}, ensure_ascii=False) + "\n")
    print(f"recorded {len(PROSE)} prose + {len(COPY)} copy cases")


if __name__ == "__main__":
    main(*sys.argv[1:3])
