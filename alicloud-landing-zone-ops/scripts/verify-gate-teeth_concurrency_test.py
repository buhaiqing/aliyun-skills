#!/usr/bin/env python3
"""verify-gate-teeth.py 并发安全回归测试（stdlib unittest，无新依赖）。

四道断言全部针对真实行为：pristine 门禁、真实两进程、真实 sha256、目标文件字节级不变。
"""
from __future__ import annotations

import hashlib
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
HARNESS = SKILL_ROOT / "scripts" / "verify-gate-teeth.py"
TEETH_SUMMARY = "killed=8/8 survived=0 harness_error=0"
# "--AccountUid" 本身就是 account-factory.md:148 的合法原文（HEAD 即存在），
# 不能单独当残留标记；用 CASES[1].new 的完整注入串才是真实注入形态。
INJECTED_MARKER = "`aliyun governance enroll-account --AccountUid ...`"
SKIP_DIRS = frozenset({"__pycache__", ".runtime", ".git"})
TARGETS = (
    "SKILL.md",
    "references/account-factory.md",
    "references/guardrail-rules.md",
    "references/lz-baseline-checks.md",
    "references/output-implementation-template.md",
    "references/identities-sso.md",
)


def sha_map(root: Path) -> dict[str, str]:
    """返回 root 下所有非缓存/运行时文件的 sha256 映射。"""
    mapping: dict[str, str] = {}
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if SKIP_DIRS.intersection(rel.parts):
            continue
        mapping[str(rel)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return mapping


def load_harness():
    """加载 harness 模块，复用其副本构造函数以避免测试与实现漂移。"""
    spec = importlib.util.spec_from_file_location("verify_gate_teeth", HARNESS)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclass 解析注解时需要模块已注册
    spec.loader.exec_module(module)
    return module


def run_harness() -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(HARNESS)],
        cwd=SKILL_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )


class ConcurrencySafetyTest(unittest.TestCase):
    def test_pristine_copy_gates_are_green(self) -> None:
        """全部门禁在 pristine 副本上必须为绿，否则注入用例恒真假绿。"""
        teeth = load_harness()
        seen: set[tuple[str, ...]] = set()
        with tempfile.TemporaryDirectory(prefix="lz-teeth-fidelity-") as td:
            for index, case in enumerate(teeth.CASES):
                gate = tuple(case.gate)
                if gate in seen:
                    continue
                seen.add(gate)
                work = teeth.make_work(Path(td), index)
                rc, out = teeth.run_gate(list(gate), cwd=work)
                self.assertEqual(rc, 0, f"{case.name}: {out}")

    def test_two_instances_run_concurrently(self) -> None:
        """两个实例同时跑：各自全杀，互不干扰。"""
        procs = [
            subprocess.Popen(
                [sys.executable, str(HARNESS)],
                cwd=SKILL_ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for _ in range(2)
        ]
        for proc in procs:
            stdout, stderr = proc.communicate(timeout=120)
            self.assertEqual(
                proc.returncode,
                0,
                f"harness rc={proc.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}",
            )
            self.assertIn(TEETH_SUMMARY, stdout, f"STDOUT:\n{stdout}\nSTDERR:\n{stderr}")

    def test_real_tree_unchanged(self) -> None:
        """一次运行前后，真实 skill 目录内容逐文件一致。"""
        before = sha_map(SKILL_ROOT)
        result = run_harness()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(before, sha_map(SKILL_ROOT), "harness 写入了真实 skill 目录")

    def test_no_injection_residue(self) -> None:
        """运行后真实文件无注入字面量、目标文件 sha256 逐一不变。"""
        account_factory = SKILL_ROOT / "references" / "account-factory.md"
        real_before = account_factory.read_text(encoding="utf-8")
        before = sha_map(SKILL_ROOT)
        result = run_harness()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        real_after = account_factory.read_text(encoding="utf-8")
        self.assertNotIn(INJECTED_MARKER, real_after, "变异注入串残留于真实文件")
        self.assertEqual(
            real_after.count("--AccountUid"),
            real_before.count("--AccountUid"),
            "--AccountUid 出现次数变化",
        )
        after = sha_map(SKILL_ROOT)
        changed = [target for target in TARGETS if before.get(target) != after.get(target)]
        self.assertFalse(changed, f"harness 改动了目标文件: {changed}")


if __name__ == "__main__":
    unittest.main()
