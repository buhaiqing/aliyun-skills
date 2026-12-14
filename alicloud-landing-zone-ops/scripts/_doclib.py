"""_doclib.py — 文档解析的共享原语（避免每个 checker 各写一份而各自踩同一个坑）。

为什么单独成模块：本轮两次出现同一类假阳性——表格单元格里的命令被反引号包住
（`` `aliyun ...` ``），`startswith("aliyun")` 判否，于是"合格文档"被判 31 条违规。
修一处、两处都受益，比在 N 个 checker 里各补一行可靠。
"""
from __future__ import annotations


def clean(cell: str) -> str:
    """去掉单元格的 Markdown 装饰：反引号、粗体、首尾空白。"""
    return cell.strip().strip("`").replace("**", "").replace("`", "").strip()


def strip_fences(text: str) -> str:
    """删除围栏代码块（``` 或 ~~~）：骨架里的表格/章节不参与结构判定。"""
    out: list[str] = []
    fence: str | None = None
    for line in text.splitlines():
        s = line.lstrip()
        if fence is None:
            if s.startswith("```") or s.startswith("~~~"):
                fence = s[:3]
                continue
            out.append(line)
        else:
            if s.startswith(fence):
                fence = None
    return "\n".join(out)


# ---------------------------------------------------------------------------
# CLI 命令面：governance 只认 kebab-case；其余域两种写法都可用（2026-12-14 逐条实测）
# 单一实现：check-cli-surface.py（文档扫描）与 check-lz-baseline-table.py（表格命令列）共用。
# ---------------------------------------------------------------------------
import json as _json
import re as _re
from pathlib import Path as _Path

_ASSETS = _Path(__file__).resolve().parents[1] / "assets"
_GOV = _ASSETS / "governance-cli-surface.json"
_CLI = _ASSETS / "cli-command-surface.json"

CALL_RE = _re.compile(r"aliyun\s+(governance|resourcemanager|config|actiontrail|cloudsso)\s+([A-Za-z][A-Za-z0-9_-]*)")


def kebab(name: str) -> str:
    if name.islower():
        return name
    return _re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()


def load_cli_surface() -> dict[str, set[str]]:
    """返回 {domain: {command,...}}。governance 的权威清单来自逐条 --help（19 条）。"""
    surf: dict[str, set[str]] = {}
    try:
        gov = _json.loads(_GOV.read_text(encoding="utf-8"))
        surf["governance"] = {k for k in gov if not k.startswith("_")}
    except (OSError, _json.JSONDecodeError):
        surf["governance"] = set()
    try:
        cli = _json.loads(_CLI.read_text(encoding="utf-8"))
        for dom, cmds in cli.items():
            if not dom.startswith("_"):
                surf[dom] = surf.get(dom, set()) | set(cmds)
    except (OSError, _json.JSONDecodeError):
        pass
    return surf


def bad_cli_calls(text: str, surf: dict[str, set[str]]) -> list[tuple[str, str, str]]:
    """返回 [(domain, command, 原文片段)] —— 只报**真实不存在**的调用。"""
    out = []
    for m in CALL_RE.finditer(text):
        dom, cmd = m.group(1), m.group(2)
        known = surf.get(dom)
        if not known:
            continue
        candidates = {cmd} if dom == "governance" else {cmd, kebab(cmd)}
        if cmd in {"ApiName", "Api", "GetStatus"}:
            continue
        if not (candidates & known):
            out.append((dom, cmd, m.group(0)))
    return out


# ---------------------------------------------------------------------------
# 文档遍历 + 排除集：单一实现。此前 5 个 checker 各写一份 rglob + 各自排除
# （有的排 .runtime、有的还排 *-meta.json/*-surface.json），造成同一份文档
# 在不同门禁里结论不一致。
# ---------------------------------------------------------------------------
DOC_SUFFIXES = {".md", ".sh", ".yaml", ".yml", ".json"}
EXCLUDE_DIR_PARTS = (".runtime/", "node_modules/", "/.git/")
EXCLUDE_FILE_SUFFIX = ("-meta.json", "-surface.json")


def iter_doc_files(root: _Path, suffixes: set[str] | None = None) -> list[_Path]:
    """遍历需要被门禁检查的文档文件（相对路径过滤，避免误伤 assets 数据源）。"""
    wanted = suffixes or DOC_SUFFIXES
    out: list[_Path] = []
    root = _Path(root)
    for f in root.rglob("*"):
        s = str(f)
        if any(x in s for x in EXCLUDE_DIR_PARTS):
            continue
        if f.suffix not in wanted:
            continue
        if f.name.endswith(EXCLUDE_FILE_SUFFIX):
            continue
        out.append(f)
    return sorted(out)
