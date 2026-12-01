# Changelog

## 0.1.0

First cut. One skill, one gate, 16 test cases.

- `pre-commit-review`: intent first, a deterministic pass over the staged diff, tests run by the
  author rather than trusted from the message, a fixed read order for the diff, a fresh-context
  reviewer contract (severity rubric, evidence rule, do-not-report list), triage verdicts, a test
  per accepted finding, and a commit message that records what was declined.
- `scripts/precommit_check.py`: secrets, credential files, focused tests, conflict markers,
  breakpoint statements, new TODOs, lockfile drift, generated paths, diff size, binaries. Exit `2`
  when nothing was staged, so an empty run is never a pass.
- `references/market-benchmarks.md`: what the public benchmarks measure, where they disagree, and a
  two-week protocol for measuring a reviewer on your own repository.
- 16 cases, one clean staged change plus one mutation per rule. The lockfile rule was narrowed
  after a pilot over two real repositories flagged a version bump as a dependency change.
