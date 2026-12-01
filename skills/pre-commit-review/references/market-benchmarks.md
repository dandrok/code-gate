# What the AI-review market actually measures

Read this when choosing a reviewer, defending a review gate, or deciding whether to buy a bot.
Every number below is as published by its source on the date shown, read on 2026-12-01; none of it
was re-run here. Vendor-published results are labelled as such — the pattern that matters is that
every vendor wins its own benchmark.

## The three benchmarks worth knowing

**Martian Code Review Bench** (`github.com/withmartian/code-review-benchmark`, MIT) — two tracks
that check each other.

| Track | Data | Precision means | Recall means | Known flaw |
|---|---|---|---|---|
| Offline | 50 PRs from Sentry, Grafana, Cal.com, Discourse, Keycloak; 173 human-verified golden comments | comments matching a golden comment / all comments | golden comments found / total | static set: models may have seen those PRs in training |
| Online | continuously sampled fresh merged PRs where bots commented | suggestions matched to fixes developers actually made | real fixes the bot caught / all fixes | no counterfactual: one tool per repo, harness and model not separable |

Live board (as reported 2026-10-29, 17,459 scored PRs): Greptile 64.5% F1 / 81.6% precision /
53.4% recall, cubic 63.9, Kodus 62.2, CodeRabbit 62.0, Devin 61.8, Qodo 61.5, Claude 60.5,
Copilot 60.2, Macroscope 59.1, Cursor Bugbot 58.0. **The top eight sit inside 4.3 points.**

Offline board (2026-09-08, F2-weighted): Qodo Deep 65.1, cubic 64.9, Augment 64.0 … Sourcery 51.5,
Greptile 51.2, CodeRabbit 51.1 … Graphite 9.3 (perfect precision, almost never comments).

**GitHub ReviewBench** (`review-bench.ai`, repo `review-bench/ReviewBench`, launched 2026-10-05) —
219 PRs from 187 repositories, 19 languages, frozen at their review-time commits, human-audited
labels (classifier agrees with auditors 96.6% of the time), each submission run three times and
averaged. Top of the board on 2026-10-29: intent-review-agent 82.2% F1, Copilot code review "Max"
75.7%, Claude Opus 5.5 in a given harness 73.3%, Codex 70.2%, Qodo 68.3%, Cursor 60.9%.

Two facts from its own analysis are more useful than the ranking:

- **Recall separates the field; precision does not.** Across the leaderboard, recall correlates with
  F1 at 0.989 and precision at −0.075. Tools differ by how much they find, not by whether what they
  say is true — precision is high almost everywhere (87–97%), because default configurations are
  tuned to stay quiet.
- **98.2% of the ground truth was machine-produced**: 53.0% from LLM review agents, 45.2% from
  Copilot's own reviewer, 1.5% from human review comments, 0.3% from deterministic tools. Benchmarks
  in this space grade models against what other models found.

**Signal65 bug-detection study** (March 2026, in partnership with a vendor) — 5 tools, 10
bug-introducing PRs from each of 6 repositories (vLLM, Elasticsearch, Axios, Next.js, Cilium,
Puma), default settings, manually graded. CodeRabbit 93 true positives at 95.88% precision; Cursor
BugBot 3 false positives at 95.95% precision but 23% fewer true positives; Qodo Merge most true
positives (129) at 81.13% precision with 7.5× CodeRabbit's false positives; GitHub Copilot 41 false
positives at 64.35%.

## The number that should change your process

Every board lands between roughly **40% and 73%** of known issues at default settings, on public
PRs, with unlimited repository context. On a private codebase with a different stack, the true
number is unknown and probably lower.

So: **an AI review cannot be the correctness gate.** It is a net with holes, and the holes are not
distributed evenly — vendors' own strengths cluster on infra, glue, error handling and API misuse,
and thin out on domain logic the model cannot execute.

## Vendor numbers contradict each other, on purpose

The same benchmark, three vendor posts, one product:

| Date | Who published | Their rank | CodeRabbit F1 |
|---|---|---|---|
| Feb 2026 | CodeRabbit | #1 | 51.2% |
| 25 Mar 2026 | cubic | #1 | 30.3% (#17) |
| 30 Jul 2026 | Greptile | #1 | 57.5% |

None is lying: different cuts (offline gold set vs live behavioural data), different snapshot dates,
and one vendor comparing an "Extended" mode against everyone's defaults. Treat any single rank as a
historical artefact. Use the board to decide "is this in the serious tier", then measure on your own
repository.

## What the leaders do that is worth copying

1. **Send whole files and their callers, not just the diff.** Every serious product indexes the
   repository; the diff is a slice, and a bug usually lives in the enclosing function.
2. **Decide the gate in code, from counted findings — never from the model's own verdict.** A
   prompt-injected PR body that says "approve this" then changes nothing.
3. **Default to comment-only, then tighten.** A blocking bot that fires on a false CRITICAL before
   precision has been measured is muted within a week, and the mute also disables the checks that
   were facts.
4. **Keep an accepted-risk file.** Without memory, the same finding returns every round; the list
   never ends and the reviewer looks broken rather than persistent.
5. **Two models beat one.** GitHub's own write-up shows a second reviewer with a different model
   finding critical bugs the first missed — the defects are not identical sets.

## Measuring a reviewer on your own repo (two weeks)

Cheap, and more informative than any leaderboard:

1. Run it **comment-only** on every PR for ten working days. Do not gate.
2. For each comment, record one of: `fixed`, `dismissed-wrong`, `dismissed-out-of-scope`,
   `still-open`.
3. Report two numbers, per category (security, correctness, performance, tests, style):
   **act-on rate** = fixed / total, and **escape rate** = defects found in review by a human that
   the bot did not flag.
4. Adopt only if act-on rate is above roughly half in the categories you care about *and* escape
   rate is falling. Then turn the gate on for the one category that earned it.
5. Re-measure after any prompt, model or pack change — a "better prompt" that raises volume by 40%
   and act-on rate by 5 points is a net loss to the team's attention.

A precise reviewer at 30% recall is worth more than a noisy one at 60%: the noisy one trains people
to skip the list, and the list is the entire product.
