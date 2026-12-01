#!/usr/bin/env python3
"""Deterministic pre-commit gate.

Runs before any human or model reads the diff. Only facts, no opinions: a hit
here is something a machine can prove, so it can block a commit without
teaching the author to bypass the hook.

  ERROR  committed credential or private-key block
  ERROR  credential file staged (.env, *.pem, id_rsa, ...)
  ERROR  focused or disabled test shipped (it.only, fit, t.Skip, ...)
  ERROR  merge-conflict marker in the added lines
  WARN   debug statement left in (console.log, breakpoint(), dbg!, ...)
  WARN   new TODO / FIXME / XXX
  WARN   lockfile changed without its manifest (or the reverse)
  WARN   generated or vendored file edited by hand
  WARN   diff too large to review in one pass
  WARN   binary or very large file added

Exit codes are the contract:
  0  reviewed, nothing blocking   (warnings allowed unless --strict)
  1  reviewed, at least one error (or any finding with --strict)
  2  nothing to review — never treat as a pass

Usage:
    python3 precommit_check.py [REPO]                 # staged changes
    python3 precommit_check.py [REPO] --range main..HEAD --strict --json

No third-party dependencies; needs git on PATH.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

MAX_DIFF_LINES = 400          # above this, a review is a skim
MAX_DIFF_FILES = 20
MAX_FILE_BYTES = 1_000_000

SECRET_PATTERNS = [
    ("aws access key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("github token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("openai-style key", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}")),
    ("slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("google api key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}")),
    ("private key block", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
]

GENERIC_ASSIGNMENT = re.compile(
    r"""(?ix)
    \b(api[_-]?key|apikey|secret|client[_-]?secret|password|passwd|token|auth[_-]?token)
    \b\s*[:=]\s*
    (['"])(?P<value>[^'"\n]{8,})\2
    """
)
PLACEHOLDER = re.compile(
    r"(?i)(example|sample|dummy|placeholder|your[_-]|xxx|changeme|redacted|<[a-z_-]+>|\$\{|os\.environ|process\.env|getenv)"
)

SENSITIVE_FILE = re.compile(
    r"(?i)(^|/)(\.env(\.[\w-]+)?|id_rsa|id_ed25519|id_ecdsa|.*\.pem|.*\.p12|.*\.pfx|\.npmrc|\.pypirc|credentials(\.json)?|secrets?\.(ya?ml|json|toml))$"
)
SENSITIVE_FILE_ALLOW = re.compile(r"(?i)(\.env\.(example|sample|template)|secrets?\.(example|sample))$")

FOCUSED_TEST = re.compile(
    r"(\.only\s*\(|\bf(it|describe)\(\s*['\"`]|@pytest\.mark\.(only|focus)\b|"
    r"\b(it|test|describe)\.only\b|\bfocus:\s*true)"
)
SKIPPED_TEST = re.compile(r"(@(?:unittest\.)?skip\b(?!If)|@pytest\.mark\.skip\b|\bx(it|describe)\(|\bt\.Skip\(|\b(test|it)\.skip\()")

CONFLICT_MARKER = re.compile(r"^(<{7}|>{7})( |$)|^={7}$")

# A print is how a CLI talks, so prints are left to the reviewer. These forms are
# never intentional in committed code.
DEBUG = re.compile(
    r"(\bdebugger\s*;?\s*$|\bbreakpoint\(\)|\bpdb\.set_trace\(\)|\bbinding\.pry\b|"
    r"\bdbg!\(|\bvar_dump\(|\bconsole\.trace\(|\bdd\()"
)
TODO = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b")

LOCKFILES = {
    "package-lock.json": ("package.json",),
    "yarn.lock": ("package.json",),
    "pnpm-lock.yaml": ("package.json",),
    "bun.lockb": ("package.json",),
    "poetry.lock": ("pyproject.toml",),
    "pdm.lock": ("pyproject.toml",),
    "uv.lock": ("pyproject.toml",),
    "Cargo.lock": ("Cargo.toml",),
    "go.sum": ("go.mod",),
    "Gemfile.lock": ("Gemfile",),
    "composer.lock": ("composer.json",),
}
GENERATED = re.compile(
    r"(?i)(^|/)(dist|build|out|coverage|vendor|node_modules)/|\.min\.(js|css)$|\.bundle\.js$|(^|/)__snapshots__/"
)



META_KEYS = re.compile(
    r"^\s*[\"']?(version|name|description|authors?|license|readme|python|requires-python|"
    r"edition|rust-version|homepage|repository|keywords|classifiers|scripts|entry|module|main)\b",
    re.I,
)
DEP_MARKERS = re.compile(
    r"(?i)(dependenc|dev-dependenc|peer-dependenc|optional-dependenc|requires|\[tool\.poetry\.(dev-)?dependencies\]|resolved|lockfileVersion)"
)


def dependency_changed(lines) -> bool:
    """A manifest edit only needs a lockfile when it moves a dependency."""
    for _, content in lines:
        if DEP_MARKERS.search(content):
            return True
        if META_KEYS.match(content):
            continue
        if re.match(r"^\s*[\"']?[A-Za-z0-9_.@/-]+[\"']?\s*[:=]\s*[\"']?[\^~<>=]*\d", content):
            return True
    return False


class Finding:
    __slots__ = ("severity", "path", "line", "rule", "message")

    def __init__(self, severity, path, line, rule, message):
        self.severity, self.path, self.line, self.rule, self.message = severity, path, line, rule, message

    def text(self):
        where = f"{self.path}:{self.line}" if self.line else self.path
        return f"{self.severity.upper():5} {where}  [{self.rule}] {self.message}"

    def as_dict(self):
        return {"severity": self.severity, "path": self.path, "line": self.line,
                "rule": self.rule, "message": self.message}


def git(repo, *args, check=False):
    proc = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc


def parse_diff(text):
    """Return ({path: [(new_line, content)]}, {path: file facts})."""
    added: dict[str, list[tuple[int, str]]] = {}
    facts: dict[str, dict] = {}
    path = None
    new_line = 0
    for raw in text.splitlines():
        if raw.startswith("diff --git "):
            path = None
            continue
        if raw.startswith("new file mode"):
            if path is None:
                pending_new = True
            continue
        if raw.startswith("+++ "):
            target = raw[4:].strip()
            if target == "/dev/null":
                path = None
                continue
            path = target[2:] if target.startswith("b/") else target
            added.setdefault(path, [])
            facts.setdefault(path, {"new": False, "binary": False})
            continue
        if raw.startswith("Binary files ") or raw.startswith("GIT binary patch"):
            if path:
                facts[path]["binary"] = True
            continue
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw)
        if m:
            new_line = int(m.group(1))
            continue
        if path is None:
            continue
        if raw.startswith("+"):
            added[path].append((new_line, raw[1:]))
            new_line += 1
        elif raw.startswith(" ") or raw == "":
            new_line += 1
    return added, facts


def check(repo, added, facts, findings):
    files = sorted(added)
    total_added = sum(len(v) for v in added.values())

    if total_added > MAX_DIFF_LINES or len(files) > MAX_DIFF_FILES:
        findings.append(Finding(
            "warn", "(diff)", 0, "diff-size",
            f"{len(files)} file(s), +{total_added} line(s) — review in slices, one concern per commit",
        ))

    for path in files:
        lines = added[path]
        base = os.path.basename(path)

        if SENSITIVE_FILE.search(path) and not SENSITIVE_FILE_ALLOW.search(path):
            findings.append(Finding("error", path, 0, "credential-file",
                                    "credential-shaped file is staged; commit a .example instead"))

        full = os.path.join(repo, path)
        if os.path.isfile(full):
            size = os.path.getsize(full)
            if size > MAX_FILE_BYTES:
                findings.append(Finding("warn", path, 0, "large-file",
                                        f"{size // 1024} KiB — is this an artifact that belongs in storage?"))
        if facts.get(path, {}).get("binary"):
            findings.append(Finding("warn", path, 0, "binary",
                                    "binary file in the diff: reviews cannot read it, and it never shrinks the repo"))

        for number, content in lines:
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(content):
                    findings.append(Finding("error", path, number, "secret",
                                            f"{label} committed in the clear"))
                    break

            generic = GENERIC_ASSIGNMENT.search(content)
            if generic and not PLACEHOLDER.search(generic.group("value")):
                findings.append(Finding("error", path, number, "secret",
                                        f"hardcoded {generic.group(1)} — read it from the environment"))

            if FOCUSED_TEST.search(content):
                findings.append(Finding("error", path, number, "focused-test",
                                        "focused test: the rest of the suite silently stops running"))
            elif SKIPPED_TEST.search(content):
                findings.append(Finding("warn", path, number, "skipped-test",
                                        "test disabled in this change — say why in the message or delete it"))

            if CONFLICT_MARKER.match(content):
                findings.append(Finding("error", path, number, "conflict-marker",
                                        "merge-conflict marker committed"))

            if DEBUG.search(content):
                findings.append(Finding("warn", path, number, "debug",
                                        "debug statement left in the change"))

            todo = TODO.search(content)
            if todo and not re.search(r"(?i)#\s*(noqa|type:\s*ignore)|allowlist", content):
                findings.append(Finding("warn", path, number, "todo",
                                        f"new {todo.group(1)} in the diff — finish it or file it"))

        if GENERATED.search(path):
            findings.append(Finding("warn", path, 0, "generated",
                                    "generated or vendored path edited by hand — edit the source"))

        if base in LOCKFILES:
            manifests = LOCKFILES[base]
            if not any(m in files for m in manifests):
                findings.append(Finding("warn", path, 0, "lockfile",
                                        f"{base} changed without {', '.join(manifests)} in the same diff"))

    for base, manifests in LOCKFILES.items():
        # Only a lockfile this repo actually uses can go stale: a Python repo is
        # not missing yarn.lock.
        if base not in added and not os.path.isfile(os.path.join(repo, base)):
            continue
        for manifest in manifests:
            if manifest in added and base not in added and dependency_changed(added[manifest]):
                findings.append(Finding("warn", manifest, 0, "lockfile",
                                        f"{manifest} moved a dependency but {base} was not regenerated"))


def main(argv):
    parser = argparse.ArgumentParser(description="Deterministic pre-commit gate for a staged diff.")
    parser.add_argument("repo", nargs="?", default=".", help="repository path (default: .)")
    parser.add_argument("--range", default=None, help="git range to review, e.g. origin/main..HEAD (default: staged)")
    parser.add_argument("--strict", action="store_true", help="warnings count as failures")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--ignore", action="append", default=[], metavar="REGEX",
                        help="suppress findings whose rendered line matches (repeatable)")
    parser.add_argument("--max-findings", type=int, default=40)
    args = parser.parse_args(argv)

    repo = os.path.abspath(args.repo)
    if git(repo, "rev-parse", "--git-dir").returncode != 0:
        print(f"not a git repository: {repo}", file=sys.stderr)
        return 2

    if args.range:
        diff_args = ["diff", args.range, "--unified=0", "--no-color", "--no-ext-diff"]
    else:
        diff_args = ["diff", "--cached", "--unified=0", "--no-color", "--no-ext-diff"]

    proc = git(repo, *diff_args)
    if proc.returncode != 0:
        print(f"git diff failed: {proc.stderr.strip()}", file=sys.stderr)
        return 2

    added, facts = parse_diff(proc.stdout)
    total_added = sum(len(v) for v in added.values())
    if not added or total_added == 0:
        print("nothing to review: the diff has no added lines", file=sys.stderr)
        return 2

    findings: list[Finding] = []
    check(repo, added, facts, findings)

    patterns = list(args.ignore)
    ignore_file = os.path.join(repo, ".precommit-ignore")
    if os.path.isfile(ignore_file):
        with open(ignore_file, encoding="utf-8", errors="replace") as handle:
            patterns += [ln.strip() for ln in handle if ln.strip() and not ln.startswith("#")]
    compiled = [re.compile(p) for p in patterns]
    if compiled:
        kept = []
        for finding in findings:
            if any(p.search(finding.text()) for p in compiled):
                continue
            kept.append(finding)
        findings = kept

    errors = [f for f in findings if f.severity == "error"]
    warnings = [f for f in findings if f.severity == "warn"]
    findings.sort(key=lambda f: (f.severity != "error", f.path, f.line))
    failed = bool(errors) or (args.strict and bool(warnings))

    if args.json:
        print(json.dumps({
            "repo": repo,
            "range": args.range or "staged",
            "files": len(added),
            "added_lines": total_added,
            "errors": len(errors),
            "warnings": len(warnings),
            "findings": [f.as_dict() for f in findings],
        }, indent=2))
        return 1 if failed else 0

    print(f"reviewed: {len(added)} file(s), +{total_added} added line(s) in {(args.range or 'staged changes')}")
    for finding in findings[: args.max_findings]:
        print(finding.text())
    if len(findings) > args.max_findings:
        print(f"... {len(findings) - args.max_findings} more finding(s) not shown (raise --max-findings)")
    if not findings:
        print("clean: no credentials, no focused tests, no conflict markers, no debug leftovers")
    print(f"result: {len(errors)} error(s), {len(warnings)} warning(s) -> {'FAIL' if failed else 'PASS'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
