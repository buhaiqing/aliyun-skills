#!/usr/bin/env python3
"""check-cli-surface.py — 校验文档里的每个 `aliyun <domain> <command>` 在**CLI 插件**里真实存在。

为什么需要（2026-12-14 实测教训）：
  `aliyun governance ListEnrolledAccounts`（OpenAPI 名）在插件化 CLI 里 **不是合法命令**，
  真实命令是 kebab-case `list-enrolled-accounts`；`aliyun config ListAggregators` 更彻底——
  OpenAPI 里有，但 config 插件（v0.11.0）**没有** 任何账号组命令。
  ⇒ "官方元数据里有这个 API" ≠ "CLI 能调它"。两者必须分别校验。

数据源（均入库，离线可复算）：
  `assets/governance-cli-surface.json`  governance 19 个命令（逐条 `--help` 实测）
  `assets/cli-command-surface.json`     resourcemanager / config / actiontrail / cloudsso 的命令清单

用法：python3 scripts/check-cli-surface.py [--paths <dir>...] [--self-test]
退出码：0 全部存在 · 1 有不存在命令 · 2 数据源缺失
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _doclib import bad_cli_calls, load_cli_surface  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[1]
GOV_ASSET = SKILL_ROOT / "assets" / "governance-cli-surface.json"
CLI_ASSET = SKILL_ROOT / "assets" / "cli-command-surface.json"

CALL = re.compile(r"aliyun\s+(governance|resourcemanager|config|actiontrail|cloudsso)\s+([A-Za-z][A-Za-z0-9_-]*)")
META_MARKERS = ("❌", "误写", "错误示例", "反例", "禁止使用", "wrong example")
META_PATH_HINTS = ("retros", "docs/superpowers", "audit-results")


def kebab(name: str) -> str:
    if name.islower():
        return name
    return re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()


CLI_GLOBAL_FLAGS = {"endpoint", "region", "cli-dry-run", "cli-ai-mode", "cli-query",
                    "log-level", "pager", "output", "profile", "quiet", "help", "json"}
FLAG = re.compile(r"--([a-z][a-z0-9-]*(?:\.[A-Za-z0-9-]+)*)")  # 取完整子路径，不能在小数点处截断


def check_gov_params(path: Path, gov: dict, root: Path) -> list[str]:
    """governance 命令的参数名必须在该命令的 CLI 参数表里（含 `--biz-region-id` 这类改名）。"""
    bad: list[str] = []
    if any(h in str(path) for h in META_PATH_HINTS):
        return bad
    raw_lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    # 合并续行（行尾反斜杠）：否则 `--x.1.y` 落在续行时整段参数都不被校验
    joined: list[tuple[int, str]] = []
    buf, start_ln = "", 0
    for idx, line in enumerate(raw_lines, 1):
        if not buf:
            start_ln = idx
        if line.rstrip().endswith("\\"):
            buf += line.rstrip()[:-1] + " "
            continue
        joined.append((start_ln, buf + line))
        buf = ""
    if buf:
        joined.append((start_ln, buf))

    for lineno, line in joined:
        if any(m in line for m in META_MARKERS):
            continue
        for m in re.finditer(r"aliyun\s+governance\s+([a-z][a-z0-9-]+)([^\n`|]*)", line):
            cmd, rest = m.group(1), m.group(2)
            rec = gov.get(cmd)
            if not rec:
                continue
            allowed = {p["name"] for p in rec["params"]} | CLI_GLOBAL_FLAGS
            for fm in FLAG.finditer(rest):
                name = fm.group(1)
                head, _, rest_path = name.partition(".")
                if head not in allowed:
                    bad.append(f"{path.relative_to(root)}:{lineno} {cmd} 无参数 --{head}")
                elif rest_path:
                    # 治理插件只接受「重复 flag + key=value」，`.1.name` 下标写法会被 CLI 拒（实测 unknown flag）
                    bad.append(f"{path.relative_to(root)}:{lineno} {cmd} 用了下标参数 --{name}"
                               f"（治理插件应为 --{head} Key=Value 形式）")
    return bad


def load_surfaces() -> dict[str, set[str]]:
    """单一实现见 _doclib.load_cli_surface（并集：顶层 --help 只列 14 条，逐条 --help 才是 19 条）。"""
    return load_cli_surface()


def check(path: Path, surf: dict[str, set[str]], root: Path) -> list[str]:
    bad: list[str] = []
    if any(h in str(path) for h in META_PATH_HINTS):
        return bad
    for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        if any(m in line for m in META_MARKERS):
            continue
        for m in CALL.finditer(line):
            dom, cmd = m.group(1), m.group(2)
            if dom not in surf:
                continue
            # resourcemanager / actiontrail / cloudsso 同时接受 PascalCase 与 kebab；
            # governance / config 只接受 kebab（实测）
            # 实测（2026-12-14 逐条验证）：只有 governance 插件**只认 kebab-case**；
            # resourcemanager / config / actiontrail / cloudsso 两种写法都可用。
            candidates = {cmd} if dom == "governance" else {cmd, kebab(cmd)}
            if cmd in {"ApiName", "Api", "GetStatus"}:
                continue  # 占位符
            if not (candidates & surf[dom]):
                hint = ""
                if kebab(cmd) in surf["governance"]:
                    hint = "（这是 governance 的命令，产品域写错了？）"
                bad.append(f"{path.relative_to(root)}:{lineno} 命令不存在: aliyun {dom} {cmd}{hint}")
    return bad


def self_test(surf: dict[str, set[str]], gov: dict) -> int:
    cases = [
        ("governance PascalCase 非法", "aliyun governance ListEnrolledAccounts --x 1", True),
        ("governance kebab 合法", "aliyun governance list-enrolled-accounts --max-results 5", False),
        ("config 没有账号组命令（任何写法）", "aliyun config ListAggregators", True),
        ("config 有规则删除", "aliyun config delete-config-rules --config-rule-ids cr-1", False),
        ("治理下标参数（插件不接受）", "aliyun governance enroll-account --biz-region-id cn-h --baseline-items.1.name X", True),
        ("治理 kv 参数（正确形态）", "aliyun governance enroll-account --biz-region-id cn-h --baseline-items Name=X", False),
        ("RD 两种写法均可", "aliyun resourcemanager ListAccounts --page-size 5", False),
        ("不存在的命令", "aliyun cloudsso MakeCoffee --x 1", True),
    ]
    ok_all = True
    for label, line, should_fail in cases:
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "t.md"
            f.write_text(line + "\n", encoding="utf-8")
            bad = check(f, surf, Path(td)) + check_gov_params(f, gov, Path(td))
            got = bool(bad)
            ok = got == should_fail
            ok_all = ok_all and ok
            print(f"  {label}: bad={len(bad)} -> {'KILLED' if should_fail and ok else ('OK' if ok else 'SURVIVED')}")
    print(f"[self-test] {'PASS' if ok_all else 'FAIL'}")
    return 0 if ok_all else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", nargs="*", default=[str(SKILL_ROOT)])
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    for asset in (GOV_ASSET, CLI_ASSET):
        if not asset.exists():
            print(f"FAIL: 缺少 {asset}", file=sys.stderr)
            return 2
    surf = load_surfaces()
    gov = json.loads(GOV_ASSET.read_text(encoding="utf-8"))

    if args.self_test:
        return self_test(surf, gov)

    bad: list[str] = []
    files = 0
    for root in map(Path, args.paths):
        for f in root.rglob("*"):
            # 跳过运行时产物与依赖目录：.runtime 下的 trace 记录的是**历史**命令，不是当前文档
            if any(x in str(f) for x in (".runtime/", "node_modules/", "/.git/")) or f.suffix not in {".md", ".sh", ".yaml", ".json"}:
                continue
            if "assets/" not in str(f):
                files += 1
                bad.extend(check(f, surf, root))
                bad.extend(check_gov_params(f, gov, root))
    print(f"FILES={files} BAD_COMMANDS={len(bad)}")
    for b in sorted(set(bad))[:25]:
        print(f"  {b}")
    if len(bad) > 25:
        print(f"  ... 共 {len(bad)} 条")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
