---
name: deslop-lint
description: Use when writing or reviewing docs, READMEs, blog posts, release notes or landing-page markup, to find and remove AI-writing tells (negative parallelisms, puffery, chatbot phrases, AI vocabulary, em-dash overuse, marketing clichés, placeholder copy, vague CTAs) before shipping.
---

# deslop-lint

One Python file, no dependencies. Prose rules come from machina-exm/anti-slop, UI-copy rules from mocasus/unprompted.

## Run

```bash
python deslop_lint.py docs/ site/          # whole folders, one report, exit 1 on any hard hit
python deslop_lint.py draft.md             # one prose file (same output as anti-slop)
python deslop_lint.py draft.md --json      # machine-readable
python deslop_lint.py draft.md --voice voice-dna.json   # allow your own em dashes / semicolons
```

Run commands from the repository root (paths are relative to it). Exit codes: 0 PASS, 1 FAIL (a hard hit), 2 bad input.

## Workflow for the agent

1. Run the linter on the files you changed. Read every `[HARD]` line: it names the line, the rule and why.
2. Rewrite each hard hit in plain words. Keep every fact, number, name and link. Do not add new claims.
3. Treat `[SOFT]` lines as a cluster signal: fix them when three or more sit in one short file.
4. Re-run until it prints `PASS`. Never delete content just to silence the linter.
5. In markup (`.html .jsx .tsx .vue .svelte .astro`) only the visible copy rules run: banned clichés, emoji crutches, placeholder names, invented social proof, rhetorical warm-ups, vague CTAs ("Learn more").

## Limits

- English-only word lists.
- A line containing `slop-audit-ignore` is skipped in markup files (same as unprompted).
- The linter finds patterns; it does not judge whether a sentence is true.
