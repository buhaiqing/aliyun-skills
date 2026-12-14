#!/usr/bin/env python3
"""check-guardrail-rules.py — 116 条防护规则的档位分布与表格完整性校验。

权威源：`https://www.alibabacloud.com/help/zh/cgc/user-guide/configure-protection-rules-in-a-centralized-manner`
（2026-12-14 抓表，116 条；必选 7 / 推荐 13 / 可选 96；作用节点 资源目录全局 108 / Core文件夹 5 / 日志账号 3）。

用法：python3 scripts/check-guardrail-rules.py [--doc <path> | --url <url>]
退出码：0 一致 · 1 分布漂移 · 2 文件不可读
"""
from __future__ import annotations

import argparse
import hashlib
import html
import re
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
DOC = SKILL_ROOT / "references" / "guardrail-rules.md"

# 基线（官方表格实测值）；改这三个数必须同时更新 spec A3
EXPECT_TOTAL = 116
EXPECT_TIERS = {"必选": 7, "推荐": 13, "可选": 96}
EXPECT_NODES = {"资源目录全局": 108, "Core文件夹": 5, "日志账号": 3}

ROW = re.compile(r"^\|\s*(\d+)\s*\|\s*(.+?)\s*\|\s*(必选|推荐|可选)\s*\|\s*(.+?)\s*\|")
REQUIRED_COLUMNS = ["#", "规则名称", "档位", "作用节点", "规则说明"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", default=str(DOC))
    ap.add_argument("--url", default="",
                    help="改为重新抓取官方页面并重新解析，比对总量/三档/作用节点分布（联网；"
                         "内容摘要前缀未配置时仅诊断、不参与判定）")
    args = ap.parse_args()

    if args.url:
        return verify_url(args.url)

    path = Path(args.doc)
    if not path.exists():
        print(f"FAIL: 文档不存在 {path}", file=sys.stderr)
        return 2
    lines = path.read_text(encoding="utf-8").splitlines()

    header_ok = any(
        all(c in line for c in REQUIRED_COLUMNS)
        for line in lines
        if line.startswith("|")
    )

    rows = []
    for line in lines:
        m = ROW.match(line)
        if m:
            rows.append((int(m.group(1)), m.group(2), m.group(3), m.group(4)))

    tiers: dict[str, int] = {}
    nodes: dict[str, int] = {}
    for _, _, tier, node in rows:
        tiers[tier] = tiers.get(tier, 0) + 1
        nodes[node] = nodes.get(node, 0) + 1

    # 编号必须 1..N 连续且不重复（防止插入行时漏改编号）
    nums = [r[0] for r in rows]
    numbering_ok = nums == list(range(1, len(rows) + 1))
    # 规则名不能为空
    empty_names = [n for n, name, _, _ in rows if not name.strip()]

    print(f"RULES={len(rows)} TIERS={tiers.get('必选', 0)}/{tiers.get('推荐', 0)}/{tiers.get('可选', 0)}")
    print(f"NODES={nodes}")
    print(f"HEADER={'ok' if header_ok else 'MISSING'} NUMBERING={'ok' if numbering_ok else 'BROKEN'} EMPTY_NAMES={len(empty_names)}")

    fails = []
    if len(rows) != EXPECT_TOTAL:
        fails.append(f"总数 {len(rows)} != {EXPECT_TOTAL}")
    for tier, want in EXPECT_TIERS.items():
        if tiers.get(tier, 0) != want:
            fails.append(f"档位 {tier} {tiers.get(tier, 0)} != {want}")
    for node, want in EXPECT_NODES.items():
        if nodes.get(node, 0) != want:
            fails.append(f"作用节点 {node} {nodes.get(node, 0)} != {want}")
    if not header_ok:
        fails.append("表头缺列（需 #/规则名称/档位/作用节点/规则说明）")
    if not numbering_ok:
        fails.append("编号不是 1..N 连续序列")
    if empty_names:
        fails.append(f"{len(empty_names)} 行规则名为空")

    for f in fails:
        print(f"FAIL {f}")
    return 0 if not fails else 1


# 官方页面含每请求变化的埋点（traceid / trid / asid），原始字节 sha 不可复现。
# 口径：剔除含这些标记的整行后再做 SHA-256，两次抓取即稳定（2026-12-14 实测）。
# 为什么不用 sha 当锚点（2026-12-14 实测）：
#   ① 同一 curl 两次抓取：内容同为 106527 B，原始 sha 不同（4 行埋点 traceid/trid/asid 不同）
#   ② curl 与 python-urllib 抓同一页：剔除埋点行后 sha 仍不同（压缩/编码/AB 变体）
# ⇒ 唯一稳定且有语义的复算锚点是**解析出的分布**：总量 116 + 三档 7/13/96 + 作用节点 108/5/3。
EXPECT_CONTENT_SHA_PREFIX = ""  # 置空 = 不校验字节摘要（原因见上）；非空时校验前缀，否则摘要仅诊断


def _content_digest(html_text: str) -> str:
    kept = [ln for ln in html_text.splitlines() if not re.search(r"(traceid=|trid=|asid=)", ln)]
    return hashlib.sha256("".join(kept).encode()).hexdigest()


def _table_cells(html_text: str) -> list[list[str]]:
    """把页面表格解析成「行 → 单元格纯文本」（去标签 / 解实体 / 归一空白）。"""
    rows: list[list[str]] = []
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", html_text, re.S | re.I):
        cells = [
            re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", cell))).strip()
            for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S | re.I)
        ]
        if cells:
            rows.append(cells)
    return rows


def _parse_distribution(html_text: str) -> tuple[dict[str, int], dict[str, int]]:
    """按表头「作用节点」定位列，解析档位与作用节点分布；表结构不可识别时返回空分布。"""
    tiers: dict[str, int] = {}
    nodes: dict[str, int] = {}
    node_idx: int | None = None
    tier_idx: int | None = None
    header_seen = False
    for cells in _table_cells(html_text):
        if "作用节点" in cells:
            node_idx = cells.index("作用节点")
            tier_idx = next((i for i, c in enumerate(cells) if c in ("档位", "开启指导")), None)
            header_seen = True
            continue
        if not header_seen or node_idx is None:
            continue
        tier = cells[tier_idx] if tier_idx is not None and tier_idx < len(cells) else ""
        if tier not in EXPECT_TIERS:
            tier = next((c for c in cells if c in EXPECT_TIERS), "")
        if not tier:
            continue
        tiers[tier] = tiers.get(tier, 0) + 1
        node = cells[node_idx] if node_idx < len(cells) else ""
        if node:
            nodes[node] = nodes.get(node, 0) + 1
    return tiers, nodes


def verify_url(url: str) -> int:
    import urllib.request

    try:
        with urllib.request.urlopen(url, timeout=40) as resp:  # noqa: S310
            page = resp.read().decode("utf-8", errors="ignore")
    except OSError as exc:
        print(f"UNVERIFIED: 抓取失败 {exc}")
        return 1
    digest = _content_digest(page)
    tiers, nodes = _parse_distribution(page)
    total = sum(tiers.values())
    if not tiers:
        print("UNVERIFIED: 页面表格结构未识别（缺「作用节点」表头或档位单元格），无法复算分布")
        return 1
    sha_ok = not EXPECT_CONTENT_SHA_PREFIX or digest.startswith(EXPECT_CONTENT_SHA_PREFIX)
    ok = total == EXPECT_TOTAL and tiers == EXPECT_TIERS and nodes == EXPECT_NODES and sha_ok
    got_tiers = f"{tiers.get('必选', 0)}/{tiers.get('推荐', 0)}/{tiers.get('可选', 0)}"
    sha_label = "" if EXPECT_CONTENT_SHA_PREFIX else " (informational)"
    print(f"CONTENT_SHA={digest[:32]}{sha_label} TOTAL={total} TIERS={got_tiers} "
          f"NODES={nodes} MATCH={'yes' if ok else 'NO'}")
    if not ok:
        print("  FAIL 与基线不符：")
        if total != EXPECT_TOTAL:
            print(f"    总数 {total} != {EXPECT_TOTAL}")
        if tiers != EXPECT_TIERS:
            print(f"    档位 {got_tiers} != "
                  f"{EXPECT_TIERS['必选']}/{EXPECT_TIERS['推荐']}/{EXPECT_TIERS['可选']}")
        if nodes != EXPECT_NODES:
            print(f"    作用节点 {nodes} != {EXPECT_NODES}")
        if EXPECT_CONTENT_SHA_PREFIX and not sha_ok:
            print(f"    sha 前缀 {digest[:32]} 不以 {EXPECT_CONTENT_SHA_PREFIX} 开头")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
