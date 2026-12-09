#!/usr/bin/env python3
"""Read-only fence audit for a skill directory.

Signals that actually matter
----------------------------
FENCE001  tagged closer      A fence with an info string cannot close a block,
                             so the block swallows everything after it.
FENCE002  unclosed block     An opener with no matching bare closer.
FENCE003  swallowed heading  An ATX heading that lives *outside* every fence in
                             the source never becomes a rendered <h1>-<h6>.
FENCE004  merged blocks      pandoc renders fewer <pre> than the source declares
                             fenced pairs.
FENCE005  invalid json       A ```json body does not parse, or a ```jsonc body
                             does not parse after comments/trailing commas are
                             stripped. Readers copy these blocks verbatim.
FENCE006  under-indented     A closer indented less than its opener. Inside a
                             list the block stays open under gfm/pandoc even
                             though the source looks balanced.

FENCE003 replaces a naive ``pandoc <pre> count == fenced pairs`` comparison,
which was wrong in both directions: indented code blocks and deeper-nested
fences raise the ``<pre>`` count without corruption (clean files failed), while
the check said nothing about *which* content was lost. It also deliberately
compares against rendered <h*> rather than <pre> text, so documents whose
scripts echo their own title do not false-positive.

Usage
-----
    scripts/audit-fence-parity.py [dir|file]      # default: alicloud-sandbox-dev

Exit 0 clean, 1 findings. Every finding is one line, machine-parseable:
    <CODE> <path>:<line> — <problem>; fix: <action>
"""
from __future__ import annotations

import html
import re
import unicodedata
import subprocess
import sys
from pathlib import Path

# CommonMark fenced code block: 0-3 spaces indent, 3+ backticks, optional info
# string. For backtick fences the info string may not contain a backtick.
FENCE_RE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
HEADING_RE = re.compile(r"^ {0,3}(#{1,6}) +(.*)$")
RENDERED_HEADING_RE = re.compile(r"<h([1-6])[^>]*>(.*?)</h\1>", re.S)
# Only real HTML element tags may be stripped: a heading may legitimately contain
# a bare ``<`` (e.g. ``mysql < file.sql``), and a blanket ``<[^>]+>`` would eat the
# text from that ``<`` to the next ``>``, which is the tag that follows the code.
TAG_RE = re.compile(
    r"</?(?:a|b|code|em|strong|span|div|p|h[1-6]|li|ul|ol|table|tr|td|th|thead|"
    r"tbody|pre|br|img|blockquote|hr|sup|sub|del|ins|kbd|var|samp|figure|"
    r"figcaption|input|details|summary)\b[^>]*>"
)
LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
TARGET = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("alicloud-sandbox-dev")

# Headings shorter than this are too generic to match reliably across surfaces.
MIN_HEADING_CHARS = 4
SKIP_DIRS = {"node_modules", ".git", ".pytest_cache", "__pycache__",
             ".runtime", ".venv", "build", "dist", ".codegraph"}


def strip_jsonc(text: str) -> str:
    """Remove // and /* */ comments and trailing commas, string-aware."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_str = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        out.append(ch)
        i += 1
    return re.sub(r",(\s*[\]}])", r"\1", "".join(out))


def check_json_body(tag: str, body: str) -> str | None:
    """Return an error string when a json/jsonc body does not parse."""
    import json

    if tag == "jsonc":
        body = strip_jsonc(body)
    try:
        json.loads(body)
    except json.JSONDecodeError as exc:
        return f"{exc.msg} at line {exc.lineno} column {exc.colno}"
    return None


def render(path: Path) -> str | None:
    try:
        out = subprocess.run(
            ["pandoc", "-f", "gfm", str(path), "-t", "html"],
            capture_output=True, text=True, timeout=60, check=False,
        )
    except FileNotFoundError:
        return None
    return out.stdout


def norm(text: str) -> str:
    """Normalize for cross-surface comparison: markup stripped, whitespace folded.

    Inline tags are removed WITHOUT inserting a space: pandoc wraps ``code`` in
    <code>, so inserting a space would turn ``（`x`）`` into ``（ x ）`` and every
    heading containing inline code would look swallowed.
    """
    text = LINK_RE.sub(r"\1", text)
    # Markup chars can only appear as markup on the source side (the render side
    # has them resolved to tags), so drop them on BOTH sides. ``_`` must not
    # become a space: ``__init__`` renders as ``init``, not `` init ``.
    text = text.replace("`", "").replace("*", "").replace("_", "")
    text = re.sub(r"[\ufe0e\ufe0f\u200b\u200c\u200d\ufeff]", "", text)
    # Unescape BEFORE tag stripping so a literal ``<region>`` in source and its
    # ``&lt;region&gt;`` counterpart in the render are both treated as text.
    text = TAG_RE.sub("", html.unescape(text))
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


def audit(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    findings: list[str] = []
    blocks = 0
    open_run = 0
    open_char = ""
    open_indent = 0
    open_line = 0
    open_tag = ""
    open_body: list[str] = []
    outside_headings: list[tuple[int, str]] = []
    in_comment = False

    for i, line in enumerate(lines):
        m = FENCE_RE.match(line)
        if open_run:
            # Inside a block only a bare run of the SAME char, >= the opener,
            # closes it. A ~~~ block is not closed by ``` and vice versa.
            same = m is not None and m.group(2)[0] == open_char
            if same and len(m.group(2)) >= open_run:
                indent = len(m.group(1))
                if indent < open_indent:
                    findings.append(
                        f"FENCE006 L{i + 1} — closer indented {indent} but the opener at L{open_line}"
                        f" is indented {open_indent}; inside a list this leaves the block open"
                        " (pandoc/gfm swallow the rest); fix: indent the closer like the opener"
                    )
                    blocks += 1
                    open_run = 0
                    continue
                if m.group(3).strip():
                    findings.append(
                        f"FENCE001 L{i + 1} — tagged closer {line.strip()!r} cannot close a block"
                        f" (the block swallows what follows); fix: rewrite it to a bare fence"
                    )
                else:
                    if open_tag in ("json", "jsonc"):
                        err = check_json_body(open_tag, "\n".join(open_body))
                        if err:
                            findings.append(
                                f"FENCE005 L{open_line} — ```{open_tag} body does not parse ({err});"
                                " fix: make it valid JSON, or relabel to ```text if it is not JSON"
                            )
                    blocks += 1
                    open_run = 0
                continue
            open_body.append(line)
            continue
        # Opener: a backtick fence may not carry a backtick in its info string.
        if m and (m.group(2)[0] == "~" or "`" not in m.group(3)):
            open_run = len(m.group(2))
            open_char = m.group(2)[0]
            open_indent = len(m.group(1))
            open_line = i + 1
            open_tag = m.group(3).strip().lower()
            open_body = []
            continue
        # Headings inside HTML comments are not document structure.
        if in_comment:
            if "-->" in line:
                in_comment = False
            continue
        if "<!--" in line:
            in_comment = "-->" not in line.split("<!--", 1)[1]
            if in_comment:
                continue
        h = HEADING_RE.match(line)
        if h:
            outside_headings.append((i + 1, norm(h.group(2))))

    if open_run:
        findings.append(
            f"FENCE002 L{open_line} — block never closes;"
            " fix: add a bare closer, or delete the opener if it is a stray"
        )

    page = render(path)
    if page is not None:
        rendered = {norm(m.group(2)) for m in RENDERED_HEADING_RE.finditer(page)}
        for lineno, text in outside_headings:
            if len(text) < MIN_HEADING_CHARS or text in rendered:
                continue
            findings.append(
                f"FENCE003 L{lineno} — source heading {text!r} has no rendered heading"
                " (code block swallowed it); fix: close the block that starts above it"
            )
        pre_count = page.count("<pre")
        if pre_count < blocks:
            findings.append(
                f"FENCE004 — {blocks} fenced pair(s) but only {pre_count} rendered <pre>;"
                " fix: a closer is missing or tagged"
            )

    return findings


def main() -> int:
    files = (
        sorted(p for p in TARGET.rglob("*.md") if not SKIP_DIRS.intersection(p.parts))
        if TARGET.is_dir()
        else [TARGET]
    )
    bad = 0
    by_code: dict[str, int] = {}
    for path in files:
        findings = audit(path)
        if not findings:
            continue
        bad += 1
        print(f"FAIL {path}")
        for f in findings:
            code = f.split()[0]
            by_code[code] = by_code.get(code, 0) + 1
            print(f"  {f}")
    summary = " ".join(f"{k}={v}" for k, v in sorted(by_code.items())) or "none"
    print(f"\n{bad}/{len(files)} file(s) with findings; findings: {summary}")
    return 1 if bad else 0


if __name__ == "__main__":
    print(f"path={TARGET}", file=sys.stderr) if not TARGET.exists() else None
    sys.exit(main())
