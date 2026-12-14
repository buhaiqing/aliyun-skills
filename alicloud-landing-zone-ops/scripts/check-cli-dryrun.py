#!/usr/bin/env python3
"""check-cli-dryrun.py — 把文档里的治理命令**逐条**交给 `--cli-dry-run` 实跑。

为什么必须"从文档抽取"而不是硬编码样本（2026-12-14 Critic MAJOR-5 实证）：
  上一版把 6 条命令写死在 SAMPLES 里，全部是扁平参数 ⇒ 文档里 6 处
  `--baseline-items.1.name`（插件不支持下标写法）**一条都没被抽到**，门禁全绿。
  硬编码样本的门禁只能证明"样本能跑"，不能证明"文档能跑"。

抽取规则：
  - 只在 markdown 里找 `aliyun governance <kebab-cmd>`；跳过 `...`/`…` 省略号行、
    非命令上下文（`证据:` / `SDK`）、以及显式标记的错误示例（❌ / 误写 / 反例）。
  - 续行（行尾反斜杠）合并成一条命令。
  - `<place>` 占位符替换为 `x`；缺 `--biz-region-id` 时补 `cn-hangzhou`（该参数虽必需，
    但"缺 region"已由 check-api-names 的必填检查负责，这里只验参数形态）。
  - 每条都要求 rc=0 且输出含 `API Action:`。

用法：python3 scripts/check-cli-dryrun.py [--self-test] [--paths <dir>...]
退出码：0 全通过 · 1 有失败 · 2 cli 不可用
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _doclib import iter_doc_files  # noqa: E402
REGION = "cn-hangzhou"
SKIP_MARKERS = ("❌", "误写", "错误示例", "反例", "禁止使用", "wrong example")
SKIP_PATH_HINTS = ("retros", "docs/superpowers", "audit-results", ".runtime")

CMD_START = re.compile(r"aliyun\s+governance\s+([a-z][a-z0-9-]*)")
PLACEHOLDER = re.compile(r"<[^>]*>")


def _slice_command(line: str, start: int) -> str:
    """从匹配起点取到命令结束：反引号内取配对反引号；否则取到 `|` / 行尾。"""
    n = len(line)
    i = start
    in_quote = False
    while i < n:
        ch = line[i]
        if ch == "`":
            if not in_quote:
                # 起点在反引号跨度内？仅当起点前最近的反引号未配对
                before = line[:start].count("`")
                if before % 2 == 1:
                    return line[start:i]
            else:
                return line[start:i]
            in_quote = not in_quote
        if ch == "|" and line[:start].count("`") % 2 == 1:
            return line[start:i]
        i += 1
    cut = line.find("|", start)
    return line[start:cut] if cut != -1 else line[start:]


def extract_commands(path: Path) -> list[tuple[int, str]]:
    """返回 [(行号, 完整命令行)]。合并续行，跳过错误示例与省略号。"""
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []
    out: list[tuple[int, str]] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if any(m in line for m in SKIP_MARKERS):
            i += 1
            continue
        m = CMD_START.search(line)
        if not m:
            i += 1
            continue
        start_lineno = i + 1
        cmd = _slice_command(line, m.start())
        # 合并续行（行尾反斜杠）
        while cmd.rstrip().endswith("\\") and i + 1 < len(lines):
            i += 1
            nxt = _slice_command(lines[i], len(lines[i]) - len(lines[i].lstrip()))
            cmd = cmd.rstrip().rstrip("\\").rstrip() + " " + nxt.strip()
        cmd = cmd.split("  #")[0].strip()
        i += 1
        if "..." in cmd or "…" in cmd:
            continue  # 省略写法不可执行，跳过（计入 skipped）
        out.append((start_lineno, cmd))
    return out


def normalize(cmd: str) -> str:
    """占位符 → 可解析值；确保存在 `--biz-region-id cn-hangzhou`；去尾部标点。"""
    cmd = cmd.rstrip("`|;,。、\"'").strip()
    # region 占位符用真实地域，其余用 x（类型敏感的参数用数字）
    cmd = re.sub(r"(--biz-region-id)\s+<[^>]*>", r"\1 " + REGION, cmd)
    def _val(match: re.Match) -> str:  # type: ignore[name-defined]
        return "1"

    # 整数型 flag 的占位符必须给数字，否则 CLI 报 ParseInt（这是占位符问题，不是文档问题）
    INT_FLAGS = ("uid", "id", "size", "count", "results", "number", "duration", "hours", "days", "seconds")
    for flagname in INT_FLAGS:
        cmd = re.sub(rf"(--[a-z0-9-]*{flagname})\s+<[^>]*>", r"\1 1", cmd)
    cmd = PLACEHOLDER.sub("x", cmd)
    if "--biz-region-id" not in cmd:
        parts = cmd.split()
        parts.insert(3, f"--biz-region-id {REGION}")
        cmd = " ".join(parts)
    return cmd


def _argv(cmd: str) -> list[str]:
    """按 shell 轻量分词：去引号，保留引号内的空格。"""
    return [tok.strip("'\"") for tok in re.findall(r"'[^']*'|\"[^\"]*\"|\S+", cmd)]


def run_verbatim(cmd: str) -> tuple[bool, str]:
    argv = _argv(cmd) + ["--cli-dry-run"]
    r = subprocess.run(argv, capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    ok = r.returncode == 0 and "API Action:" in out
    return ok, out


def scan(paths: list[Path]) -> tuple[list[str], int, int]:
    failures: list[str] = []
    checked = skipped = 0
    for root in paths:
        for f in iter_doc_files(root, {".md"}):
            if any(h in str(f) for h in SKIP_PATH_HINTS):
                continue
            for lineno, raw in extract_commands(f):
                cmd = normalize(raw)
                if "aliyun governance" not in cmd:
                    skipped += 1
                    continue
                ok, out = run_verbatim(cmd)
                checked += 1
                if not ok:
                    first = next((l for l in out.splitlines() if l.strip()), "")
                    failures.append(f"{f}:{lineno} `{cmd[:96]}` => {first[:110]}")
    return failures, checked, skipped


def self_test() -> int:
    """两条注入必须被杀：非法参数名、§2 里的下标写法。"""
    cases = [
        ("非法参数名", "aliyun governance list-enrolled-accounts --biz-region-id cn-hangzhou --no-such-param 1"),
        ("下标写法（插件不支持）",
         "aliyun governance create-account-factory-baseline --biz-region-id cn-hangzhou "
         "--baseline-name x --baseline-items.1.name X"),
        ("合法 kv 写法",
         "aliyun governance create-account-factory-baseline --biz-region-id cn-hangzhou "
         "--baseline-name x --baseline-items Name=X"),
    ]
    ok_all = True
    for label, cmd in cases:
        good, out = run_verbatim(cmd)
        should_fail = label != "合法 kv 写法"
        killed = not good
        verdict = "KILLED" if killed else "PASSED"
        correct = killed == should_fail
        ok_all = ok_all and correct
        first = next((l for l in out.splitlines() if l.strip()), "")
        print(f"  {label}: {verdict} -> {'OK' if correct else 'FAIL'}（{first[:80]}）")
    print(f"[self-test] {'PASS' if ok_all else 'FAIL'}")
    return 0 if ok_all else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--paths", nargs="*", default=[str(SKILL_ROOT)])
    args = ap.parse_args()

    if subprocess.run(["which", "aliyun"], capture_output=True).returncode != 0:
        print("FAIL: aliyun CLI 不可用", file=sys.stderr)
        return 2
    if args.self_test:
        return self_test()

    failures, checked, skipped = scan([Path(p) for p in args.paths])
    print(f"DOC_COMMANDS={checked} SKIPPED={skipped} FAILURES={len(failures)}")
    for f in failures[:40]:
        print(f"  FAIL {f}")
    if len(failures) > 40:
        print(f"  ... 共 {len(failures)} 条")
    if checked == 0:
        print("  FAIL: 一条文档命令都没抽取到（门禁形同不存在）")
    return 0 if (not failures and checked > 0) else 1


if __name__ == "__main__":
    sys.exit(main())