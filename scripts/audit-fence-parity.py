#!/usr/bin/env python3
"""Read-only fence audit for a skill directory.

Signals that actually matter:
  1. fence count even             -> every block closes
  2. every closing fence is bare  -> CommonMark closes only on a bare ``` line
  3. pandoc <pre> count == pairs  -> no block swallows the rest of the doc

Usage: scripts/audit-fence-parity.py [dir]   (default: alicloud-sandbox-dev)
Exit 0 clean, 1 findings.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

FENCE = "`" * 3
TARGET = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("alicloud-sandbox-dev")


def render_pre_count(path: Path) -> int:
    try:
        out = subprocess.run(
            ["pandoc", "-f", "gfm", str(path), "-t", "html"],
            capture_output=True, text=True, timeout=60, check=False,
        ).stdout
    except FileNotFoundError:
        return -1
    return out.count("<pre")


def audit(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    idx = [i for i, line in enumerate(lines) if line.startswith(FENCE)]
    findings: list[str] = []

    if len(idx) % 2:
        findings.append(f"odd fence count {len(idx)}: an unclosed block")

    for order, i in enumerate(idx, start=1):
        if order % 2 == 0 and lines[i].strip() != FENCE:
            findings.append(f"L{i + 1}: tagged closer {lines[i].strip()!r}")

    pairs = len(idx) // 2
    pres = render_pre_count(path)
    if pres != -1 and pres != pairs:
        findings.append(f"pandoc renders {pres} <pre> for {pairs} fenced pair(s): block swallows following content")

    return findings


def main() -> int:
    files = sorted(TARGET.rglob("*.md")) if TARGET.is_dir() else [TARGET]
    bad = 0
    for path in files:
        findings = audit(path)
        print(f"{'FAIL' if findings else 'OK  '} {path}")
        for f in findings:
            print("     " + f)
        bad += bool(findings)
    print(f"\n{bad}/{len(files)} file(s) with findings")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
