<div align="center">

# deslop-lint

**Fail CI when AI-writing tells land in your docs or site copy: 117 checks from two anti-slop projects, one Python file.**

The anti-slop wave ([unprompted](https://github.com/mocasus/unprompted), [anti-slop](https://github.com/machina-exm/anti-slop), Wikipedia's *Signs of AI writing*) gave agents rules. deslop-lint turns both rule sets into one gate you can run on a whole repo.

Works with **Claude Code** and **Codex**.

[![CI](https://github.com/Dodai0419/deslop-lint/actions/workflows/ci.yml/badge.svg)](https://github.com/Dodai0419/deslop-lint/actions/workflows/ci.yml) ![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg) ![Status: prototype](https://img.shields.io/badge/status-prototype-orange.svg) ![Python 3.11](https://img.shields.io/badge/python-3.11-blue.svg) ![Dependencies: 0](https://img.shields.io/badge/dependencies-0-brightgreen.svg)

![deslop-lint --demo output](docs/demo.svg)

</div>

## Quick start

```bash
git clone https://github.com/Dodai0419/deslop-lint && cd deslop-lint
python deslop_lint.py --demo
```

```text
examples/clean-notes.md: PASS · 0 hard · 0 soft
examples/landing.html: FAIL · 4 hard · 4 soft
  [HARD] L5 (W-01 SLOP-CPY-001): Banned AI marketing cliché detected: "supercharge your". -> ...
  [HARD] L6 (W-05 SLOP-CPY-003): Raw placeholder copy (`Lorem ipsum` / `Acme Corp` / ...) detected. -> ...
examples/launch-post.md: FAIL · 9 hard · 4 soft
  [HARD] L3 (negative_parallelisms): not just a feature, but -> ...
deslop-lint: FAIL · 2 of 4 files failed · 13 hard · 8 soft
```

Point it at your own folders:

```bash
python deslop_lint.py examples/
```

It walks the folders, skips `node_modules`, `.git`, `dist`, `build` and friends, lints every `.md .mdx .txt .rst` file as prose and every `.html .htm .jsx .tsx .vue .svelte .astro` file as UI copy, prints one report and exits `1` if any file has a hard hit.

## Before and after

The same launch post, before and after a rewrite that keeps every fact (40 ms, edge cache, click data):

![launch-post.md before and after](docs/before-after.svg)

```bash
python deslop_lint.py examples/launch-post.md
python deslop_lint.py examples/launch-post-fixed.md
```

The first exits `1` with 9 hard hits; the second exits `0`.

## The problem

- **Two good rule sets, two tools, two runtimes.** anti-slop checks prose in Python; unprompted checks UI copy inside a 1,800-line Node audit. A docs-plus-site repo needs both.
- **One file per process.** anti-slop's CLI takes a single file, so linting a `docs/` folder means one Python start per file. On a 12-file folder that is 4.8 s here before any real work.
- **Slow on long pages.** anti-slop runs every one of its 107 regexes on every line, even when the word it looks for appears nowhere in the file.

## The solution

| Idea | Fixes |
|------|-------|
| **One CLI, two rule sets** | Prose files get anti-slop's 107 patterns plus its 4 document checks (em dashes, semicolons, flat rhythm, AI-word clusters). Markup files get unprompted's 6 copy checks. One exit code for CI. |
| **Folders in one process** | `python deslop_lint.py docs/ site/` lints everything in one run: 7.8x faster than calling anti-slop per file on 12 files. |
| **Skip what cannot match** | Each pattern's required word (`delv`, `tapestr`, `serves as `) is checked with a plain substring test first; patterns are run over the whole text instead of line by line. 3.8x faster on a 720-line file, same output. |
| **Same output, proven** | Single-file and stdin mode print byte-for-byte what anti-slop prints (23/23 recorded cases). Markup findings equal unprompted's `auditFileContent(..., {domain: "copy"})` (21/21 recorded cases), including its quirks. |

## What it flags

**Prose** (`.md .mdx .markdown .txt .rst`, or stdin), from anti-slop's `patterns.json`:

| Category | Severity | Example it catches |
|---|---|---|
| negative_parallelisms | hard | "not just a feature, but a promise" |
| copulative_avoidance | hard | "serves as a", "boasts a" |
| superficial_ing_tails | hard | ", highlighting the risks" |
| puffery_and_legacy | hard | "in today's fast-paced digital world", "game changer" |
| chatbot_artifacts | hard | "Let's dive in", "It's important to note that" |
| vague_attributions | hard | "Many experts say" |
| stiff_connectors | hard | "Furthermore," at the start of a sentence |
| pangram_ai_vocabulary | hard | delve, tapestry, meticulous, robust, seamless |
| pangram_soft_vocabulary | soft | leverage, harness, navigate (hard when 3+ cluster in a short text) |
| rule_of_three_triads | soft | "fast, simple, and reliable" |
| em_dash_overuse | hard/soft | 2+ em dashes, or more than 6 per 1,000 words |
| semicolon_tell, monotone_rhythm | soft | semicolons; sentences all the same length |

Code fences are ignored. `--voice voice-dna.json` (the [dna-extractor](https://github.com/machina-exm/dna-extractor) format) lets an author keep their own em dashes or semicolons and adds their banned words.

**UI copy** (`.html .htm .jsx .tsx .vue .svelte .astro`), from unprompted's slop audit:

| Rule | Severity | Example it catches |
|---|---|---|
| W-01 SLOP-CPY-001 | hard | "Supercharge your workflow", "next-generation", "cutting-edge" |
| W-06 SLOP-CPY-002 | hard | ✨ 🚀 ⚡ 🔥 in markup |
| W-05 SLOP-CPY-003 | hard | Lorem ipsum, Acme Corp, John Doe, john@example.com |
| W-02 SLOP-CPY-004 | soft | "Trusted by 10,000+ teams", "10,000% ROI", `PLATFORM // V2.0` eyebrows |
| W-04 SLOP-CPY-005 | soft | "isn't just a", "take your team to the next level" |
| W-03 SLOP-CPY-006 | soft | `<a>Learn more</a>`, `<button>Get started</button>` |

## Usage

```bash
python deslop_lint.py examples/clean-notes.md
python deslop_lint.py examples/launch-post.md --json
python deslop_lint.py < examples/launch-post.md
```

| Command | What it does | Exit |
|---|---|---|
| `python deslop_lint.py FILE.md` | anti-slop output for one prose file | 0 pass, 1 fail |
| `python deslop_lint.py < FILE` | same, reading stdin | 0 / 1 |
| `python deslop_lint.py DIR [DIR ...]` | one report for every prose and markup file | 0 / 1 |
| `python deslop_lint.py ... --json` | JSON report (`verdict`, `files[]`) | 0 / 1 |
| `python deslop_lint.py --demo` | lint the bundled `examples/` folder | always 0 |
| missing file or broken `--voice` JSON | one-line error on stderr | 2 |

### In CI

```yaml
- uses: actions/setup-python@v5
  with: { python-version: "3.11" }
- run: curl -sO https://raw.githubusercontent.com/Dodai0419/deslop-lint/main/deslop_lint.py && mkdir -p data && curl -s -o data/patterns.json https://raw.githubusercontent.com/Dodai0419/deslop-lint/main/data/patterns.json
- run: python deslop_lint.py docs/ src/
```

## Use with Claude Code

```bash
/plugin marketplace add Dodai0419/deslop-lint
/plugin install deslop-lint@deslop-lint
```

Then ask: "Lint docs/ and the landing page for AI-writing tells and fix every hard hit." The skill tells the agent to keep every fact, number and link while rewriting, and to re-run until `PASS`.

## Use with Codex (ChatGPT)

Plugin route (the repo ships `.codex-plugin/plugin.json` and `.agents/plugins/marketplace.json`): add this repo as a local plugin source in Codex.

Skill route:

```bash
git clone https://github.com/Dodai0419/deslop-lint && cp -r deslop-lint/skills/* ~/.codex/skills/
```

Or copy `AGENTS.md` into your project root.

## Benchmarks

Measured with `python bench/bench.py` (standard library only, about 35 s). Windows 11, Python 3.11.1, min-median of 5 runs, A/A spread of the original against itself 0.7% in that run. "Original" is `bench/reference_slop_lint.py`, a verbatim copy of anti-slop's `slop_lint.py` at `ea91f46`.

| | original (anti-slop) | deslop-lint | |
|-|-|-|-|
| one 720-line .md, warm call | 246–309 ms | 64–70 ms | 3.8x faster |
| 12 .md files from the CLI, cold (original: one process per file) | 4,770–5,022 ms | 608–674 ms | 7.8x faster |
| same output as upstream | | 23/23 recorded anti-slop cases, 21/21 recorded unprompted cases | |
| lines of code | 195 (prose only) + 1,812 (unprompted's whole audit, of which we port the copy checks) | 360 (both rule sets, CLI, folder walk) | |
| dependencies | Python / Node 18+ | Python 3.11 stdlib (CI-tested on 3.11) | |

Your numbers will differ by machine; the ratios are from one bench run. The bench asserts both linters return the same report before it times anything, and stops with `NOISY MACHINE` (exit 3) if the A/A spread is above 15% three times.

The copy checks were not benchmarked against unprompted's Node audit (different runtime, and that audit does far more than copy checks).

## How the parity is checked

- `tests/upstream_cases.jsonl`: 23 inputs (the demo, every example, empty text, one word, CJK, CRLF, U+2028 line separators, fenced code, a 720-line file, a missing file) run through anti-slop's CLI. The test runs ours the same way and compares stdout and exit code byte for byte.
- `tests/unprompted_cases.jsonl`: 21 markup files (every rule, CRLF, non-breaking spaces, `slop-audit-ignore`, a 2,000-line file, a `.css` file that must be skipped) run through unprompted's `auditFileContent`. The test compares the full finding list.
- Re-record with `python tests/record_upstream.py <anti-slop clone> <unprompted clone>`. The recordings are never edited by hand.
- unprompted's emoji rule uses a JavaScript regex without the `u` flag, so it matches UTF-16 halves: 😀 counts as an emoji crutch but 🇰🇷 does not. deslop-lint keeps that behavior on purpose so both tools agree.

## Inspired by

- [machina-exm/anti-slop](https://github.com/machina-exm/anti-slop): the prose pattern bank, document checks and voice profile support (MIT, copied with notice).
- [mocasus/unprompted](https://github.com/mocasus/unprompted): the UI-copy checks of its slop audit (MIT, ported to Python with notice).
- [Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing): the source both projects cite.

## Roadmap

- [ ] Run the prose rules on the visible text inside markup files too (opt-in, since it changes unprompted's results).
- [ ] `--changed` mode that only lints files changed since `origin/main`.
- [ ] Non-English pattern packs.

## License

MIT. Portions copyright (c) 2026 Machina and (c) 2026 mocasus; see [NOTICE](NOTICE).


## Part of the deslop series

Five small tools that catch what AI-made work looks like, each at a different stage:

| Repo | Stage | What it checks |
|---|---|---|
| [deslop-ui](https://github.com/Dodai0419/deslop-ui) | Built site on disk | AI-look signs and launch blockers in your `dist/` folder, line by line |
| **deslop-lint** (this repo) | Docs and site copy in CI | 117 AI-writing checks that fail the build |
| [deslop-zh](https://github.com/Dodai0419/deslop-zh) | Chinese drafts | AI tics per model (GPT, DeepSeek, Claude), plus proof the rewrite kept every number |
| [slop-scan](https://github.com/Dodai0419/slop-scan) | Live page in a browser | Every slop tell circled in red pen on a screenshot, with the fix |
| [slop-lock](https://github.com/Dodai0419/slop-lock) | English drafts | AI tells in a draft, then proof the rewrite kept every number, citation and link |

All tools, one install pattern: [github.com/Dodai0419](https://github.com/Dodai0419)
