# Changelog

## [1.0.1] — 2026-12-01

- The lockfile rule demanded a regenerated lockfile on any manifest edit, so a version bump in
  `pyproject.toml` or `package.json` warned about a lockfile that was already correct. It now fires
  only when the added lines actually move a dependency. Found by running the gate over two real
  repos (`flyon`, `ai-review`), not by a fixture.
- Added the two cases to the suite (16 now).

## [1.0.0] — 2026-12-01

First version. Built from a market survey (Martian Code Review Bench, GitHub ReviewBench, Signal65,
`obra/superpowers`) plus the failure modes of the review skills that already exist.

- Seven steps: intent, deterministic gate, tests before reading, fixed read order, fresh-context
  reviewer contract, triage with verdicts, test-per-finding, commit with recorded skips.
- `scripts/precommit_check.py`: secrets, credential files, focused/disabled tests, conflict markers,
  breakpoint statements, new TODOs, lockfile drift, generated paths, diff size, binary and large
  files. Exit `2` when nothing was staged, so an empty run is never a pass.
- `tests/run.sh`: fourteen cases — one clean staged change plus one mutation per rule.
- `references/review-checklist.md`: defect shapes per layer.
- `references/market-benchmarks.md`: the numbers, the contradictions between vendors, and a
  two-week protocol for measuring a reviewer on a real repo.

Known limits at 1.0.0: the secret patterns are shape-based, so a key format not listed passes the
gate (a dedicated scanner such as gitleaks is the upgrade); prints are deliberately not flagged;
the gate reads added lines only, so it cannot see a pre-existing flaw in a touched file.
