#!/usr/bin/env python3
"""Normalize corrupted closing code fences.

Root cause
----------
A mechanical "tag every fence with a language" pass rewrote CLOSING fences
(```` ``` ```` -> ```` ```markdown ````). CommonMark closes a fenced block ONLY
with a bare closing fence, so a tagged closer leaves the block open and every
following section renders as one code block.

Rule (CommonMark walk, not line alternation)
-------------------------------------------
Track whether a block is open and how long its opener run is:

- Outside a block, a line of 3+ backticks whose info string holds no backtick
  opens a block of that run length.
- Inside a block, only a bare run >= the opener run length closes it. Anything
  shorter is content (this is what makes 4-backtick wrappers around 3-backtick
  examples work) and is never touched.
- Inside a block, a *tagged* run >= the opener run length is the corruption:
  rewrite it to a bare fence at the same indent, which also closes the block.

A naive "every other fence line is a closer" rule silently rewrites nested
inner openers and destroys those documents; that bug is why this file walks
state instead of counting.

Usage
-----
    scripts/fix-fence-closers.py            # report only, no writes
    scripts/fix-fence-closers.py --apply    # rewrite closers in place
    scripts/fix-fence-closers.py --apply alicloud-foo-ops

Exit codes: 0 clean/fixed, 1 corruption remains (odd fence count or --check
found changes), 2 usage error.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
# CommonMark fenced code block: 0-3 spaces indent, 3+ backticks, optional info.
# For backtick fences the info string may not contain a backtick.
FENCE_RE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")


def fix_file(path: Path, apply: bool) -> tuple[int, bool]:
    """Return (closers_normalized, balanced)."""
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    changed = 0
    open_run = 0
    open_char = ""
    open_indent = 0
    open_line = 0
    unbalanced_lines: list[int] = []

    for i, line in enumerate(lines):
        body = line.rstrip("\r\n")
        m = FENCE_RE.match(body)
        if open_run:
            same = m is not None and m.group(2)[0] == open_char
            if not same or len(m.group(2)) < open_run:
                continue  # shorter/different fence inside a wrapper: content
            indent = len(m.group(1))
            eol = line[len(body):]
            if not m.group(3).strip():
                if indent == open_indent:
                    open_run = 0  # legitimate bare closer, keep as-is
                    continue
                # Under-indented closer leaves the block open inside a list.
                lines[i] = " " * open_indent + open_char * len(m.group(2)) + eol
                changed += 1
                open_run = 0
                continue
            lines[i] = " " * open_indent + open_char * 3 + eol
            changed += 1
            open_run = 0
            continue
        if m and (m.group(2)[0] == "~" or "`" not in m.group(3)):
            open_run = len(m.group(2))
            open_char = m.group(2)[0]
            open_indent = len(m.group(1))
            open_line = i + 1

    if open_run:
        unbalanced_lines.append(open_line)

    if changed and apply:
        path.write_text("".join(lines), encoding="utf-8")
    if unbalanced_lines:
        print(
            f"WARN unclosed block opened at L{unbalanced_lines[0]}: "
            f"{path.relative_to(REPO_ROOT) if path.is_relative_to(REPO_ROOT) else path}",
            file=sys.stderr,
        )
    return changed, not unbalanced_lines


def main(argv: list[str]) -> int:
    apply = "--apply" in argv
    check = "--check" in argv
    targets = [a for a in argv[1:] if not a.startswith("-")]
    roots = [Path(t) if Path(t).is_absolute() else REPO_ROOT / t for t in targets] or [REPO_ROOT]

    files: list[Path] = []
    for root in roots:
        if not root.exists():
            print(f"error: no such path: {root}", file=sys.stderr)
            return 2
        if root.is_file() and root.suffix == ".md":
            files.append(root)
        else:
            files.extend(sorted(p for p in root.rglob("*.md") if "node_modules" not in p.parts))

    total_changed = 0
    unbalanced = 0
    for path in files:
        changed, balanced = fix_file(path, apply)
        if changed:
            total_changed += changed
            verb = "fixed" if apply else "would fix"
            rel = path.relative_to(REPO_ROOT) if path.is_relative_to(REPO_ROOT) else path
            print(f"{verb} {changed:>3} closer(s): {rel}")
        if not balanced:
            unbalanced += 1

    verb = "normalized" if apply else "would normalize"
    print(f"\n{verb} {total_changed} closing fence(s) across {len(files)} file(s)")
    if unbalanced:
        print(f"{unbalanced} file(s) still unbalanced", file=sys.stderr)
        return 1
    if check and total_changed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
