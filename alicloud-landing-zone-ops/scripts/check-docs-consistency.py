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

    print(f"ANCHORS_BAD={len(anchors)} LOCAL_REFS_BAD={len(locals_)} "
          f"VARIABLES_BAD={len(variables)} RUBRIC_BAD={len(rubric)}")
    for line in anchors + locals_ + variables + rubric:
        print(f"  FAIL {line}")
    return 0 if not (anchors or locals_ or variables or rubric) else 1


if __name__ == "__main__":
    sys.exit(main())
