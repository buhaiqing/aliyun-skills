#!/usr/bin/env python3
"""Regression tests for scripts/check_py310_compat.py.

The gate is a HARD GATE in CI (Python 3.10). These tests pin the
datetime.UTC / datetime.UTC-import forms that break on 3.10.

Run: python3 -m pytest scripts/test_py310_compat.py -v --tb=short
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_py310_compat


class Py310CompatScanFileTest(unittest.TestCase):
    def _scan(self, content: str) -> list[tuple[int, str, str]]:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "sample.py"
            path.write_text(content, encoding="utf-8")
            return check_py310_compat.scan_file(path)

    def test_import_utc_flagged(self) -> None:
        hits = self._scan("from datetime import UTC, datetime\n")
        self.assertTrue(hits)

    def test_datetime_now_utc_flagged(self) -> None:
        hits = self._scan("datetime.now(UTC)\n")
        self.assertTrue(hits)

    def test_timezone_utc_not_flagged(self) -> None:
        hits = self._scan(
            "from datetime import datetime, timezone\n"
            "datetime.now(timezone.utc)\n"
        )
        self.assertEqual(hits, [])

    def test_indented_import_utc_flagged(self) -> None:
        hits = self._scan("def f():\n    from datetime import UTC\n")
        self.assertTrue(hits)

    def test_try_except_shim_flagged(self) -> None:
        hits = self._scan(
            "try:\n"
            "    from datetime import UTC\n"
            "except ImportError:\n"
            "    UTC = timezone.utc\n"
        )
        self.assertTrue(hits)


if __name__ == "__main__":
    unittest.main()
