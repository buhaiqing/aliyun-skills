#!/usr/bin/env python3
"""check-cgc-api-coverage.py — 治理域 19 个 API 的**覆盖度**校验（只管"有没有、对不对得上"）。

参数名 / 枚举值 / 嵌套子字段的校验统一在 `check-api-names.py`（数据源 `assets/api-meta.json`）。
此前本脚本也做参数校验，造成同一事实两处实现 ⇒ 已收敛为单一来源。

权威源：`https://api.aliyun.com/meta/v1/products/Governance/versions/2021-01-20/api-docs.json`。
本脚本离线比对 `references/api-sdk-usage.md` 的 API 总表与内置清单；
若给出 `--api-docs <file>` 则与官方元数据实时比对（推荐 CI 用）。

用法：
  python3 scripts/check-cgc-api-coverage.py
  python3 scripts/check-cgc-api-coverage.py --api-docs /tmp/gov-api.json
退出码：0 一致 · 1 有差集 · 2 用法/文件不可读
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
DOC = SKILL_ROOT / "references" / "api-sdk-usage.md"

# 内置基线（2026-12-14 从官方 api-docs.json 抓取，19 个）。与官方不一致即视为文档漂移。
EXPECTED = {
    # 账号工厂 10
    "EnrollAccount", "BatchEnrollAccounts", "ListEnrolledAccounts", "GetEnrolledAccount",
    "ListAccountFactoryBaselines", "GetAccountFactoryBaseline", "CreateAccountFactoryBaseline",
    "UpdateAccountFactoryBaseline", "DeleteAccountFactoryBaseline", "ListAccountFactoryBaselineItems",
    # 治理成熟度检测 6
    "RunEvaluation", "ListEvaluationResults", "ListEvaluationMetadata",
    "ListEvaluationMetricDetails", "ListEvaluationScoreHistory", "GenerateEvaluationReport",
    # 服务 3
    "OpenGovernanceService", "GetGovernanceServiceStatus", "DecommissionGovernance",
}

FENCE = re.compile(r"^```")
ROW = re.compile(r"^\|\s*(\d+)\s*\|\s*`([A-Z][A-Za-z0-9]+)`\s*\|")


def documented(path: Path) -> set[str]:
    found: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        m = ROW.match(line)
        if m:
            found.add(m.group(2))
    return found



CALL = re.compile(r"aliyun\s+governance\s+([A-Za-z][A-Za-z0-9-]*)")
# PascalCase（OpenAPI 名）与 kebab-case（CLI 命令）都要认：统一归一成 OpenAPI 名再比对


def _norm(name: str) -> str:
    """CLI kebab 命令 → OpenAPI PascalCase 名（用 assets/governance-cli-surface.json 的映射）。"""
    if "-" not in name:
        return name
    try:
        m = json.loads((SKILL_ROOT / "assets" / "governance-cli-surface.json").read_text(encoding="utf-8"))
        return m["_meta"]["cli_to_pascal"].get(name, name)
    except (OSError, KeyError, json.JSONDecodeError):
        return name


def called_apis(root: Path) -> dict[str, set[str]]:
    """扫全 skill 里每个 `aliyun governance <Api>` 调用点（不只文档表格）。

    文档表格正确但正文/示例里编造一个 API，是更常见的失败模式。
    """
    found: dict[str, set[str]] = {}
    for path in list(root.rglob("*.md")) + list(root.rglob("*.sh")) + list(root.rglob("*.yaml")) + list(root.rglob("*.json")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        for m in CALL.finditer(text):
            found.setdefault(_norm(m.group(1)), set()).add(str(path.relative_to(root)))
    return found


def check_calls(root: Path, expected: set[str]) -> list[str]:
    bad = []
    for name, places in sorted(called_apis(root).items()):
        if name in {"Api", "ApiName", "<api>"}:  # 占位符
            continue
        if name not in expected:
            bad.append(f"UNKNOWN_GOVERNANCE_API {name} @ {', '.join(sorted(places))}")
    return bad








def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api-docs", help="官方 api-docs.json（可选，用于实时比对）")
    ap.add_argument("--doc", default=str(DOC))
    args = ap.parse_args()

    doc = Path(args.doc)
    if not doc.exists():
        print(f"FAIL: 文档不存在 {doc}", file=sys.stderr)
        return 2

    expected = set(EXPECTED)
    if args.api_docs:
        try:
            meta = json.loads(Path(args.api_docs).read_text(encoding="utf-8"))
            expected = set(meta["apis"].keys())
        except (OSError, KeyError, json.JSONDecodeError) as exc:
            print(f"FAIL: 元数据不可读 {exc}", file=sys.stderr)
            return 2

    got = documented(doc)
    missing = sorted(expected - got)
    extra = sorted(got - expected)

    call_bad = check_calls(SKILL_ROOT, expected)

    print(f"APIS={len(expected)} DOCUMENTED={len(got)} MISSING={len(missing)} EXTRA={len(extra)} "
          f"UNKNOWN_CALLS={len(call_bad)}")
    for name in missing:
        print(f"  MISSING {name}")
    for name in extra:
        print(f"  EXTRA   {name}（文档表里有，官方清单没有 ⇒ 编造或笔误）")
    for line in call_bad:
        print(f"  {line}")
    return 0 if not missing and not extra and not call_bad else 1


if __name__ == "__main__":
    sys.exit(main())
