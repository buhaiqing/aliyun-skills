#!/usr/bin/env python3
"""Normalize corrupted closing code fences.

Root cause
----------
A mechanical "tag every fence with a language" pass rewrote CLOSING fences
(```` ``` ```` -> ```` ```markdown ````). CommonMark closes a fenced block ONLY
with a bare closing fence, so a tagged closer leaves the block open and every
following section renders as one code block.

Rule
----
Within a file, fence lines alternate opener, closer, opener, closer, ...
The 1st, 3rd, 5th ... occurrence keeps its language tag (opener).
The 2nd, 4th, 6th ... occurrence MUST be exactly ``` (closer).

Usage
-----
    scripts/fix-fence-closers.py            # report only, no writes
    scripts/fix-fence-closers.py --apply    # rewrite closers in place
    scripts/fix-fence-closers.py --apply alicloud-foo-ops

Exit codes: 0 clean/fixed, 1 corruption remains (odd fence count), 2 usage error.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CLOSER = "```"


def fence_indent(line: str) -> int | None:
    """Return the leading-space count if ``line`` is a fenced-code line.

    CommonMark allows up to 3 leading spaces before the fence, and a list item
    may indent its fence further (the fence then belongs to that item). Failing
    to see those lines desyncs opener/closer parity and rewrites openers as
    closers, which is worse than the bug being fixed.
    """
    stripped = line.lstrip(" \t")
    if stripped.startswith(CLOSER) and len(stripped) - len(stripped.lstrip("`")) >= 3:
        return len(line) - len(stripped)
    return None


def is_fence(line: str) -> bool:
    return fence_indent(line) is not None


def fix_file(path: Path, apply: bool) -> tuple[int, bool]:
    """Return (closers_normalized, balanced)."""
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    fence_idx = [i for i, line in enumerate(lines) if is_fence(line)]
    if not fence_idx:
        return 0, True

    balanced = len(fence_idx) % 2 == 0
    changed = 0
    for order, idx in enumerate(fence_idx, start=1):
        if order % 2 == 1:
            continue  # opener — keep language tag
        indent = " " * (fence_indent(lines[idx]) or 0)
        eol = "\n" if lines[idx].endswith("\n") else ""
        if lines[idx].rstrip("\r\n") != indent + CLOSER:
            lines[idx] = indent + CLOSER + eol
            changed += 1

    if changed and apply:
        path.write_text("".join(lines), encoding="utf-8")
    return changed, balanced


def main(argv: list[str]) -> int:
    apply = "--apply" in argv
    targets = [a for a in argv[1:] if not a.startswith("-")]
    roots = [Path(t) if Path(t).is_absolute() else REPO_ROOT / t for t in targets] or [REPO_ROOT]

    files: list[Path] = []
    for root in roots:
        if root.is_file() and root.suffix == ".md":
            files.append(root)
        else:
            files.extend(sorted(p for p in root.rglob("*.md") if "node_modules" not in p.parts))

    total_changed = 0
    unbalanced = []
    for path in files:
        changed, balanced = fix_file(path, apply)
        if changed:
            total_changed += changed
            verb = "fixed" if apply else "would fix"
            print(f"{verb} {changed:>3} closer(s): {path.relative_to(REPO_ROOT)}")
        if not balanced:
            unbalanced.append(path)

    for path in unbalanced:
        print(f"WARN odd fence count (manual review): {path.relative_to(REPO_ROOT)}", file=sys.stderr)

    verb = "normalized" if apply else "would normalize"
    print(f"\n{verb} {total_changed} closing fence(s) across {len(files)} file(s)")
    if unbalanced:
        print(f"{len(unbalanced)} file(s) still unbalanced", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
