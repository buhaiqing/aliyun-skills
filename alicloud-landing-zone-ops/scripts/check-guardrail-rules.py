#!/usr/bin/env python3
"""check-guardrail-rules.py — 116 条防护规则的档位分布与表格完整性校验。

权威源：`https://www.alibabacloud.com/help/zh/cgc/user-guide/configure-protection-rules-in-a-centralized-manner`
（2026-12-14 抓表，116 条；必选 7 / 推荐 13 / 可选 96；作用节点 资源目录全局 108 / Core文件夹 5 / 日志账号 3）。

用法：python3 scripts/check-guardrail-rules.py [--doc <path>]
退出码：0 一致 · 1 分布漂移 · 2 文件不可读
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
DOC = SKILL_ROOT / "references" / "guardrail-rules.md"

# 基线（官方表格实测值）；改这三个数必须同时更新 spec A3
EXPECT_TOTAL = 116
EXPECT_TIERS = {"必选": 7, "推荐": 13, "可选": 96}
EXPECT_NODES = {"资源目录全局": 108, "Core文件夹": 5, "日志账号": 3}

ROW = re.compile(r"^\|\s*(\d+)\s*\|\s*(.+?)\s*\|\s*(必选|推荐|可选)\s*\|\s*(.+?)\s*\|")
REQUIRED_COLUMNS = ["#", "规则名称", "档位", "作用节点", "规则说明"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", default=str(DOC))
    args = ap.parse_args()

    path = Path(args.doc)
    if not path.exists():
        print(f"FAIL: 文档不存在 {path}", file=sys.stderr)
        return 2
    lines = path.read_text(encoding="utf-8").splitlines()

    header_ok = any(
        all(c in line for c in REQUIRED_COLUMNS)
        for line in lines
        if line.startswith("|")
    )

    rows = []
    for line in lines:
        m = ROW.match(line)
        if m:
            rows.append((int(m.group(1)), m.group(2), m.group(3), m.group(4)))

    tiers: dict[str, int] = {}
    nodes: dict[str, int] = {}
    for _, _, tier, node in rows:
        tiers[tier] = tiers.get(tier, 0) + 1
        nodes[node] = nodes.get(node, 0) + 1

    # 编号必须 1..N 连续且不重复（防止插入行时漏改编号）
    nums = [r[0] for r in rows]
    numbering_ok = nums == list(range(1, len(rows) + 1))
    # 规则名不能为空
    empty_names = [n for n, name, _, _ in rows if not name.strip()]

    print(f"RULES={len(rows)} TIERS={tiers.get('必选', 0)}/{tiers.get('推荐', 0)}/{tiers.get('可选', 0)}")
    print(f"NODES={nodes}")
    print(f"HEADER={'ok' if header_ok else 'MISSING'} NUMBERING={'ok' if numbering_ok else 'BROKEN'} EMPTY_NAMES={len(empty_names)}")

    fails = []
    if len(rows) != EXPECT_TOTAL:
        fails.append(f"总数 {len(rows)} != {EXPECT_TOTAL}")
    for tier, want in EXPECT_TIERS.items():
        if tiers.get(tier, 0) != want:
            fails.append(f"档位 {tier} {tiers.get(tier, 0)} != {want}")
    for node, want in EXPECT_NODES.items():
        if nodes.get(node, 0) != want:
            fails.append(f"作用节点 {node} {nodes.get(node, 0)} != {want}")
    if not header_ok:
        fails.append("表头缺列（需 #/规则名称/档位/作用节点/规则说明）")
    if not numbering_ok:
        fails.append("编号不是 1..N 连续序列")
    if empty_names:
        fails.append(f"{len(empty_names)} 行规则名为空")

    for f in fails:
        print(f"FAIL {f}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
