#!/usr/bin/env python3
"""check-lz-baseline-table.py — LZ 基线断言表的结构校验（行数 / 三态 / 命令可执行）。

契约（与 assets/deliverable-contract.yaml 的 A 行同源）：
- 每条断言一行，ID 形如 `R-01`（分组前缀 R/A/L/G/I/N 不限顺序，但同一前缀编号连续）
- 必填列：ID | 断言 | 命令 | 期望 | 失败处置
- 命令列必须以 `aliyun ` / `bash ` / `证据:` 开头，或包含 `[BLOCKED:no-credentials]`
- 期望列不得出现无判据措辞（配置合理 / 符合最佳实践 / 正常）
- 全文不得出现 `n-a` / `N/A` 三态近义值（三态固定 ok / gap / blocked）

用法：python3 scripts/check-lz-baseline-table.py [--doc <path>] [--min 25]
退出码：0 通过 · 1 违规 · 2 文件不可读
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _doclib import bad_cli_calls, clean, load_cli_surface  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[1]
DOC = SKILL_ROOT / "references" / "lz-baseline-checks.md"

ROW = re.compile(r"^\|\s*([RCALGIN]-\d+)\s*\|(.+)\|\s*$")
VAGUE = ("配置合理", "符合最佳实践", "配置正常", "运行正常", "无异常")
BAD_STATUS = ("n-a", "N/A", "不适用")
REQUIRED_COLS = ["ID", "断言", "命令", "期望", "失败处置"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", default=str(DOC))
    # 精确基线：删一条断言必须报红（曾经用 --min 25 做下限，删掉 1 条仍 rc=0 ⇒ 假绿）
    ap.add_argument("--expect", type=int, default=31)
    ap.add_argument("--group-expect", default="R=7,C=6,L=5,G=5,I=4,N=4")
    args = ap.parse_args()

    path = Path(args.doc)
    if not path.exists():
        print(f"FAIL: 文档不存在 {path}", file=sys.stderr)
        return 2
    lines = path.read_text(encoding="utf-8").splitlines()

    header_ok = any(all(c in l for c in REQUIRED_COLS) for l in lines if l.startswith("|"))

    rows: list[tuple[str, list[str]]] = []
    for line in lines:
        m = ROW.match(line)
        if not m:
            continue
        cells = [clean(c) for c in m.group(2).strip().strip("|").split("|")]
        rows.append((m.group(1), cells))

    surf = load_cli_surface()
    fails: list[str] = []
    bad_count = 0
    bad_cmd = 0
    bad_expect = 0
    for rid, cells in rows:
        if len(cells) < 4:  # 断言|命令|期望|失败处置（ID 已被单独捕获）
            fails.append(f"{rid} 列数不足（{len(cells) + 1}）")
            continue
        cmd, expect = cells[1], cells[2]
        if not (cmd.startswith(("aliyun ", "bash ", "证据:")) or "BLOCKED:no-credentials" in cmd):
            bad_cmd += 1
            fails.append(f"{rid} 命令不可执行：`{cmd[:60]}`")
        # 单靠前缀判定会放过拼错的命令（`list-enrolled-account` vs `...-accounts`）⇒ 必须对命令面
        for dom, name, raw in bad_cli_calls(cmd, surf):
            bad_cmd += 1
            fails.append(f"{rid} 命令不存在于 CLI：`{raw}`（{dom} 域）")
        if any(v in expect for v in VAGUE):
            bad_expect += 1
            fails.append(f"{rid} 期望列无可判定判据：`{expect[:60]}`")
        if any(b in cmd or b in expect for b in BAD_STATUS):
            bad_count += 1
            fails.append(f"{rid} 使用了非三态词表写法")

    # 前缀编号连续性
    by_prefix: dict[str, list[int]] = {}
    for rid, _ in rows:
        p, n = rid.split("-")
        by_prefix.setdefault(p, []).append(int(n))
    for p, nums in by_prefix.items():
        if sorted(nums) != list(range(1, len(nums) + 1)):
            fails.append(f"{p} 组编号不连续：{sorted(nums)}")

    if not header_ok:
        fails.append("表头缺列（需 ID/断言/命令/期望/失败处置）")
    if len(rows) != args.expect:
        fails.append(f"断言条数 {len(rows)} != 期望 {args.expect}")
    want_groups = dict(kv.split("=") for kv in args.group_expect.split(","))
    for prefix, want in want_groups.items():
        got = len(by_prefix.get(prefix, []))
        if got != int(want):
            fails.append(f"{prefix} 组条数 {got} != 期望 {want}")

    print(f"CHECKS={len(rows)} GROUPS={len(by_prefix)} HEADER={'ok' if header_ok else 'MISSING'} "
          f"BAD_CMD={bad_cmd} BAD_EXPECT={bad_expect} BAD_STATUS_VOCAB={bad_count}")
    for f in fails[:20]:
        print(f"FAIL {f}")
    if len(fails) > 20:
        print(f"... 共 {len(fails)} 条违规")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
