#!/usr/bin/env python3
"""check-docs-consistency.py — 文档内部一致性（markdownlint/fence 都查不到的那一层）。

检查三项（本轮复盘发现的真实缺陷类别）：
1. **锚点可达**：`[text](path#anchor)` 的锚点必须能在目标文件的标题里算出同样的 slug
   （实测踩过：`integration.md` 的 §7 改名后，`identities-sso.md` 的链接 404）。
2. **模板变量已声明**：`references/prompt-templates.md` 里出现的 `{{user.*}}` / `{{env.*}}` /
   `{{output.*}}` 必须在 SKILL.md 的变量表里声明（实测踩过：`{{user.request}}` 被用了但没声明）。
3. **rubric 阈值与 SKILL.md 声称一致**：四个维度的阈值必须同值。

用法：python3 scripts/check-docs-consistency.py [--skill-dir <dir>]
退出码：0 一致 · 1 有不一致 · 2 用法/文件缺失
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

DEFAULT_SKILL = Path(__file__).resolve().parents[1]
VAR = re.compile(r"\{\{(?:[a-z]+\.[A-Za-z0-9_]+|[a-z_][a-z0-9_]*)\}\}")
LINK_ANCHOR = re.compile(r"\]\(([^)#\s]*)#([^)\s]+)\)")
# rubric 四维阈值（与 references/rubric.md 的表格逐字对应）
RUBRIC = {"Correctness": "0.7", "Safety": "1.0", "Traceability": "0.8", "Spec Compliance": "0.8"}


def slug(heading: str) -> str:
    """GitHub 风格 slug：小写 → 去非 [字母/数字/空格/连字符/CJK] → 空格转连字符。"""
    s = heading.strip().lower()
    s = re.sub(r"^#+\s*", "", s)
    s = re.sub(r"[^\w\s\u4e00-\u9fff-]", "", s)
    return s.replace(" ", "-")


def check_anchors(skill: Path) -> list[str]:
    bad: list[str] = []
    for f in skill.rglob("*.md"):
        for m in LINK_ANCHOR.finditer(f.read_text(encoding="utf-8")):
            target, anchor = m.group(1), m.group(2)
            tf = (f.parent / target).resolve() if target else f.resolve()
            if not tf.exists():
                bad.append(f"{f.relative_to(skill)}: 指向不存在的文件 `{target}`")
                continue
            slugs = {slug(l) for l in tf.read_text(encoding="utf-8").splitlines() if l.startswith("#")}
            if anchor not in slugs:
                bad.append(f"{f.relative_to(skill)}: 锚点不存在 `{target}#{anchor}`")
    return bad


LOCAL_REF = re.compile(r"(?<![\w/-])references/([a-z0-9-]+\.md)")


def check_local_refs(skill: Path) -> list[str]:
    """SKILL.md 里裸写 `references/x.md` 必须指向本 skill 存在的文件。

    跨 skill 引用必须带 owner 前缀（`alicloud-xxx-ops/references/a.md`），否则读者无法判断归属，
    而 `references/foo.md` 这种裸路径在其它 skill 命名空间下也可能误命中。
    """
    bad: list[str] = []
    for f in [skill / "SKILL.md"]:
        for m in LOCAL_REF.finditer(f.read_text(encoding="utf-8")):
            if not (skill / "references" / m.group(1)).exists():
                bad.append(f"{f.name}: 裸路径 references/{m.group(1)} 不存在（跨 skill 请写 owner 前缀）")
    return bad


def check_variables(skill: Path) -> list[str]:
    """只约束 GCL 模板（prompt-templates.md）——它是引擎的输入契约。

    输出模板（output-*.md）里的 `{{output.s02_probe}}` 这类是**逐行填空位**，
    不属于全局变量，要求声明会导致 SKILL.md 膨胀 100+ 行且没有信息量。
    """
    skill_md = (skill / "SKILL.md").read_text(encoding="utf-8")
    declared = set(VAR.findall(skill_md))
    bad: list[str] = []
    for name in ("prompt-templates.md",):
        path = skill / "references" / name
        if not path.exists():
            bad.append(f"references/{name} 缺失（GCL required 必须有）")
            continue
        for var in sorted(set(VAR.findall(path.read_text(encoding="utf-8")))):
            if var not in declared:
                bad.append(f"{name}: 变量 {var} 未在 SKILL.md 变量表声明")
    return bad


def check_rubric(skill: Path) -> list[str]:
    path = skill / "references" / "rubric.md"
    if not path.exists():
        return ["references/rubric.md 缺失（GCL required 必须有）"]
    text = path.read_text(encoding="utf-8")
    bad: list[str] = []
    for dim, thr in RUBRIC.items():
        m = re.search(rf"\|\s*{re.escape(dim)}[^|]*\|[^0-9]*({r'[0-9.]+'})\s*\|", text)
        if not m:
            bad.append(f"rubric 缺维度 `{dim}` 或阈值不可解析")
        elif m.group(1) != thr:
            bad.append(f"rubric `{dim}` 阈值 {m.group(1)} != 约定 {thr}")
    skill_text = (skill / "SKILL.md").read_text(encoding="utf-8")
    if "Safety 维度恒为 1.0" not in skill_text:
        bad.append("SKILL.md 未声明 Safety=1.0 的 ABORT 语义")
    return bad


# 只认本 skill 的脚本引用：裸 `scripts/x.py` 或 `./scripts/x.py`。
# 带其它路径前缀的是跨 skill 委托（AGENTS.md DL-R4，如 alicloud-ram-ops/scripts/ram-harness-wrapper.sh），
# 不能按本 skill 的 scripts/ 解析，否则必然误报悬空。
SCRIPT_REF = re.compile(
    r"(?:(?<![A-Za-z0-9_./\\-])|(?<=\./))scripts/([A-Za-z0-9_.-]+\.(?:py|sh))")

# 总量型数量断言的权威值（与各 checker 的常量同源；改这里必须同时改对应 checker）
QTY_TRUTH = {"搭建项": 13, "蓝图": 5, "防护规则": 116, "基线断言": 31}
# 中文数字（本 skill 实际出现的量级）
CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
          "十一": 11, "十二": 12, "十三": 13, "十四": 14, "十五": 15, "十六": 16}
QTY = re.compile(
    r"(\d{1,3}|十[一二三四五六]?|[一二三四五六七八九])\s*(?:个|条)?\s*(搭建项|蓝图|防护规则|基线断言)")


def check_script_refs(skill: Path) -> list[str]:
    """文档里 `scripts/x.py|sh` 必须真实存在（悬空引用会让人照着跑到 No such file）。"""
    bad: list[str] = []
    for f in list(skill.rglob("*.md")) + list(skill.rglob("*.yaml")) + list(skill.rglob("*.json")):
        for m in SCRIPT_REF.finditer(f.read_text(encoding="utf-8", errors="ignore")):
            if not (skill / "scripts" / m.group(1)).exists():
                bad.append(f"{f.relative_to(skill)}: 引用了不存在的脚本 scripts/{m.group(1)}")
    return bad


def check_qty_claims(skill: Path) -> list[str]:
    """总量型数量断言必须等于权威值（曾被「十二个搭建项」标题绕过全部门禁）。

    口径：只比对**只有一个总量**的名词（搭建项/蓝图/防护规则/基线断言），
    不比对有分组语义的名词（如 API 有 10/6/3 分组、规则有 7/13/96 档位）。
    """
    # 子集语义（必选 7 条 / 选 1 个蓝图 / 任选 N）不是总量断言，跳过
    SUBSET_HINTS = ("必选", "推荐", "可选", "任选", "择一", "之一", "选 1 个", "选一", "选 1 个", "选 ")
    bad: list[str] = []
    for f in skill.rglob("*.md"):
        rel = f.relative_to(skill)
        if rel.parts and rel.parts[0] in {"docs", "scripts"}:
            continue
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            for m in QTY.finditer(line):
                prefix = line[: m.start()]
                if any(h in prefix for h in SUBSET_HINTS):
                    continue
                raw, noun = m.group(1), m.group(2)
                n = int(raw) if raw.isdigit() else CN_NUM.get(raw)
                if n is None or noun not in QTY_TRUTH:
                    continue
                if n != QTY_TRUTH[noun]:
                    bad.append(f"{rel}: 「{m.group(0).strip()}」与权威值 {QTY_TRUTH[noun]} 不一致")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill-dir", default=str(DEFAULT_SKILL))
    args = ap.parse_args()
    skill = Path(args.skill_dir)
    if not (skill / "SKILL.md").exists():
        print(f"FAIL: {skill}/SKILL.md 不存在", file=sys.stderr)
        return 2

    anchors = check_anchors(skill)
    locals_ = check_local_refs(skill)
    variables = check_variables(skill)
    rubric = check_rubric(skill)
    scripts_bad = check_script_refs(skill)
    qty_bad = check_qty_claims(skill)

    print(f"ANCHORS_BAD={len(anchors)} LOCAL_REFS_BAD={len(locals_)} "
          f"VARIABLES_BAD={len(variables)} RUBRIC_BAD={len(rubric)} "
          f"SCRIPT_REFS_BAD={len(scripts_bad)} QTY_BAD={len(qty_bad)}")
    for line in anchors + locals_ + variables + rubric + scripts_bad + qty_bad:
        print(f"  FAIL {line}")
    return 0 if not (anchors or locals_ or variables or rubric or scripts_bad or qty_bad) else 1


if __name__ == "__main__":
    sys.exit(main())
