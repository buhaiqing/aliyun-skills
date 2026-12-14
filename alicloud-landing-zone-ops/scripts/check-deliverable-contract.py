#!/usr/bin/env python3
"""check-deliverable-contract.py — 校验 LZ 评估/实施双文档是否满足交付契约。

契约单一事实源：assets/deliverable-contract.yaml（本脚本不复制规则数字）。
规则实现见 RULES 映射（R1–R11），与 yaml 的 `rules:` 一一对应；新增规则必须两处同时改。

用法：
  python3 scripts/check-deliverable-contract.py --assessment A.md --implementation B.md
  python3 scripts/check-deliverable-contract.py --self-test          # 双向自证（必跑）
  python3 scripts/check-deliverable-contract.py --assessment ... --implementation ... --section-occurrence last  # 校验模板里的示例段

退出码：0 全通过 · 1 有规则失败 · 2 用法/契约不可读
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _doclib import clean, strip_fences  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = SKILL_ROOT / "assets" / "deliverable-contract.yaml"

GAP_ID = re.compile(r"\bG-(\d+)\b")
ROW_ID = re.compile(r"^\|\s*([A-Z])-(\d+)\s*\|")


def load_contract(path: Path) -> dict:
    try:
        import yaml  # noqa: PLC0415
    except ImportError:
        print("FAIL: pyyaml 不可用（pip install pyyaml）", file=sys.stderr)
        sys.exit(2)
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        print(f"FAIL: 契约不可读 {path}: {exc}", file=sys.stderr)
        sys.exit(2)


def strip_fences(text: str) -> str:
    """删掉围栏代码块：模板骨架里的表格/章节不应参与判定。"""
    out, in_fence = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append(line)
    return "\n".join(out)


def split_sections(text: str) -> dict[str, list[str]]:
    """按 `## ` 切章节；同名章节可能多次出现（模板骨架 + 示例），保留出现顺序。"""
    sections: dict[str, list[list[str]]] = {}
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line.strip()
            sections.setdefault(current, []).append([])
        elif current:
            sections[current][-1].append(line)
    return {k: ["\n".join(block) for block in v] for k, v in sections.items()}


def parse_rows(body: str) -> tuple[list[str], list[dict[str, str]]]:
    """返回 (表头, 行字典列表)；取正文里第一张表。"""
    lines = [l for l in body.splitlines() if l.strip().startswith("|")]
    if len(lines) < 2:
        return [], []
    header = [c.strip() for c in lines[0].strip().strip("|").split("|")]
    rows: list[dict[str, str]] = []
    for line in lines[1:]:
        if re.match(r"^\|[\s:\-|]+\|$", line.strip()):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < len(header):
            cells += [""] * (len(header) - len(cells))
        rows.append(dict(zip(header, cells)))
    return header, rows


def norm_op(text: str) -> str:
    """命令名归一化：去掉 - _ 空格并小写，让 `delete-config-rules` == `DeleteConfigRules`。"""
    return re.sub(r"[-_\s]", "", text).lower()


def pick(sections: dict[str, list[str]], name: str, occurrence: str) -> str | None:
    blocks = sections.get(name)
    if not blocks:
        return None
    return blocks[0] if occurrence == "first" else blocks[-1]


class Checker:
    def __init__(self, contract: dict, assessment: Path, implementation: Path, occurrence: str):
        self.c = contract
        self.occ = occurrence
        self.a_path, self.i_path = assessment, implementation
        self.a_raw = assessment.read_text(encoding="utf-8")
        self.i_raw = implementation.read_text(encoding="utf-8")
        self.a = split_sections(strip_fences(self.a_raw))
        self.i = split_sections(strip_fences(self.i_raw))
        self.failures: list[str] = []
        self.passes: list[str] = []

    def fail(self, rule: str, msg: str) -> None:
        self.failures.append(f"[{rule}] {msg}")

    def ok(self, rule: str, msg: str) -> None:
        self.passes.append(f"[{rule}] {msg}")

    # ---------- helpers ----------
    def rows_of(self, doc: dict, docname: str, section: str, prefix: str):
        spec = self.c["documents"][docname]["section_requirements"][section]
        body = pick(doc, section, self.occ)
        if body is None:
            self.fail("SECTIONS", f"{docname}: 缺少章节 `{section}`")
            return [], {}
        header, rows = parse_rows(body)
        if not header:
            self.fail("SECTIONS", f"{docname}: `{section}` 无表格")
            return [], {}
        missing_cols = [c for c in spec["required_columns"] if c not in header]
        if missing_cols:
            self.fail("COLUMNS", f"{docname}: `{section}` 缺列 {missing_cols}")
        id_col = spec["required_columns"][0]
        sel = [r for r in rows if re.match(rf"^{prefix}-\d+$", (r.get(id_col) or "").strip())]
        if not sel:
            self.fail("ROWS", f"{docname}: `{section}` 没有 {prefix}-N 行")
        return sel, header

    # ---------- rules ----------
    def r_sections(self):
        for docname, raw in (("assessment", self.a), ("implementation", self.i)):
            for sec in self.c["documents"][docname]["required_sections"]:
                if sec in raw:
                    self.ok("SECTIONS", f"{docname} 含 {sec}")
                else:
                    self.fail("SECTIONS", f"{docname} 缺章节 {sec}")

        for docname, doc in (("assessment", self.a), ("implementation", self.i)):
            for sec, spec in self.c["documents"][docname]["section_requirements"].items():
                if "required_fields" not in spec:
                    continue
                body = pick(doc, sec, self.occ) or ""
                for field in spec["required_fields"]:
                    if field in body:
                        self.ok("FIELDS", f"{docname}{sec} 含字段 `{field}`")
                    else:
                        self.fail("FIELDS", f"{docname}{sec} 缺字段 `{field}`")

    def gaps(self):
        return self.rows_of(self.a, "assessment", "## 3. 差距评估", "G")[0]

    def r1_gap_references_requirement(self):
        req_fields = self.c["documents"]["assessment"]["section_requirements"]["## 1. 诉求解读"]["required_fields"]
        for row in self.gaps():
            text = (row.get("差距项") or "").strip()
            hit = [f for f in req_fields if f in text]
            if hit:
                self.ok("R1", f"G 行 `{row.get('ID')}` 引用诉求条目 {hit[0]}")
            else:
                self.fail("R1", f"G 行 `{row.get('ID')}` 未引用任何诉求条目（字段名集合 {req_fields}）")

    def r11_gap_covered_or_deferred(self):
        covered = set(GAP_ID.findall(pick(self.i, "## 3. 验收清单", self.occ) or ""))
        for row in self.gaps():
            gid = (row.get("ID") or "").strip()
            num = GAP_ID.match(gid)
            if not num:
                continue
            text = (row.get("差距项") or "")
            if num.group(1) in covered or "本轮不做" in text:
                self.ok("R11", f"`{gid}` 已被验收引用或显式延后")
            else:
                self.fail("R11", f"`{gid}` 既无验收引用也未标「本轮不做」")

    def r2_gap_has_evidence(self):
        for row in self.gaps():
            status = (row.get("状态") or "").strip()
            ev = (row.get("证据") or "").strip()
            if status in {"gap", "blocked", "unknown"} and not ev:
                self.fail("R2", f"G 行 `{row.get('ID')}` 状态 {status} 但证据列为空")
            else:
                self.ok("R2", f"G 行 `{row.get('ID')}` 有证据")

    def r3_blocked_has_marker(self):
        marker = self.c["evidence"]["blocked_marker"]
        for row in self.gaps():
            if (row.get("状态") or "").strip() == "blocked":
                if marker not in (row.get("证据") or ""):
                    self.fail("R3", f"G 行 `{row.get('ID')}` blocked 但证据缺 `{marker}`")
                else:
                    self.ok("R3", f"G 行 `{row.get('ID')}` blocked 带标记")

    def r4_step_fields(self):
        rows, _ = self.rows_of(self.i, "implementation", "## 2. 实施步骤", "S")
        for row in rows:
            for col in ("命令", "幂等探测", "期望输出", "回滚"):
                if not (row.get(col) or "").strip():
                    self.fail("R4", f"S 行 `{row.get('ID')}` 缺 `{col}`")
            self.ok("R4", f"S 行 `{row.get('ID')}` 四件套齐")

    def r5_check_refs_gap(self):
        rows, _ = self.rows_of(self.i, "implementation", "## 3. 验收清单", "A")
        for row in rows:
            ref = (row.get("来源差距") or "").strip()
            if not GAP_ID.search(ref):
                self.fail("R5", f"A 行 `{row.get('ID')}` 未引用 G-xx（来源差距=`{ref}`）")
            else:
                self.ok("R5", f"A 行 `{row.get('ID')}` 引用 {ref}")

    def r6_command_executable(self):
        marker = self.c["evidence"]["blocked_marker"]
        rows, _ = self.rows_of(self.i, "implementation", "## 3. 验收清单", "A")
        for row in rows:
            cmd = clean(row.get("校验命令") or "")
            if cmd.startswith("aliyun") or cmd.startswith("bash ") or marker in cmd or cmd.startswith("证据:"):
                self.ok("R6", f"A 行 `{row.get('ID')}` 命令可执行/已标注")
            else:
                self.fail("R6", f"A 行 `{row.get('ID')}` 校验命令不可执行：`{cmd}`")

    def r7_destructive_isolated(self):
        # 契约 4 类破坏性：退订 / 删基线 / 移成员 / 批量关规则
        # 名称比较必须**归一化**：文档写 CLI 的 kebab（`delete-config-rules`），
        # 契约写 OpenAPI 的 PascalCase（`DeleteConfigRules`）；只比原样会永久漏检
        # （2026-12-14 实测：注入 kebab 破坏性命令后 R7 仍全绿 12 条）。
        forbidden = ["DecommissionGovernance", "DeleteAccountFactoryBaseline", "RemoveCloudAccount",
                     "DeleteConfigRules"]
        main = pick(self.i, "## 2. 实施步骤", self.occ) or ""
        main_norm = norm_op(main)
        sect = pick(self.i, "## 4. 破坏性操作确认", self.occ) or ""
        for op in forbidden:
            if norm_op(op) in main_norm:
                self.fail("R7", f"破坏性操作 `{op}` 出现在 ## 2 主流程")
            else:
                self.ok("R7", f"`{op}` 未混入主流程")
        rows, _ = self.rows_of(self.i, "implementation", "## 4. 破坏性操作确认", "D")
        for row in rows:
            if not (row.get("user_confirmation") or "").strip():
                self.fail("R7", f"D 行 `{row.get('ID')}` 缺 user_confirmation")
            else:
                self.ok("R7", f"D 行 `{row.get('ID')}` 有 user_confirmation")

    def r8_status_vocab(self):
        vocab = set(self.c["vocabularies"]["status"])
        for docname in ("assessment", "implementation"):
            doc = self.a if docname == "assessment" else self.i
            for sec, spec in self.c["documents"][docname]["section_requirements"].items():
                if "required_columns" not in spec or "状态" not in spec["required_columns"]:
                    continue
                body = pick(doc, sec, self.occ) or ""
                header, rows = parse_rows(body)
                if "状态" not in header:
                    continue
                for row in rows:
                    sid = (row.get(header[0]) or "").strip()
                    if not re.match(r"^[GASD]-\d+$", sid):
                        continue
                    val = (row.get("状态") or "").strip()
                    if val and val not in vocab:
                        self.fail("R8", f"{docname}`{sec}` 行 `{sid}` 状态 `{val}` 不在词表 {sorted(vocab)}")

    def r9_vague(self):
        phrases = self.c.get("forbidden_phrases", [])
        # 允许「元提及」：反例/禁止措辞清单里出现禁用词本身不算违规（否则文档无法教人避开它）
        meta = ("禁止", "反例", "不合格", "forbidden", "不得写", "不要写")
        for name, raw in (("assessment", self.a_raw), ("implementation", self.i_raw)):
            for lineno, line in enumerate(raw.splitlines(), 1):
                if any(m in line for m in meta):
                    continue
                for p in phrases:
                    if p in line:
                        self.fail("R9", f"{name}:{lineno} 含禁止措辞 `{p}`")
        self.ok("R9", f"无禁止措辞（检查 {len(phrases)} 项，跳过元提及行）")

    def r10_version(self):
        want = str(self.c["contract_version"])
        for name, doc in (("assessment", self.a), ("implementation", self.i)):
            body = pick(doc, "## 0. 元信息", self.occ) or ""
            # 兼容两种写法：表格单元格 `| 契约版本 | 1.0 |` 与行内 `契约版本：1.0`
            found = None
            for line in body.splitlines():
                if "契约版本" not in line:
                    continue
                m = re.search(r"契约版本[^0-9\n]{0,24}([0-9]+(?:\.[0-9]+)?)", line)
                if m:
                    found = m.group(1)
                    break
            if not found:
                self.fail("R10", f"{name} 元信息缺 `契约版本`")
            elif found != want:
                self.fail("R10", f"{name} 契约版本 {found} != {want}")
            else:
                self.ok("R10", f"{name} 契约版本 {want}")

    def run(self) -> int:
        self.r_sections()
        self.r1_gap_references_requirement()
        self.r11_gap_covered_or_deferred()
        self.r2_gap_has_evidence()
        self.r3_blocked_has_marker()
        self.r4_step_fields()
        self.r5_check_refs_gap()
        self.r6_command_executable()
        self.r7_destructive_isolated()
        self.r8_status_vocab()
        self.r9_vague()
        self.r10_version()
        return self.report()

    def report(self) -> int:
        for line in self.passes:
            print(f"ok   {line}")
        for line in self.failures:
            print(f"FAIL {line}")
        print(f"\nSUMMARY checks={len(self.passes) + len(self.failures)} "
              f"pass={len(self.passes)} fail={len(self.failures)}")
        return 0 if not self.failures else 1


def _mutate_row(text: str, prefix: str, occurrence: str, col_index: int, new_value: str) -> str:
    """把某个 ID 行（G/S/A/D）的第 col_index 个单元格换掉；找不到就报错（防止注入静默失效）。

    occurrence='last' 用于瞄示例段（模板里的占位行在骨架围栏中）。
    """
    rows = [i for i, line in enumerate(text.splitlines())
            if re.match(rf"^\|\s*{prefix}-\d+\s*\|", line)]
    if not rows:
        raise AssertionError(f"注入失败：找不到 {prefix}-N 行")
    idx = rows[-1] if occurrence == "last" else rows[0]
    lines = text.splitlines()
    cells = lines[idx].strip().strip("|").split("|")
    if col_index >= len(cells):
        raise AssertionError(f"注入失败：{prefix} 行只有 {len(cells)} 列")
    cells[col_index] = f" {new_value} "
    lines[idx] = "|" + "|".join(cells) + "|"
    return "\n".join(lines)


def self_test(contract: dict) -> int:
    """双向自证：模板示例段必须 PASS，注入缺陷必须 FAIL。"""
    a = SKILL_ROOT / "references" / "output-assessment-template.md"
    i = SKILL_ROOT / "references" / "output-implementation-template.md"
    if not a.exists() or not i.exists():
        print("FAIL: 模板文件缺失", file=sys.stderr)
        return 2

    rc_good = Checker(contract, a, i, "last").run()
    print(f"\n[self-test] 模板示例段 rc={rc_good}（期望 0）")

    import tempfile

    bad_cases = []
    a_text = a.read_text(encoding="utf-8")
    i_text = i.read_text(encoding="utf-8")

    # 注入必须真的改到示例行（占位行在围栏内会被 strip_fences 剔除，注入到那里等于没注入）
    # 验状列：G 表 = ID|差距项|现状|期望|状态|证据 → 去掉 blocked 行的标记
    bad_a = _mutate_row(a_text, "G", "last", 5, "ok")
    assert bad_a != a_text, "注入未生效：G 行未改变"

    # 实施表：S = ID|步骤|命令|幂等探测|期望输出|失败处置|回滚 → 清空回滚列
    bad_i = _mutate_row(i_text, "S", "last", 6, "")
    assert bad_i != i_text, "注入未生效：S 行未改变"

    # 验收表：A = ID|来源差距|校验命令|期望值|状态 → 清空引用
    bad_i3 = _mutate_row(i_text, "A", "last", 1, "无")
    assert bad_i3 != i_text, "注入未生效：A 行未改变"

    # 差距项不引用诉求条目（R1）：把示例最后一个 G 行的差距项列改成无关文本
    bad_a2 = _mutate_row(a_text, "G", "last", 1, "某个跟诉求无关的东西")
    assert bad_a2 != a_text, "注入未生效：G 差距项列未改变"

    # 禁止措辞：从后往前插入，不影响前面行号
    bad_i2 = i_text + "\n更完善\n"

    for name, at, it, want_fail in (
        ("blocked 去标记", bad_a, i_text, True),
        ("步骤缺回滚", a_text, bad_i, True),
        ("验收不引用差距", a_text, bad_i3, True),
        ("差距项不引用诉求", bad_a2, i_text, True),
        ("禁止措辞", a_text, bad_i2, True),
    ):
        with tempfile.TemporaryDirectory() as td:
            ap, ip = Path(td) / "a.md", Path(td) / "i.md"
            ap.write_text(at, encoding="utf-8")
            ip.write_text(it, encoding="utf-8")
            chk = Checker(contract, ap, ip, "last")
            rc = chk.run()
            bad_cases.append((name, rc, want_fail))

    all_ok = rc_good == 0
    print("\n[self-test] 缺陷注入：")
    for name, rc, want_fail in bad_cases:
        killed = (rc != 0) if want_fail else (rc == 0)
        print(f"  {name}: rc={rc} {'KILLED' if killed else 'SURVIVED'}")
        all_ok = all_ok and killed

    print(f"\n[self-test] {'PASS' if all_ok else 'FAIL'}")
    return 0 if all_ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assessment")
    ap.add_argument("--implementation")
    ap.add_argument("--contract", default=str(CONTRACT_PATH))
    ap.add_argument("--section-occurrence", choices=["first", "last"], default="first")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    contract = load_contract(Path(args.contract))
    if args.self_test:
        return self_test(contract)

    if not (args.assessment and args.implementation):
        ap.print_help()
        return 2
    a, i = Path(args.assessment), Path(args.implementation)
    for p in (a, i):
        if not p.exists():
            print(f"FAIL: 文件不存在 {p}", file=sys.stderr)
            return 2
    return Checker(contract, a, i, args.section_occurrence).run()


if __name__ == "__main__":
    sys.exit(main())
