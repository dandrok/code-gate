# Review checklist by layer

The point of a fixed list is not coverage — it is that reading a diff top-to-bottom makes you read
the imports first and the migration last. These are the shapes defects actually take, per layer.
Read the layer, ask the questions, and stop when the diff stops touching that layer.

## HTTP / API hand

- New field parsed from the request body without validation, or validated in the client only.
- The collection endpoint has no limit, or a limit the caller controls.
- Error responses leak internals (stack trace, SQL, internal hostname) or return `200` with an
  error body.
- Status code says success and the body says failure.
- Idempotency: a retried `POST` creates a duplicate because nothing dedupes on a key.
- Pagination: offset-based on a mutating table (rows skipped or repeated), or a cursor that is not
  stable under inserts.
- Timeouts and size limits missing on upload/download paths.
- Backwards compatibility: a renamed field breaks existing clients, with no version bump.
- The handler does work synchronously that the caller will time out on.

## Database and migrations

- Migration adds a `NOT NULL` column without a default on a table with rows.
- Destructive step (drop column, rename, type change) in the same deployment as the code that
  depends on it — the rollback now restores code that expects the old shape.
- Index added without `CONCURRENTLY` on a large table: the write lock lasts as long as the build.
- Backfill inside the migration, on a table whose size nobody measured.
- A data migration with no idempotency: run it twice and the rows double.
- A query inside a loop (N+1) where the diff adds the loop, not the query.
- New query with no index behind its `WHERE`/`ORDER BY`; check the plan, not the schema.
- Transaction boundary widened to cover a network call.
- Soft delete added but reads never filter on it.

## Concurrency and async

- Read-then-write without a transaction, a lock, or a conditional update: two requests both pass the
  check.
- A lock with no timeout, or acquired in a different order than another path that takes two.
- Retry on a non-idempotent operation, or retry with no cap.
- `await` missing inside a loop (serial when it should be parallel, or the reverse: `Promise.all`
  over an unbounded list).
- Shared mutable state in a module-level variable or a default argument.
- An event handled as if it arrives once: webhooks, queue redelivery, at-least-once semantics.
- Time-based logic (`sleep`, `setTimeout`) where a signal or a polling check belongs.
- Cache keyed on the wrong thing (user, tenant, locale) or never invalidated on write.

## Authentication and authorisation

- Route-level auth only: the new endpoint is authenticated, and the object it reads belongs to
  whoever passed the id.
- A permission check that reads the role from the request body rather than the session.
- Admin check copy-pasted from a path where the caller was already verified.
- Token, session, or key comparison that is not constant-time for a secret.
- A new role or flag that defaults to permissive.
- Impersonation, sharing, or "view as" path that widens who can read what.
- Signed URL, webhook, or callback with no expiry or no signature verification.

## Frontend / UI state

- `innerHTML`/`dangerouslySetInnerHTML` with anything the user or a server controls.
- A URL parameter echoed into the DOM or into a redirect.
- Optimistic update with no rollback when the request fails.
- Effect that depends on an object identity recreated every render: request loop.
- Loading state that never clears on error (spinner forever), or an error state that never clears on
  retry.
- List keyed by index while the list is reordered.
- Focus, scroll or selection lost because the element is remounted.
- New text hardcoded in one language in a localised app.

## CLI and configuration

- A new flag whose default changes existing behaviour silently.
- Config read from a path relative to `cwd` when the tool can be invoked from anywhere.
- Exit code `0` on failure, or a non-zero used for "found something" and "could not run" (a hook
  cannot tell them apart, and learns to ignore both).
- Secrets offered on the command line (visible in `ps` and shell history).
- Destructive operation with no `--dry-run` and no confirmation.
- Output written to stdout when it is an error, breaking pipelines that parse stdout.
- Version pin or minimum runtime bumped without noting it in `CHANGELOG`.

## Files, parsing and data

- Path built by concatenation from user input (traversal), or a symlink followed during a copy.
- Whole file read into memory when it can be streamed; no size limit on upload.
- Encoding assumed: `open()` without `encoding=` on text, bytes treated as UTF-8 blindly.
- CSV/JSON parsing that assumes shape: a missing key raises where it should default.
- Time zone: `datetime.now()` where UTC is required, or a date string parsed with the local zone.
- Floating point for money.
- Rounding applied once, in the display layer, on a value that is summed elsewhere.

## CI, shell and infrastructure

- `${{ ... }}` interpolated into a `run:` block: the value is code.
- `pull_request_target` with a checkout of the PR head.
- Workflow permissions left at default (write-all) for a job that only reads.
- Secrets printed (`set -x`, `echo $TOKEN`, `env` in a debug step).
- `curl | bash` from an unpinned URL, or a floating action tag (`@v3` vs a SHA) in a security-
  sensitive job.
- Shell script without `set -euo pipefail`, or `set -e` that swallows a failure inside an `if`.
- Temp files with predictable names, or `rm -rf` on a variable that can be empty.
- A cache key that ignores the lockfile, or one that includes it and never invalidates.

## Tests

- Asserts on the mock, not the behaviour: change the implementation and the test still passes.
- No failure case for the new branch — the diff added `if`, the test only covers the true arm.
- Time, randomness or network not controlled, so the test is flaky by construction.
- A weakened existing assertion (looser matcher, longer timeout, `.skip`) hidden in the diff.
- Snapshot updated without reading it.
- Test name describes the implementation ("calls foo twice") instead of the behaviour.
- Fixture reused across tests and mutated in one of them.

## Dependencies and supply chain

- New dependency for something the standard library or an existing dependency already does.
- Version range that admits a major upgrade silently (`^`, `*`, `latest`).
- Install script or post-install hook in a package that did not have one before.
- Lockfile changed without its manifest, or the reverse.
- A dependency added to production that is only needed by tests.
- Licence of the new dependency incompatible with the project's.

## The two questions that catch the most

1. **What happens when this fails halfway?** (network, process kill, partial write, retry)
2. **Who else calls this, and did the diff change what they get?** (grep the symbol outside the diff)
