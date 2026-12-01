# code-gate

A pre-commit review that leaves evidence: a deterministic gate first, then a reviewer held to
evidence, then a record of what you declined.

The sibling of [`design-gate`](https://github.com/dandrok/design-gate): that one proves a design
review happened before the code exists; this one proves a change was checked before it landed.

It is a personal tool, published in case it is useful. MIT, no support promised.

## What it solves

| Problem | What this does |
|---|---|
| "I reviewed it" with nothing to show | a sub-second gate over the staged diff, exit `0`/`1`, no model involved |
| An AI reviewer returns thirty comments, three of them true, so nobody reads the next review | a severity rubric, an evidence rule, and an explicit do-not-report list in the prompt |
| "Tests pass" in the commit message, from a run before the last edit | baseline vs after, counted by you, only new failures blocking |
| A finding marked "fixed" that was never reproduced | each finding gets a verdict: fix, skip with a reason, or not a bug with a reason |
| The same finding raised every round until the team mutes the bot | accepted risks live in `.precommit-ignore` or an ADR, so the list converges |

## Install

**Ask your agent.** Paste this into Claude Code, Codex, Antigravity or Hermes:

> Install https://github.com/dandrok/code-gate

<details>
<summary>Or run the installer yourself</summary>

```bash
# Hermes
hermes plugins install dandrok/code-gate --no-enable
hermes plugins enable code-gate

# Claude Code
claude plugin marketplace add dandrok/code-gate
claude plugin install code-gate@code-gate

# Codex
codex plugin marketplace add dandrok/code-gate
codex plugin add code-gate@code-gate

# any harness that reads the open skills layout
npx skills add dandrok/code-gate
```

</details>

Then, from the repo you are about to commit in:

```bash
SKILL=~/.agents/skills/code-gate/skills/pre-commit-review   # wherever it landed
python3 "$SKILL/scripts/precommit_check.py" .                # staged; or --range main..HEAD
```

## How it works

```
staged diff
  |
  |  precommit_check.py       secrets, .env, it.only, conflict markers, lockfile drift
  +-- error  --> fix, re-run
  |  warn   --> a decision, not a block
  v
tests                 baseline on the base commit, then with the change; only new failures block
  v
reviewer (fresh context, if the harness has one)   intent + diff + full changed files + rules
  v
triage                every finding: fix | skip + reason | not a bug + reason
  v
test per accepted finding        the suite grows, or the "fix" is a claim
  v
commit                explicit paths, and the skipped findings written into the message
```

The gate blocks on facts only — a credential, a `.env`, a focused test, a conflict marker. Anything
that is a judgement (a 2,000-line diff, a leftover TODO) warns and never fails the commit, because a
gate that blocks on opinions is a gate people learn to bypass with `--no-verify`, and that bypass
takes the secrets check with it.

## Layout

```
plugin.json
skills/pre-commit-review/
  SKILL.md                       the seven steps, the severity policy, the market table
  references/review-checklist.md defect shapes per layer: API, DB, concurrency, authz, CLI, CI
  references/market-benchmarks.md the numbers, why vendors disagree, how to measure a reviewer
  scripts/precommit_check.py     the deterministic gate
  tests/                         16 cases
tests/run-all.sh                 every skill's own suite, one total
```

## What is verified, and what is not

Verified by running `tests/run-all.sh` — **16/16 cases**. One clean staged change passes; every
other case seeds a single defect and asserts the gate's *message*, not just its exit code. An empty
diff exits `2`, so "nothing was reviewed" can never read as a pass.

Piloted on two real repositories, over commit ranges rather than fixtures: `flyon` (44 files, +2,332
lines) and `ai-review` (29 files, +4,313). That run found one genuine false positive in the gate
itself — a version bump in `pyproject.toml` warned about a lockfile that was already correct — which
is now fixed and covered by two of the sixteen cases. Across those ranges the gate also correctly
stayed silent on prints in CLI and benchmark code, which a naive debug rule would have flagged.

Not verified, stated plainly:

- **The reviewer prompts are not benchmarked here.** The numbers in `references/market-benchmarks.md`
  are other people's, quoted with dates; nothing in this repo measured its own recall. Expect a
  fresh-context reviewer to find a minority of real defects, and read the benchmark file before
  treating it as coverage.
- **The secret patterns are shape-based.** A credential in a format the list does not know passes.
  A dedicated scanner (`gitleaks`, `osv-scanner`) is the upgrade; this gate is the sub-second floor.
- **It does not run your tests.** Step 2 tells you how to run them and what to compare; the skill
  does not shell out to a suite it cannot know how to invoke.

## What it refuses

- **Refuses to block on judgement.** Style, naming, "consider using X" and missing docs never fail
  the commit.
- **Refuses to treat an empty diff as clean.** Exit `2` is a distinct state.
- **Refuses to flag every print.** A CLI prints; a gate that calls that a finding is muted in a
  week. Breakpoint statements (`debugger`, `breakpoint()`, `pdb.set_trace()`, `dbg!`) still fail.
- **Refuses to count a version bump as a dependency change.** `pyproject.toml`/`package.json` edits
  demand a lockfile only when a requirement actually moves.
- **Refuses to fix what it finds.** It reports; a human or an agent decides, and records why.

## Limits

- Added lines only: a pre-existing flaw in a file the change touches is invisible.
- The gate reads `git diff`, so it cannot see what was never staged.
- One skill, one opinion: it is not a security audit of a layer (that is a whole-repository read)
  and not a review of the architecture.

## Licence

MIT — see [LICENSE](LICENSE). Prior art credited in [NOTICE.md](NOTICE.md).
