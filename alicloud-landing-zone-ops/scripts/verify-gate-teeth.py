#!/usr/bin/env python3
"""verify-gate-teeth.py — 对本 skill 的每道门禁做一次**真实破坏注入**，证明它会红。

为什么：门禁全绿不等于门禁有牙。2026-12-14 实测过"注入了还是绿"的两类假象
（豁免过宽、判据口径错），所以每次交付前都要问：改坏哪一项该红？改过了吗？真的红了吗？

协议（每例都必须走完 4 步）：
  ① 在私有临时副本中准备一份 pristine 资产 ② 应用变异
  ③ 跑门禁（cwd=副本），断言 rc!=0 **且** 命中该门禁的特有信号（不是"随便报错"）
  ④ 丢弃副本 —— 真实仓库文件从未被写入，因此无需还原、无跨实例竞态

⚠ 变异只改副本中的文档/资产，不改门禁脚本自身；不写任何形如 `# M4` 的变异标记到仓库。
⚠ 每个用例使用独立副本：部分用例共用同一目标文件且锚点重叠，复用副本会让后例锚点命中 0 次。

用法：python3 scripts/verify-gate-teeth.py [--list]
退出码：0 全部 KILLED · 1 有 SURVIVED/harness_error · 2 目标文件缺失
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
IGNORE = shutil.ignore_patterns("__pycache__", ".runtime", ".git")
CROSS_SKILL_REF = re.compile(r"\.\./\.\./([A-Za-z0-9_-]+)/")


def make_work(tmp_root: Path, index: int) -> Path:
    """创建第 index 个用例的私有工作副本，保留跨 skill 相对链接可解析的目录布局。"""
    parent = tmp_root / f"case-{index}"
    work = parent / SKILL_ROOT.name
    shutil.copytree(SKILL_ROOT, work, ignore=IGNORE)
    # identities-sso.md 含 ../../alicloud-ram-ops/... 链接。缺兄弟目录时 docs-consistency
    # 门禁在 pristine 副本上即红，case 8 会变成恒真假绿。只复制被引用的兄弟 skill，
    # 不用符号链接——避免未来门禁经 REPO_ROOT 相对路径写穿回真实仓库。
    refs: set[str] = set()
    for md in work.rglob("*.md"):
        refs.update(CROSS_SKILL_REF.findall(md.read_text(encoding="utf-8", errors="ignore")))
    for name in refs:
        sibling = SKILL_ROOT.parent / name
        if sibling.is_dir() and sibling != SKILL_ROOT:
            shutil.copytree(sibling, parent / name, ignore=IGNORE)
    return work


def run_gate(args: list[str], cwd: Path = SKILL_ROOT) -> tuple[int, str]:
    r = subprocess.run([sys.executable, *args], capture_output=True, text=True, cwd=cwd)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


@dataclass
class Case:
    name: str
    target: str          # 相对 SKILL_ROOT 的文件
    old: str             # 必须唯一命中的原文片段
    new: str             # 变异
    gate: list[str]      # 门禁命令
    signal: str          # 变异后**必须出现**的特有信号
    note: str = ""


CASES = [
    Case(
        "CLI 命令面：kebab → PascalCase（governance 只认 kebab）",
        "SKILL.md",
        "aliyun governance list-enrolled-accounts --max-results 5",
        "aliyun governance ListEnrolledAccounts --max-results 5",
        ["scripts/check-cli-surface.py"],
        "命令不存在",
    ),
    Case(
        "API 参数名：--account-uid → --AccountUid（插件参数是 kebab）",
        "references/account-factory.md",
        "`aliyun governance enroll-account --account-uid ...`",
        "`aliyun governance enroll-account --AccountUid ...`",
        ["scripts/check-api-names.py"],
        "VIOLATIONS=",
    ),
    Case(
        "护栏规则：把第 116 条的档位改成未登记值 ⇒ RULES 分布必须变",
        "references/guardrail-rules.md",
        "| 116 | PolarDB实例IP白名单禁止设置为全网段 | 可选 |",
        "| 116 | PolarDB实例IP白名单禁止设置为全网段 | 必选 |",
        ["scripts/check-guardrail-rules.py"],
        "TIERS=",
    ),
    Case(
        "护栏表格：删掉第 116 行 ⇒ RULES 116→115",
        "references/guardrail-rules.md",
        "| 116 | PolarDB实例IP白名单禁止设置为全网段 | 可选 | 资源目录全局 | "
        "PolarDB实例IP白名单未设置为0.0.0.0/0，视为“合规”。 |",
        "",
        ["scripts/check-guardrail-rules.py"],
        "RULES=",
    ),
    Case(
        "基线表：把命令写错（多一个 -account）⇒ BAD_CMD>0",
        "references/lz-baseline-checks.md",
        "`aliyun governance list-enrolled-accounts --max-results 50` | 注册数",
        "`aliyun governance list-enrolled-account --max-results 50` | 注册数",
        ["scripts/check-lz-baseline-table.py"],
        "BAD_CMD=",
    ),
    Case(
        "交付契约：把破坏性 op 塞进实施文档 ## 2 ⇒ R7 必须红",
        "references/output-implementation-template.md",
        "| S-02 | 建 Core 与 Applications 资源夹",
        "`aliyun config delete-config-rules --config-rule-ids.1 cr-x`\n\n| S-02 | 建 Core 与 Applications 资源夹",
        ["scripts/check-deliverable-contract.py", "--assessment", "references/output-assessment-template.md",
         "--implementation", "references/output-implementation-template.md", "--section-occurrence", "last"],
        "[R7]",
    ),
    Case(
        "嵌套参数：kv 写法改成 .1. 下标（治理插件拒绝）⇒ 命令面必须红",
        "references/account-factory.md",
        "  --baseline-items 'Name=<item-name>'",
        "  --baseline-items.1.name <item-name>",
        ["scripts/check-cli-surface.py"],
        "下标参数",
    ),
    Case(
        "文档一致性：断掉一个跨文件锚点 ⇒ ANCHORS_BAD>0",
        "references/identities-sso.md",
        "cloudsso-multi-account.md#10-升级判据何时抽成独立-alicloud-cloudsso-ops",
        "cloudsso-multi-account.md#no-such-anchor-xyz",
        ["scripts/check-docs-consistency.py"],
        "ANCHORS_BAD=",
    ),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    if args.list:
        for c in CASES:
            print(f"- {c.name}  [{c.target}]")
        return 0

    results = []
    with tempfile.TemporaryDirectory(prefix="lz-teeth-") as td:
        for index, c in enumerate(CASES):
            work = make_work(Path(td), index)
            target = work / c.target
            if not target.exists():
                print(f"HARNESS_ERROR {c.name}: 目标不存在 {c.target}")
                return 2
            text = target.read_bytes().decode("utf-8")
            hits = text.count(c.old)
            if hits != 1:
                # 不是"被杀"，是变异点没建模对 —— 必须单独区分（否则会假绿）
                print(f"HARNESS_ERROR {c.name}: 变异锚点在 {c.target} 命中 {hits} 次（需恰好 1 次）")
                results.append((c.name, "harness_error", ""))
                continue
            target.write_bytes(text.replace(c.old, c.new, 1).encode("utf-8"))
            rc, out = run_gate(c.gate, cwd=work)
            killed = rc != 0 and c.signal in out
            results.append((c.name, "killed" if killed else "survived", out.splitlines()[0] if out else ""))
            print(f"{'KILLED  ' if killed else 'SURVIVED'} {c.name}  => rc={rc} signal={c.signal!r}")
            if not killed:
                print(f"         实际输出首行: {out.splitlines()[0] if out else '<empty>'}")

    killed_n = sum(1 for _, s, _ in results if s == "killed")
    survived = [n for n, s, _ in results if s == "survived"]
    errs = [n for n, s, _ in results if s == "harness_error"]
    print(f"\nTEETH killed={killed_n}/{len(CASES)} survived={len(survived)} harness_error={len(errs)}")
    return 0 if not survived and not errs else 1


if __name__ == "__main__":
    sys.exit(main())

