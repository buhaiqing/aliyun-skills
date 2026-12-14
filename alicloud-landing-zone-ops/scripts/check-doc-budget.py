#!/usr/bin/env python3
"""check-doc-budget.py — 校验 SKILL.md 的尺寸/ token 声称值与实测一致。

为什么需要（2026-12-14 实测）：frontmatter 写 `~9000 tokens always-loaded`，
而真实 tokenizer（tiktoken cl100k）测出 **13049**，偏差 31%；自写的启发式公式
（CJK 1 token + ASCII/3.6）测出 10471，也偏 16%。
⇒ 没有机检的尺寸声明就是**无人看守的数字**，一定会漂。

口径（单一事实源，本文件）：
  ① 真实测量优先：`tiktoken.cl100k_base`。TOKEN_SOURCE=tiktoken
  ② 不可用时退化为启发式：`CJK 字数 + 非 CJK 字符数 / 3.6`。TOKEN_SOURCE=heuristic
  ③ 容差随精度变：tiktoken ±10%，heuristic ±25%（启发式本身就不准，收紧只会假红）

用法：python3 scripts/check-doc-budget.py [--self-test]
退出码：0 通过 · 1 偏差超容差 · 2 声称值缺失/格式不认识
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SKILL_MD = SKILL_ROOT / "SKILL.md"

CLAIM_RE = re.compile(r'token_budget_estimate:\s*"(.*?)"')
CLAIM_TOKEN_RE = re.compile(r"~(\d+)\s*tokens")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

TOLERANCE = {"tiktoken": 0.10, "heuristic": 0.25}
MAX_SKILL_MD_LINES = 600  # 与仓库 token-efficiency 的经验上限一致


def measure(text: str) -> tuple[int, str]:
    try:
        import tiktoken  # type: ignore

        return len(tiktoken.get_encoding("cl100k_base").encode(text)), "tiktoken"
    except Exception:
        cjk = len(CJK_RE.findall(text))
        return round(cjk + (len(text) - cjk) / 3.6), "heuristic"


def check(path: Path | None = None) -> tuple[bool, str]:
    target = path or SKILL_MD
    if not target.exists():
        return False, "SKILL.md 缺失"
    text = target.read_text(encoding="utf-8")
    lines = len(text.splitlines())

    m = CLAIM_RE.search(text)
    if not m:
        return False, "frontmatter 缺 token_budget_estimate（无法看守）"
    claim_m = CLAIM_TOKEN_RE.search(m.group(1))
    if not claim_m:
        return False, f"token_budget_estimate 里没有 `~N tokens` 形式：{m.group(1)[:60]}"
    claim = int(claim_m.group(1))

    actual, source = measure(text)
    tol = TOLERANCE[source]
    dev = abs(actual - claim) / claim

    ok_tokens = dev <= tol
    ok_lines = lines <= MAX_SKILL_MD_LINES
    ok = ok_tokens and ok_lines

    msg = (
        f"CLAIM={claim} ACTUAL={actual} SOURCE={source} DEV={dev:.1%} TOL={tol:.0%} "
        f"LINES={lines} MAX_LINES={MAX_SKILL_MD_LINES} "
        f"verdict={'ok' if ok else 'DRIFT'}"
    )
    if not ok_tokens:
        msg += f"\n  修法：把 token_budget_estimate 改成 ~{actual} tokens（±{tol:.0%} 内），或裁剪 SKILL.md"
    if not ok_lines:
        msg += f"\n  修法：SKILL.md {lines} 行超过 {MAX_SKILL_MD_LINES}，把细节下沉到 references/"
    return ok, msg


def self_test() -> int:
    """注入变异：声称值改大、改小、删键 —— 三种都必须红。

    在**临时副本**上做（2026-12-14 Critic MINOR-3）：本仓多会话共享 worktree，
    自证直接改写 tracked `SKILL.md` 会与并发会话互相覆盖。
    """
    if not SKILL_MD.exists():
        print("FAIL: SKILL.md 缺失")
        return 2
    original = SKILL_MD.read_text(encoding="utf-8")
    ok0, msg0 = check()
    print(f"  原始: {msg0.splitlines()[0]}")
    if not ok0:
        print("FAIL: 原始状态就不通过，先修内容再看自证")
        return 1

    m = CLAIM_RE.search(original)
    assert m
    actual, _ = measure(original)
    import shutil
    import tempfile

    tmpdir = tempfile.mkdtemp(prefix="lz-docbudget-")
    tmp_skill = Path(tmpdir) / "SKILL.md"
    shutil.copy2(SKILL_MD, tmp_skill)
    cases = [
        ("声称值放大 3 倍", original.replace(m.group(1), f"~{actual * 3} tokens x", 1), True),
        ("声称值缩小到 1/5", original.replace(m.group(1), f"~{actual // 5} tokens x", 1), True),
        ("删掉 token_budget_estimate", original.replace(m.group(0), "", 1), True),
        ("恢复真实值", original.replace(m.group(1), f"~{actual} tokens always-loaded", 1), False),
    ]
    all_ok = True
    try:
        for label, mutated, should_fail in cases:
            tmp_skill.write_text(mutated, encoding="utf-8")
            ok, _ = check(tmp_skill)
            killed = not ok
            good = killed == should_fail
            all_ok = all_ok and good
            print(f"  {label}: {'KILLED' if killed else 'SURVIVED'} -> {'OK' if good else 'FAIL'}")
    finally:
        tmp_skill.write_text(original, encoding="utf-8")
        assert tmp_skill.read_text(encoding="utf-8") == original, "还原失败"
        shutil.rmtree(tmpdir, ignore_errors=True)
    print(f"[self-test] {'PASS' if all_ok else 'FAIL'}")
    return 0 if all_ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    ok, msg = check()
    print(msg)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())