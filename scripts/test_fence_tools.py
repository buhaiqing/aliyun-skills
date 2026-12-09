"""Regression tests for the fence tooling.

`scripts/audit-fence-parity.py` is the gate; `scripts/fix-fence-closers.py` is the
repair tool that runs on demand. A previous revision of the repair tool rewrote
nested inner openers and destroyed 4-backtick documents, so both directions are
pinned here: defects must be detected, and legitimate nesting must survive.

Run: python3 -m pytest scripts/test_fence_tools.py -q
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
AUDIT = REPO_ROOT / "scripts" / "audit-fence-parity.py"
FIXER = REPO_ROOT / "scripts" / "fix-fence-closers.py"

needs_pandoc = pytest.mark.skipif(
    shutil.which("pandoc") is None, reason="pandoc not installed"
)


def run(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "doc.md"
    path.write_text(body, encoding="utf-8")
    return path


def test_tagged_closer_is_reported(tmp_path: Path) -> None:
    doc = write(tmp_path, "# t\n\n```bash\necho hi\n```markdown\n\ntext\n")
    out = run(AUDIT, str(doc))
    assert out.returncode == 1
    assert "FENCE001" in out.stdout
    assert "fix:" in out.stdout


def test_unclosed_block_is_reported(tmp_path: Path) -> None:
    doc = write(tmp_path, "# t\n\n```bash\necho hi\n")
    out = run(AUDIT, str(doc))
    assert out.returncode == 1
    assert "FENCE002" in out.stdout


@needs_pandoc
def test_heading_inside_html_comment_is_not_source_structure(tmp_path: Path) -> None:
    doc = write(
        tmp_path,
        "# t\n\n<!--\n## Commented Out Heading\n-->\n\n## Live Heading\n\ntext\n",
    )
    out = run(AUDIT, str(doc))
    assert out.returncode == 0, out.stdout


@needs_pandoc
def test_tilde_fence_is_tracked_as_its_own_kind(tmp_path: Path) -> None:
    """A ``` closer must not close a ~~~ block; mixing them is a real defect."""
    doc = write(tmp_path, "# t\n\n~~~text\n####### not json\n```\n")
    out = run(AUDIT, str(doc))
    assert out.returncode == 1
    assert "FENCE002" in out.stdout


@needs_pandoc
def test_heading_with_inline_code_still_matches_render(tmp_path: Path) -> None:
    doc = write(tmp_path, "# t\n\n## 18.7 FinOps（`alicloud-aiops-ml` 试点）\n\ntext\n")
    out = run(AUDIT, str(doc))
    assert out.returncode == 0, out.stdout


@needs_pandoc
def test_echoed_title_is_not_a_swallowed_heading(tmp_path: Path) -> None:
    """A script that prints its own document title must not trip FENCE003."""
    doc = write(
        tmp_path,
        "# Report Title\n\n```bash\necho 'Report Title'\n```\n\n## Section\n\ntext\n",
    )
    out = run(AUDIT, str(doc))
    assert out.returncode == 0, out.stdout


@needs_pandoc
def test_indented_code_block_is_clean(tmp_path: Path) -> None:
    doc = write(tmp_path, "# t\n\npara\n\n    indented code\n    more\n\n## S\n\nx\n")
    out = run(AUDIT, str(doc))
    assert out.returncode == 0, out.stdout


@needs_pandoc
def test_four_backtick_wrapper_is_clean(tmp_path: Path) -> None:
    doc = write(
        tmp_path,
        "# t\n\n````markdown\n```bash\nx\n```\n````\n\n## Section Two\n\ntext\n",
    )
    out = run(AUDIT, str(doc))
    assert out.returncode == 0, out.stdout


def test_invalid_json_block_is_reported(tmp_path: Path) -> None:
    doc = write(tmp_path, '# t\n\n```json\n{"a": 1,}\n```\n')
    out = run(AUDIT, str(doc))
    assert out.returncode == 1
    assert "FENCE005" in out.stdout


def test_jsonc_comments_are_accepted(tmp_path: Path) -> None:
    doc = write(tmp_path, '# t\n\n```jsonc\n{ "a": 1, // note\n}\n```\n')
    out = run(AUDIT, str(doc))
    assert out.returncode == 0, out.stdout


def test_non_json_logs_must_not_be_tagged_json(tmp_path: Path) -> None:
    doc = write(tmp_path, '# t\n\n```json\n[14:32:01] [DIAG] x=1\n```\n')
    out = run(AUDIT, str(doc))
    assert out.returncode == 1
    assert "FENCE005" in out.stdout


def test_fixer_repairs_tagged_closer(tmp_path: Path) -> None:
    doc = write(tmp_path, "# t\n\n```bash\necho hi\n```markdown\n\n## Heading\n")
    out = run(FIXER, "--apply", str(doc))
    assert out.returncode == 0, out.stderr
    assert "```markdown" not in doc.read_text(encoding="utf-8")
    assert run(AUDIT, str(doc)).returncode == 0


@needs_pandoc
def test_fixer_leaves_nested_wrapper_untouched(tmp_path: Path) -> None:
    body = (
        "# t\n\n````markdown\n```python\nprint(1)\n```\n````\n\n"
        "```json\n{\"a\": 1}\n```\n\n## Section\n\ntext\n"
    )
    doc = write(tmp_path, body)
    before = doc.read_text(encoding="utf-8")
    out = run(FIXER, "--apply", str(doc))
    assert out.returncode == 0, out.stderr
    assert doc.read_text(encoding="utf-8") == before
    assert run(AUDIT, str(doc)).returncode == 0


def test_fixer_is_idempotent(tmp_path: Path) -> None:
    doc = write(tmp_path, "# t\n\n```bash\necho hi\n```python\n\ntail\n")
    run(FIXER, "--apply", str(doc))
    first = doc.read_text(encoding="utf-8")
    run(FIXER, "--apply", str(doc))
    assert doc.read_text(encoding="utf-8") == first


def test_fixer_check_mode_fails_when_changes_needed(tmp_path: Path) -> None:
    doc = write(tmp_path, "# t\n\n```bash\necho hi\n```python\n\ntail\n")
    out = run(FIXER, "--check", str(doc))
    assert out.returncode == 1
    assert doc.read_text(encoding="utf-8").count("```python") == 1  # untouched


@needs_pandoc
def test_heading_with_dunder_is_not_a_false_positive(tmp_path: Path) -> None:
    """``__init__.sh`` renders as ``init.sh``; the norm must not invent spaces."""
    doc = write(tmp_path, "# t\n\n### PASS T5: __init__.sh + Agents 改造\n\ntext\n")
    out = run(AUDIT, str(doc))
    assert out.returncode == 0, out.stdout


@needs_pandoc
def test_underindented_closer_inside_list_is_reported(tmp_path: Path) -> None:
    """A 3-space opener closed at column 0 leaves the block open under gfm."""
    doc = write(
        tmp_path,
        "# t\n\n1. step\n\n   ```bash\n   echo hi\n\n```\n\n   tail text\n",
    )
    out = run(AUDIT, str(doc))
    assert out.returncode == 1
    assert "FENCE006" in out.stdout


def test_fixer_reindents_closer_to_opener(tmp_path: Path) -> None:
    doc = write(tmp_path, "# t\n\n1. step\n\n   ```bash\n   echo hi\n\n```\n")
    out = run(FIXER, "--apply", str(doc))
    assert out.returncode == 0, out.stdout
    body = doc.read_text(encoding="utf-8")
    assert "\n   ```\n" in body
    assert "\n```\n" not in body


@needs_pandoc
def test_heading_with_bare_angle_bracket_is_not_a_false_positive(tmp_path: Path) -> None:
    """``mysql < file.sql`` must not be eaten as if ``< file.sql>`` were a tag."""
    doc = write(
        tmp_path,
        "# t\n\n### Example 2: `mysql < file.sql` with `DELETE FROM users;` → ABORT\n\ntext\n",
    )
    out = run(AUDIT, str(doc))
    assert out.returncode == 0, out.stdout
