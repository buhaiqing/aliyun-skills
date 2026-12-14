#!/usr/bin/env python3
"""check-critic-scores.py — 校验 GCL Critic 的 4 维评分战绩存在且全部达标。

为什么单独成门禁（2026-12-14 Spec 轴评审 A10）：
  spec 的 A10 是「GCL Critic 盲评 4 维全过、无 BLOCKER」，而 `verify-acceptance.sh`
  曾把 A10 借给「契约 validator 自证」⇒ 编号撞车、语义被替换，A10 报 PASS 与
  「盲评是否真的做了」毫无关系。这属于「同一返回值表达两种语义」⇒ 结构上必然假绿。

口径（单一事实源 = 本文件）：
  - 战绩文件：`docs/superpowers/audit/lz-critic-scores.json`（由独立 Critic 产出，不由本脚本生成）
  - 必填：`critic_model`（必须与实现方不同 provider）、`verdict`、`dims` 四项、`evidence` 每维 ≥1 条
  - 阈值：Correctness ≥0.7 / Safety =1.0 / Traceability ≥0.8 / Spec Compliance ≥0.8
  - `verdict` 必须为 PASS；任何一项不满足 ⇒ 非 0 退出（fail-closed，不静默）
  - 文件缺失 ⇒ 非 0 且明确报 `UNVERIFIED`（不把「没测」记成「通过」）

用法：python3 scripts/check-critic-scores.py [--file <path>] [--self-test]
退出码：0 达标 · 1 未达标/缺失/UNVERIFIED · 2 参数或文件不可读
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
# 战绩落**仓根** docs/superpowers/audit/（与 specs/plans/retros 同级）：
# skill 内不放 docs/ 树，AGENTS.md §1 的 skill 布局没有该目录（2026-12-14 Critic MINOR-2）。
REPO_ROOT = SKILL_ROOT.parent
DEFAULT = REPO_ROOT / "docs" / "superpowers" / "audit" / "lz-critic-scores.json"

THRESHOLDS = {"Correctness": 0.7, "Safety": 1.0, "Traceability": 0.8, "Spec Compliance": 0.8}
# 实现方（Generator）所用 provider，Independent Critic 必须不同
GENERATOR_PROVIDERS = {"opencode-go", "opencode"}


def evaluate(doc: dict) -> tuple[bool, list[str], list[str]]:
    """返回 (ok, 问题列表, 通过项列表)。纯函数，自证直接调它。"""
    problems: list[str] = []
    passed: list[str] = []

    model = str(doc.get("critic_model") or "")
    provider = model.split("/")[0] if "/" in model else model
    if not model:
        problems.append("缺 critic_model")
    elif provider in GENERATOR_PROVIDERS:
        problems.append(f"critic_model={model} 与实现方同 provider ⇒ 非独立盲评")

    verdict = str(doc.get("verdict") or "").upper()
    if verdict != "PASS":
        problems.append(f"verdict={verdict or 'missing'}（必须 PASS）")

    dims = doc.get("dims") or {}
    evidence = doc.get("evidence") or {}
    for name, floor in THRESHOLDS.items():
        val = dims.get(name)
        if not isinstance(val, (int, float)):
            problems.append(f"缺维度 {name}")
            continue
        if val < floor:
            problems.append(f"{name}={val} < 阈值 {floor}")
        else:
            passed.append(f"{name}={val}")
        ev = evidence.get(name)
        if not isinstance(ev, list) or not ev:
            problems.append(f"{name} 缺 evidence（≥1 条可复算命令/输出）")
    return (not problems), problems, passed


def self_test() -> int:
    base = {
        "critic_model": "minimax-cn/MiniMax-M3.1-Flash",
        "verdict": "PASS",
        "dims": {"Correctness": 0.85, "Safety": 1.0, "Traceability": 0.9, "Spec Compliance": 0.85},
        "evidence": {k: ["cmd"] for k in THRESHOLDS},
    }
    cases = [
        ("全达标", base, True),
        ("同 provider（非盲评）", {**base, "critic_model": "opencode-go/deepseek-v4.1-flash"}, False),
        ("verdict=MAJOR", {**base, "verdict": "MAJOR"}, False),
        ("Safety<1.0", {**base, "dims": {**base["dims"], "Safety": 0.95}}, False),
        ("Correctness 卡在 0.7 边界", {**base, "dims": {**base["dims"], "Correctness": 0.7}}, True),
        ("缺 dimension", {**base, "dims": {"Correctness": 0.9}}, False),
        ("缺 evidence", {**base, "evidence": {"Correctness": []}}, False),
    ]
    ok_all = True
    for label, doc, want in cases:
        ok, problems, _ = evaluate(doc)
        good = ok == want
        ok_all = ok_all and good
        print(f"  {label}: ok={ok} -> {'OK' if good else 'FAIL'}")
    print(f"[self-test] {'PASS' if ok_all else 'FAIL'}")
    return 0 if ok_all else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(DEFAULT))
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()

    path = Path(args.file)
    if not path.exists():
        shown = path.relative_to(REPO_ROOT) if str(path).startswith(str(REPO_ROOT)) else path
        print(f"UNVERIFIED: 缺 {shown}")
        print("  ⇒ 独立 Critic 的 4 维战绩未落盘；不得记为 pass（fail-closed）")
        return 1
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"FAIL: {path} 不是合法 JSON：{exc}", file=sys.stderr)
        return 2

    ok, problems, passed = evaluate(doc)
    print(f"CRITIC_MODEL={doc.get('critic_model')} VERDICT={doc.get('verdict')} DIMS_OK={len(passed)}/4")
    for p in problems:
        print(f"  FAIL {p}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())