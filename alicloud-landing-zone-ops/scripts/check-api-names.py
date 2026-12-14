#!/usr/bin/env python3
"""check-api-names.py — 校验文档/脚本里每一个 `aliyun <product> <ApiName> [--Param ...]`：
API 名是否存在、参数名是否存在、枚举值是否合法（含嵌套参数 `--X.N.Y`）。

为什么需要：实测抓到四类真错——
`InviteAccount`（真实 `InviteAccountToResourceDirectory`）、`DeleteAggregator`（真实 `DeleteAggregators`）、
`--MetricId`（真实 `--Id`）、`--EvaluationDomain cloud`（真实 `CloudGovernance`）。
只查 API 名的门禁对这四类全绿。

数据源（按优先级）：
1. `assets/api-meta.json`（**入库**的精简元数据，离线可复算，456 个 API）
2. `--meta <file>` 显式指定官方 api-docs.json
3. `--refresh` 从 api.aliyun.com 重新生成 `assets/api-meta.json`（显式 opt-in，diff 需人工看）

用法：
  python3 scripts/check-api-names.py                 # 校验本 skill
  python3 scripts/check-api-names.py --paths . ../..  # 校验多个目录
  python3 scripts/check-api-names.py --self-test     # 反例自证（必须全 KILLED）
退出码：0 全部存在 · 1 有违规 · 2 数据源缺失
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
import re
import difflib
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _doclib import iter_doc_files  # noqa: E402
REPO_ROOT = SKILL_ROOT.parent
META_ASSET = SKILL_ROOT / "assets" / "api-meta.json"

# product → (API 产品名, 版本)；用于 --refresh
PRODUCTS = {
    "governance": ("Governance", "2021-01-20"),
    "resourcemanager": ("ResourceManager", "2020-03-31"),
    "config": ("Config", "2019-01-08"),
    "config-2020-09-07": ("Config", "2020-09-07"),
    "actiontrail": ("ActionTrail", "2020-07-06"),
    "cloudsso": ("CloudSSO", "2021-05-15"),
}

# `aliyun <product> <Api>` + 后续到行尾/反引号/竖线的参数串
# 同时认 OpenAPI PascalCase（即使现在文档统一写 kebab，也不允许旧写法静默漏检）
CALL = re.compile(r"aliyun\s+([a-z][a-z0-9-]*)\s+([A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*)(?![A-Za-z0-9-])([^\n`|]*)")
# --Param 或 --Param=value 或 --Param value；值取到空白
FLAG = re.compile(r"--([A-Za-z][A-Za-z0-9-]*(?:\.[0-9]+)?(?:\.[A-Za-z][A-Za-z0-9-]*)?)")
# 值：--Param value 形式
FLAG_VALUE = re.compile(r"--([A-Za-z][A-Za-z0-9-]*(?:\.[A-Za-z0-9-]+)*)(?:[=\s]+([A-Za-z0-9_.<>:\"-]+))?")
SKIP_APIS = {"ApiName", "Api", "help"}
# CLI 全局参数（不属于任何 API 的参数表，但命令里合法出现）
CLI_GLOBAL = {"endpoint", "region", "regionid", "output", "profile", "quiet", "help", "json", "dryrun",
              "access-key-id", "access-key-secret", "sts-token", "mode", "quiet-mode"}
# 只有**显式标记**的错误示例行才豁免（宽松关键词会把正常命令一起漏掉——实测"应为/正确"曾让等号形式的非法枚举漏检）
META_MARKERS = ("❌", "误写", "错误示例", "反例", "禁止使用", "wrong example")
# 复盘/审计类文档允许成段引用错误命令（它们的存在目的就是记录错误）
META_PATH_HINTS = ("retros", "docs/superpowers", "audit-results")
# 这些 product 在文档里是占位符/通配（如 `aliyun <product> <Api>`）
SKIP_PRODUCTS = {"plugin", "configure", "sts", "oss", "sls", "cen", "vpc", "nat", "eip", "ecs", "ram", "cs"}


# governance 的**真实**参数名来自 CLI 插件（kebab-case，含 RegionId→biz-region-id 改名）。
# 单一事实源：assets/governance-cli-surface.json（逐条 `aliyun governance <cmd> --help` 抓取）。
GOV_SURFACE = SKILL_ROOT / "assets" / "governance-cli-surface.json"


def load_gov_surface() -> dict:
    try:
        return json.loads(GOV_SURFACE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _kebab(name: str) -> str:
    if name.islower():
        return name
    return re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()


META_MAX_AGE_DAYS = 120  # 官方元数据漂移窗口；超期须刷新 assets/api-meta.json


def meta_age(generated: str, max_days: int, today: date | None = None) -> tuple[int | None, str]:
    """返回 (age_days, stale 说明)。无法解析日期 ⇒ 视为 stale（fail-closed，不静默当新鲜）。"""
    if not generated:
        return None, "STALE 元数据缺 _meta.generated（无法判断新鲜度）"
    try:
        gen = date.fromisoformat(generated)
    except ValueError:
        return None, f"STALE _meta.generated 不是 ISO 日期: {generated!r}"
    age = ((today or date.today()) - gen).days
    if age > max_days:
        return age, f"STALE 元数据已 {age} 天 > {max_days}（刷新 assets/api-meta.json）"
    return age, ""


def load_meta(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if "_meta" in data:  # 精简资产
        return {k: v for k, v in data.items() if k != "_meta"}
    # 官方 api-docs.json → 归一成精简形态
    out: dict[str, dict] = {}
    for name, api in data["apis"].items():
        ps = api.get("parameters") or []
        rec: dict = {"params": sorted(p["name"] for p in ps)}
        enums, nested = {}, {}
        for p in ps:
            sc = p.get("schema") or {}
            ev = sc.get("enumValueTitles") or sc.get("enum")
            if ev:
                enums[p["name"]] = sorted(ev.keys()) if isinstance(ev, dict) else sorted(ev)
            props = (sc.get("items") or {}).get("properties") or {}
            if props:
                nested[p["name"]] = sorted(props)
        if enums:
            rec["enums"] = enums
        if nested:
            rec["nested"] = nested
        out[name] = rec
    return out


def refresh() -> None:
    # 必须是 meta_age() 可解析的 ISO 日期：写 "auto" 会让刷新后的资产立刻被自家时效门禁判 STALE。
    slim: dict = {"_meta": {"generated": date.today().isoformat(), "source": "api.aliyun.com/meta/v1"}}
    for key, (prod, ver) in PRODUCTS.items():
        url = f"https://api.aliyun.com/meta/v1/products/{prod}/versions/{ver}/api-docs.json"
        tmp = Path(f"/tmp/_api_meta_{key}.json")
        r = subprocess.run(["curl", "-sS", "-m", "30", url, "-o", str(tmp)], capture_output=True, text=True)
        if r.returncode != 0:
            print(f"WARN refresh failed: {key}: {r.stderr.strip()}", file=sys.stderr)
            continue
        slim.update(load_meta(tmp))
    META_ASSET.write_text(json.dumps(slim, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"refreshed {META_ASSET.relative_to(REPO_ROOT)}", file=sys.stderr)


def _pascal(name: str) -> str:
    return "".join(w.capitalize() for w in name.split("-"))


def domain_for(product: str, api: str, meta: dict) -> str | None:
    """`aliyun config` 一个产品域背后有两个 API 面：找得到就返回对应 key。

    归一化：文档现在统一写 CLI 的 kebab 命令（`list-config-rules`），而 api-meta 存的是
    OpenAPI 名（`ListConfigRules`）⇒ 两边都要认同一个 API，否则 kebab 写法会全部漏检。
    """
    candidates = [api, _kebab(api), _pascal(api)]
    for cand in candidates:
        if product in meta and cand in meta[product]:
            return product
        for key in meta:
            if key.startswith(product) and cand in meta[key]:
                return key
    return None


def check_file(path: Path, meta: dict, root: Path, gov_surface: dict | None = None) -> tuple[list[str], int]:
    """返回 (违规列表, 实际校验过的调用数)。调用数必须 >0，否则"无违规"只是"没检查"。"""
    gov_surface = gov_surface or {}
    bad: list[str] = []
    checked_calls = 0
    text = path.read_text(encoding="utf-8", errors="ignore")
    for lineno, line in enumerate(text.splitlines(), 1):
        for m in CALL.finditer(line):
            product, api, rest = m.group(1), m.group(2), m.group(3)
            if product in SKIP_PRODUCTS or api in SKIP_APIS:
                continue
            cli_cmd = _kebab(api)
            if product == "governance" and cli_cmd in gov_surface:
                allowed = {p["name"] for p in gov_surface[cli_cmd].get("params", [])}
                if any(m in line for m in META_MARKERS) or any(h in str(path) for h in META_PATH_HINTS):
                    continue
                req = [x["name"] for x in gov_surface[cli_cmd].get("params", []) if x.get("required")]
                present = {fm.group(1).split(".")[0] for fm in FLAG_VALUE.finditer(rest)}
                for r in req:
                    if r not in present and not any(x.startswith("<") for x in present):
                        bad.append(f"{path.relative_to(root)}:{lineno} {cli_cmd} 缺必填参数 --{r}")
                meta_rec = meta.get("governance", {}).get(_pascal(cli_cmd) if "-" in cli_cmd else cli_cmd, {})
                enums = {_kebab(k): v for k, v in (meta_rec.get("enums") or {}).items()}
                nested = {_kebab(k): [_kebab(x) for x in v]
                          for k, v in (meta_rec.get("nested") or {}).items()}
                for fm in FLAG_VALUE.finditer(rest):
                    pname = fm.group(1)
                    pval = (fm.group(2) or "").strip('",\'')
                    head = pname.split(".")[0]
                    if head in CLI_GLOBAL or head.startswith("biz-"):
                        continue
                    if head not in allowed:
                        bad.append(f"{path.relative_to(root)}:{lineno} {cli_cmd} 无参数 --{head}")
                        continue
                    parts = pname.split(".")
                    if len(parts) == 3 and parts[1].isdigit():
                        sub = nested.get(head)
                        if sub and parts[2] not in sub:
                            bad.append(f"{path.relative_to(root)}:{lineno} {cli_cmd} --{head}.N.{parts[2]} "
                                       f"子字段不存在（合法：{sub}）")
                    vals = enums.get(head)
                    if vals and pval and pval not in vals and not pval.startswith("<"):
                        bad.append(f"{path.relative_to(root)}:{lineno} {cli_cmd} --{head} 非法枚举值 `{pval}`（合法：{vals}）")
                checked_calls += 1
                continue
            dom = domain_for(product, api, meta)
            if dom is None:
                if product in meta or any(k.startswith(product) for k in meta):
                    bad.append(f"{path.relative_to(root)}:{lineno} 不存在的 API: aliyun {product} {api}")
                elif product not in SKIP_PRODUCTS:
                    # 疑似产品域名拼错（如 governancee）：只在名字接近已知域时提示，避免维护全仓产品清单
                    close = difflib.get_close_matches(product, list(meta), n=1, cutoff=0.86)
                    if close:
                        bad.append(f"{path.relative_to(root)}:{lineno} 疑似产品域名拼错: `{product}`（是否 `{close[0]}`?）")
                continue
            key = next((c for c in (api, _kebab(api), _pascal(api)) if c in meta[dom]), api)
            rec = meta[dom][key]
            checked_calls += 1
            # api-meta 存 OpenAPI 字段名（ConfigRuleIds），文档写 CLI 的 kebab（config-rule-ids）⇒ 两侧都归一
            allowed = set(rec["params"]) | {_kebab(p) for p in rec["params"]}
            if any(m in line for m in META_MARKERS) or any(h in str(path) for h in META_PATH_HINTS):
                continue
            for fm in FLAG_VALUE.finditer(rest):
                pname, pval = fm.group(1), (fm.group(2) or "").strip('",\'')
                # 嵌套：--X.N.Y → 先验 X，再验 Y
                head = pname.split(".")[0]
                if head in CLI_GLOBAL:
                    continue
                if head not in allowed:
                    bad.append(f"{path.relative_to(root)}:{lineno} {api} 无参数 --{head}")
                    continue
                parts = pname.split(".")
                if len(parts) == 3 and parts[1].isdigit():
                    sub = (rec.get("nested") or {}).get(head)
                    if sub and parts[2] not in sub:
                        bad.append(f"{path.relative_to(root)}:{lineno} {api} --{head}.N.{parts[2]} 子字段不存在（合法：{sub}）")
                vals = (rec.get("enums") or {}).get(head)
                if vals and pval and pval not in vals and not pval.startswith("<"):
                    bad.append(f"{path.relative_to(root)}:{lineno} {api} --{head} 非法枚举值 `{pval}`（合法：{vals}）")
    return bad, checked_calls


def self_test(meta: dict) -> int:
    import tempfile

    gov_surface = load_gov_surface()
    cases = [
        ("kebab 命令 + 非法参数（本可行，曾被静默漏检）", "aliyun governance list-enrolled-accounts --NoSuchParam 1", True),
        ("kebab 命令 + 合法 kebab 参数", "aliyun governance list-enrolled-accounts --max-results 5", False),
        ("PascalCase 参数（插件不接受）", "aliyun governance enroll-account --AccountUid 1", True),
        ("RegionId 已改名为 biz-region-id", "aliyun governance list-enrolled-accounts --RegionId cn-h1", True),
        ("不存在的 API（kebab）", "aliyun governance create-landing-zone --foo 1", True),
        ("不存在的参数（kebab）", "aliyun governance list-enrolled-accounts --no-such-param 1", True),
        ("缺必填参数（get-enrolled-account 缺 --account-uid）", "aliyun governance get-enrolled-account --foo 1", True),
        ("非法枚举（kebab）", "aliyun governance run-evaluation --evaluation-domain cloud", True),
        ("非法嵌套子字段（kebab）", "aliyun governance enroll-account --baseline-items.1.bogus x", True),
        ("PascalCase 参数（插件不接受）", "aliyun governance run-evaluation --EvaluationDomain CloudGovernance", True),
        ("合法调用（kebab）", "aliyun governance run-evaluation --evaluation-domain CloudGovernance", False),
        ("合法嵌套（kebab）", "aliyun governance enroll-account --baseline-items.1.name x --tag.1.key env", False),
        ("RD 真名", "aliyun resourcemanager InviteAccountToResourceDirectory --TargetEntity 1", False),
    ]
    ok_all = True
    for label, line, should_fail in cases:
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "t.md"
            f.write_text(line + "\n", encoding="utf-8")
            bad, _n = check_file(f, meta, Path(td), gov_surface)
            failed = bool(bad)
            ok = failed == should_fail
            ok_all = ok_all and ok
            state = "KILLED" if (should_fail and ok) else ("OK" if ok else "SURVIVED")
            print(f"  {label}: bad={len(bad)} -> {state}")
            for b in bad:
                print(f"    {b}")
    print(f"[self-test] {'PASS' if ok_all else 'FAIL'}")
    return 0 if ok_all else 1


def self_test_meta() -> int:
    """meta_age 的边界自证：6 条 + refresh→meta_age 往返 1 条。"""
    g = date(2026, 12, 14)
    cases = [
        ("0 天", "2026-12-14", g, ""),
        ("120 天边界", "2026-12-14", g + timedelta(days=120), ""),
        ("121 天超期", "2026-12-14", g + timedelta(days=121), "STALE"),
        ("365 天", "2026-12-14", g + timedelta(days=365), "STALE"),
        ("空串", "", g, "STALE"),
        ("不可解析", "2026-13-99", g, "STALE"),
    ]
    ok_all = True
    for label, gen, today, expect in cases:
        age, rep = meta_age(gen, META_MAX_AGE_DAYS, today)
        got = "STALE" if rep else ""
        good = got == expect
        ok_all = ok_all and good
        print(f"  {label}: age={age} -> {got or 'fresh'} {'OK' if good else 'FAIL'}")

    # refresh → meta_age 往返：refresh 写出的 generated 必须被自家时效门禁判为新鲜。
    # 真实回归：refresh 曾写死 "auto"，meta_age 只认 ISO 日期 ⇒ 刷新完立刻自红。
    import tempfile
    from unittest.mock import patch

    with tempfile.TemporaryDirectory() as td:
        fake_asset = Path(td) / "api-meta.json"
        with patch.object(sys.modules[__name__], "META_ASSET", fake_asset), \
             patch.object(sys.modules[__name__], "REPO_ROOT", Path(td)), \
             patch("subprocess.run") as fake_run:
            fake_run.return_value.returncode = 1  # 抓取全失败，只验写入的 _meta
            refresh()
        written = json.loads(fake_asset.read_text(encoding="utf-8"))["_meta"]["generated"]
        age, rep = meta_age(written, META_MAX_AGE_DAYS, date.today())
        good = not rep
        ok_all = ok_all and good
        print(f"  refresh→meta_age 往返: generated={written!r} age={age} "
              f"-> {'fresh' if good else rep} {'OK' if good else 'FAIL'}")

    print(f"[self-test-meta] {'PASS' if ok_all else 'FAIL'}")
    return 0 if ok_all else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", nargs="*", default=[str(SKILL_ROOT)])
    ap.add_argument("--meta", help="官方 api-docs.json（可选）")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--self-test-meta", action="store_true")
    args = ap.parse_args()
    if args.self_test_meta:
        return self_test_meta()

    if args.refresh:
        refresh()
    if args.meta:
        meta = {"custom": load_meta(Path(args.meta))}
    else:
        if not META_ASSET.exists():
            print(f"FAIL: 缺少 {META_ASSET}（跑 --refresh 生成）", file=sys.stderr)
            return 2
        meta = load_meta(META_ASSET)

    if args.self_test:
        return self_test(meta)

    gov_surface = load_gov_surface()
    bad: list[str] = []
    checked = 0
    checked_calls = 0
    for root in map(Path, args.paths):
        files = iter_doc_files(root)
        for f in files:
            viol, n = check_file(f, meta, root, gov_surface)
            bad.extend(viol)
            checked_calls += n
            checked += 1
    generated = ""
    try:
        raw = json.loads(META_ASSET.read_text(encoding="utf-8"))
        generated = raw.get("_meta", {}).get("generated", "")
    except (OSError, json.JSONDecodeError):
        pass

    # 元数据时效：过期 ⇒ 真失败（不是只打印）。阈值单一事实源 = META_MAX_AGE_DAYS。
    age, stale_report = meta_age(generated, META_MAX_AGE_DAYS)
    print(f"FILES={checked} VIOLATIONS={len(bad)} CHECKED_CALLS={checked_calls} META_GENERATED={generated or 'unknown'} "
          f"META_AGE_DAYS={age} META_MAX_AGE={META_MAX_AGE_DAYS} META_STATE={stale_report or 'fresh'}")
    for b in sorted(set(bad))[:30]:
        print(f"  {b}")
    if len(bad) > 30:
        print(f"  ... 共 {len(bad)} 条")
    if checked_calls == 0:
        print("  FAIL: CHECKED_CALLS=0 —— 一条调用都没验证到（'无违规' 在这里等于 '没检查'）")
    return 0 if (not bad and not stale_report and checked_calls > 0) else 1


if __name__ == "__main__":
    sys.exit(main())
