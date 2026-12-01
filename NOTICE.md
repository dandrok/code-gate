# Prior art

The idea this tool builds on — a reviewer that gets a precisely scoped context instead of the
author's conversation — was popularised by
[`obra/superpowers`](https://github.com/obra/superpowers) (MIT), whose `requesting-code-review`
skill dispatches a subagent with a SHA-pinned range. The seven-step procedure, the deterministic
gate, the severity policy, the triage verdicts and `scripts/precommit_check.py` in this repository
are original; no text or code from that project is used here.

The numbers quoted in `skills/pre-commit-review/references/market-benchmarks.md` come from:

- [Martian Code Review Bench](https://github.com/withmartian/code-review-benchmark) (MIT) —
  offline and online tracks, figures as published in October 2026.
- [GitHub ReviewBench](https://review-bench.ai) — launched 5 October 2026, 219 pull requests; the
  governance and provenance notes are from the repository's own README.
- Signal65's bug-detection study, March 2026 (vendor-partnered, labelled as such where quoted).

They are quoted, not reproduced: each figure is attributed in the file, and none of it was re-run
for this repository.

The split this tool sits in — deterministic checks fail closed, judgements never block — is the same
one [`design-gate`](https://github.com/dandrok/design-gate) makes for design reviews, and the two
repositories are deliberately shaped alike.
