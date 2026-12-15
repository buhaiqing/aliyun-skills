#!/usr/bin/env python3
"""runbook-dispatcher.py — 固化工作流 DAG 编译器 + 缓存 (Level 4 P0 / T1)

职责: 加载 checked-in DAG JSON → 校验归一化 → Kahn 拓扑排序 → 缓存命中/未命中编译.
边界: 不判定 L0/L1 级别 (属 T6); 不执行任何 CLI / 云调用 / LLM.

缓存协议 (2 行 JSONL):
  line1: {"source_sha256", "compiled_at", "version"}
  line2: 编译后的 DAG 对象
源文件字节 sha256 不匹配即重编译; 写入用 tempfile + os.replace 原子落盘.
行 2 的内容还必须等于"用当前源重新编译"的结果 (内容绑定): sha 只认证源, 不认证载荷;
不符即视为未命中并重编译重写 (可写目录中的派生产物一律不可信).

环境变量:
  AIOPS_DAG_SOURCE_DIR  DAG JSON 源目录 (默认 runbooks/dags)
  AIOPS_DAG_CACHE_DIR   缓存目录 (最高优先级)
  ALIYUN_SKILLS_RUNTIME_ROOT / SKILLS_DIR
                        运行时根目录, 与 runtime_root.get_runtime_root() 同优先级
                        (Sprint 18/19); 默认落点 <runtime_root>/audit/aiops-cruise/runbooks/dag-cache
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

__all__ = [
    "DagValidationError",
    "RunbookNotFoundError",
    "compile_dag",
    "get_dag",
    "list_runbooks",
    "main",
]


class DagValidationError(ValueError):
    """DAG 结构非法: 缺字段 / 重复 id / 悬空 dep / 环 / exec 缺白名单或 undo."""


class RunbookNotFoundError(FileNotFoundError):
    """runbook 源文件不存在."""


_REQUIRED_TOP = ("runbook_id", "version", "steps", "verify")
_REQUIRED_STEP = ("id", "type", "cli", "deps")
_EXEC_TYPE = "exec"
_ALLOWED_STEP_TYPES = frozenset({"describe", _EXEC_TYPE})
_COMPILED_TOP = (*_REQUIRED_TOP, "lock_key", "execution_order")
_RUNBOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def _source_dir() -> Path:
    """DAG 源目录: 优先环境变量, 否则 runbooks/dags."""
    env = os.environ.get("AIOPS_DAG_SOURCE_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent.parent / "dags"


def _default_cache_dir() -> Path:
    """默认缓存目录优先级: AIOPS_DAG_CACHE_DIR → ALIYUN_SKILLS_RUNTIME_ROOT → SKILLS_DIR → 推断 fallback.

    与 runtime_root.py / _shared.py 的 Sprint 18/19 环境变量约定一致:
      ALIYUN_SKILLS_RUNTIME_ROOT  <root>/audit/aiops-cruise/runbooks/dag-cache
      SKILLS_DIR                  <skills_dir>/.runtime/audit/aiops-cruise/runbooks/dag-cache
    保持 stdlib-only, 不 import runtime_root/_shared (PLAN D6).
    """
    env = os.environ.get("AIOPS_DAG_CACHE_DIR")
    if env:
        return Path(env)
    runtime_root = os.environ.get("ALIYUN_SKILLS_RUNTIME_ROOT")
    if runtime_root:
        return Path(runtime_root) / "audit" / "aiops-cruise" / "runbooks" / "dag-cache"
    skills_dir = os.environ.get("SKILLS_DIR")
    if skills_dir:
        return Path(skills_dir) / ".runtime" / "audit" / "aiops-cruise" / "runbooks" / "dag-cache"
    return Path(__file__).resolve().parents[3] / ".runtime" / "audit" / "aiops-cruise" / "runbooks" / "dag-cache"


def _require_str(value: Any, label: str) -> str:
    """非空字符串校验 (fail fast)."""
    if not isinstance(value, str) or not value.strip():
        raise DagValidationError(f"{label} 必须是非空字符串")
    return value


def _validate_runbook_id(runbook_id: Any) -> str:
    """runbook_id 必须是裸 slug: 拒绝路径分隔符 / 相对路径 / 绝对路径 (防目录穿越)."""
    if not isinstance(runbook_id, str) or not _RUNBOOK_ID_RE.fullmatch(runbook_id) or ".." in runbook_id:
        raise DagValidationError(f"非法 runbook_id: {runbook_id!r} (只允许 [A-Za-z0-9][A-Za-z0-9._-]*)")
    return runbook_id


def _validate_steps(steps: Any) -> list[dict]:
    """校验并归一化 steps; 返回新列表 (每个 step 浅拷贝, deps 去重保序, 不改入参).

    compile_dag() 与 _read_cache() 共用同一套规则, 避免缓存载荷绕过安全校验.
    """
    if not isinstance(steps, list) or not steps:
        raise DagValidationError("steps 必须是非空列表")

    normalized: list[dict] = []
    seen: set[str] = set()
    for index, step in enumerate(steps):
        label = f"steps[{index}]"
        if not isinstance(step, dict):
            raise DagValidationError(f"{label} 必须是 dict")
        for field in _REQUIRED_STEP:
            if field not in step:
                raise DagValidationError(f"{label} 缺少必填字段: {field}")
        step_id = _require_str(step["id"], f"{label}.id")
        step_type = _require_str(step["type"], f"{label}.type")
        if step_type not in _ALLOWED_STEP_TYPES:
            raise DagValidationError(
                f"{label}.type 非法: {step_type!r} (允许: {sorted(_ALLOWED_STEP_TYPES)})"
            )
        _require_str(step["cli"], f"{label}.cli")
        if step_id in seen:
            raise DagValidationError(f"重复的 step id: {step_id}")
        seen.add(step_id)

        deps = step["deps"]
        if not isinstance(deps, list) or any(not isinstance(dep, str) for dep in deps):
            raise DagValidationError(f"{label}.deps 必须是字符串列表")

        copied = dict(step)
        copied["deps"] = list(dict.fromkeys(deps))
        if step_type == _EXEC_TYPE:
            whitelist_id = copied.get("whitelist_id")
            undo = copied.get("undo")
            if not isinstance(whitelist_id, str) or not whitelist_id.strip():
                raise DagValidationError(f"exec 步骤 {step_id} 必须声明非空 whitelist_id")
            if not isinstance(undo, str) or not undo.strip():
                raise DagValidationError(f"exec 步骤 {step_id} 必须声明非空 undo")
        normalized.append(copied)

    for step in normalized:
        for dep in step["deps"]:
            if dep not in seen:
                raise DagValidationError(f"step {step['id']} 的 dep '{dep}' 不存在")

    return normalized


def _topological_order(steps: list[dict]) -> list[str]:
    """Kahn 拓扑排序; 同层保持源文件声明顺序. 有环抛 DagValidationError.

    deps 在本地去重 (dict.fromkeys) 且不改动入参, 重复依赖不会抬高入度.
    """
    ids = [step["id"] for step in steps]
    deps_by_id = {step["id"]: list(dict.fromkeys(step["deps"])) for step in steps}
    in_degree = {step_id: len(deps) for step_id, deps in deps_by_id.items()}
    dependents: dict[str, list[str]] = {step_id: [] for step_id in ids}
    for step in steps:
        for dep in deps_by_id[step["id"]]:
            dependents[dep].append(step["id"])

    queue = deque(step_id for step_id in ids if in_degree[step_id] == 0)
    order: list[str] = []
    while queue:
        step_id = queue.popleft()
        order.append(step_id)
        for child in dependents[step_id]:
            in_degree[child] -= 1
            if in_degree[child] == 0:
                queue.append(child)

    if len(order) != len(ids):
        raise DagValidationError(f"DAG 存在环: 拓扑排序仅完成 {len(order)}/{len(ids)} 个步骤")
    return order


def _compile_core(source: dict) -> dict:
    """编译内核: 校验 + 归一化 + 拓扑排序 — compile_dag() 与缓存内容绑定共用同一实现.

    抽成私有 helper 的原因: 缓存命中路径必须"用当前源重新派生 DAG"并与缓存载荷逐字段比对,
    而冻结契约 (PLAN §4) 要求命中路径不得调用公共 API compile_dag().
    """
    if not isinstance(source, dict):
        raise DagValidationError("DAG 源必须是 dict")
    for field in _REQUIRED_TOP:
        if field not in source:
            raise DagValidationError(f"DAG 缺少必填字段: {field}")

    runbook_id = _require_str(source["runbook_id"], "runbook_id")
    version = _require_str(source["version"], "version")
    _require_str(source["verify"], "verify")

    steps = _validate_steps(source["steps"])
    order = _topological_order(steps)
    lock_key = source.get("lock_key") or runbook_id
    _require_str(lock_key, "lock_key")

    return {
        "runbook_id": runbook_id,
        "version": version,
        "steps": steps,
        "verify": source["verify"],
        "lock_key": lock_key,
        "execution_order": order,
    }


def compile_dag(source: dict) -> dict:
    """纯函数: 校验 + 归一化 DAG 源字典, 输出带 execution_order 的编译结果.

    校验规则:
      - 顶层必须含 runbook_id/version/steps/verify; lock_key 缺省回填 runbook_id
      - steps 非空; 每步含 id/type/cli/deps; id 唯一; deps 引用已存在 id
      - type 必须在 {describe, exec} 内 (未知类型 fail closed)
      - type=exec 的步骤必须声明非空 whitelist_id 与 undo (Safety=0 零容忍)
      - 仅校验"是否声明", 不判定级别 (L0/L1 归 T6)

    纯度: 每个 step 浅拷贝后再归一化 (deps 去重), 输出不与入参共享可变对象.
    """
    return _compile_core(source)


def _validated_cache_payload(dag: dict, meta: dict, expected_runbook_id: str) -> dict:
    """复验缓存载荷: 顶层字段 / 身份 / 版本 / 步骤规则 / execution_order 必须全部自洽.

    行 1 的 sha 只认证源文件, 行 2 必须按同一套规则重验后才可使用 (不可盲信缓存).
    """
    for field in _COMPILED_TOP:
        if field not in dag:
            raise DagValidationError(f"缓存 DAG 缺少必填字段: {field}")
    runbook_id = _require_str(dag["runbook_id"], "runbook_id")
    if runbook_id != expected_runbook_id:
        raise DagValidationError(f"缓存 DAG 身份不匹配: {runbook_id!r} != {expected_runbook_id!r}")
    version = _require_str(dag["version"], "version")
    if version != meta.get("version"):
        raise DagValidationError("缓存 DAG version 与 meta 不一致")
    _require_str(dag["verify"], "verify")
    lock_key = _require_str(dag["lock_key"], "lock_key")

    steps = _validate_steps(dag["steps"])
    order = _topological_order(steps)
    if dag["execution_order"] != order:
        raise DagValidationError("缓存 DAG execution_order 与拓扑排序不一致")

    return {
        "runbook_id": runbook_id,
        "version": version,
        "steps": steps,
        "verify": dag["verify"],
        "lock_key": lock_key,
        "execution_order": order,
    }


def _read_cache(cache_file: Path, expected_sha: str, expected_runbook_id: str, source: dict) -> dict | None:
    """命中返回已复验且由源派生的 DAG; 缺失/损坏/sha 不符/载荷不可信/内容非源派生返回 None.

    内容绑定: 行 1 的 sha 只认证源文件, 不认证行 2 的内容; 行 2 必须等于"用当前源重新编译"
    的结果 (逐字段比对: runbook_id/version/verify/lock_key/steps 全部字段/execution_order),
    否则视为未命中 —— 可写目录中的派生产物一律不可信.
    """
    try:
        raw = cache_file.read_text(encoding="utf-8")
    except (OSError, ValueError, TypeError):
        return None
    # 只按 "\n" 切分: splitlines() 会在 U+2028 等字符上误切, 破坏 2 行协议
    lines = raw.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if len(lines) != 2:
        return None
    try:
        meta = json.loads(lines[0])
        dag = json.loads(lines[1])
    except (ValueError, TypeError):
        return None
    if not isinstance(meta, dict) or meta.get("source_sha256") != expected_sha:
        return None
    if not isinstance(dag, dict):
        return None
    try:
        validated = _validated_cache_payload(dag, meta, expected_runbook_id)
        derived = _compile_core(source)
    except (DagValidationError, ValueError, TypeError, KeyError):
        return None
    if validated != derived:
        return None
    return derived


def _write_cache(cache_file: Path, meta: dict, dag: dict) -> None:
    """原子写 2 行 JSONL: 同目录临时文件落盘后 os.replace, 读者不会读到半文件."""
    payload = json.dumps(meta, ensure_ascii=False) + "\n" + json.dumps(dag, ensure_ascii=False) + "\n"
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    tmp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(cache_file.parent),
            prefix=f".{cache_file.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            handle.write(payload)
            tmp_name = handle.name
        os.replace(tmp_name, cache_file)
        tmp_name = None
    finally:
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def get_dag(runbook_id: str, cache_dir: str | Path | None = None, refresh: bool = False) -> dict:
    """按 runbook_id 取编译后的 DAG; 缓存命中 <10ms, 未命中现场编译.

    缓存以源文件字节 sha256 为键, 源变更即刻失效; refresh=True 强制绕过缓存.
    runbook_id 必须是裸 slug (防目录穿越); 源文件缺失抛 RunbookNotFoundError.
    """
    runbook_id = _validate_runbook_id(runbook_id)
    source_file = _source_dir() / f"{runbook_id}.json"
    if not source_file.is_file():
        raise RunbookNotFoundError(f"runbook '{runbook_id}' 源文件不存在: {source_file}")

    cache_root = Path(cache_dir) if cache_dir is not None else _default_cache_dir()
    cache_file = cache_root / f"{runbook_id}.jsonl"

    source_bytes = source_file.read_bytes()
    source_sha = hashlib.sha256(source_bytes).hexdigest()
    # 源是唯一权威: 缓存命中路径也要解析源 (载荷必须等于"源重新编译"的结果)
    source = json.loads(source_bytes)
    if not isinstance(source, dict):
        raise DagValidationError("DAG 源 JSON 顶层必须是对象")

    if not refresh:
        cached = _read_cache(cache_file, source_sha, runbook_id, source)
        if cached is not None:
            return cached

    dag = compile_dag(source)
    if dag["runbook_id"] != runbook_id:
        raise DagValidationError(
            f"源文件 {source_file.name} 声明的 runbook_id {dag['runbook_id']!r} 与请求 {runbook_id!r} 不一致"
        )
    meta = {
        "source_sha256": source_sha,
        "compiled_at": datetime.now(timezone.utc).isoformat(),
        "version": dag["version"],
    }
    _write_cache(cache_file, meta, dag)
    return dag


def list_runbooks() -> list[str]:
    """枚举源目录下所有 *.json 的 runbook id, 按名称排序."""
    source_dir = _source_dir()
    if not source_dir.is_dir():
        return []
    return sorted(path.stem for path in source_dir.glob("*.json") if path.is_file())


def _describe(dag: dict) -> dict:
    """生成 DAG 摘要, 供 --describe 输出."""
    return {
        "runbook_id": dag["runbook_id"],
        "version": dag["version"],
        "step_count": len(dag["steps"]),
        "steps": [{"id": step["id"], "type": step["type"]} for step in dag["steps"]],
        "execution_order": dag["execution_order"],
        "verify": dag["verify"],
        "lock_key": dag["lock_key"],
    }


def _emit(obj: Any) -> None:
    """JSON 输出到 stdout."""
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main() -> None:
    """CLI 入口: --list / --runbook / --describe; 错误写 stderr, 非法 id exit 2."""
    ap = argparse.ArgumentParser(description="Runbook Dispatcher (DAG 编译 + 缓存)", allow_abbrev=False)
    ap.add_argument("--runbook", help="按 id 返回编译后的 DAG")
    ap.add_argument("--list", action="store_true", help="列出全部 runbook id")
    ap.add_argument("--describe", action="store_true", help="输出 DAG 摘要 (配合 --runbook 或列出全部)")
    ap.add_argument("--cache-dir", help="缓存目录 (覆盖 AIOPS_DAG_CACHE_DIR)")
    ap.add_argument("--source-dir", help="DAG 源目录 (覆盖 AIOPS_DAG_SOURCE_DIR)")
    ap.add_argument("--refresh", action="store_true", help="绕过缓存强制重编译")
    args = ap.parse_args()

    # CLI 覆盖 → 环境变量: get_dag/list_runbooks 在调用时读取, 保证测试可注入
    if args.source_dir:
        os.environ["AIOPS_DAG_SOURCE_DIR"] = args.source_dir
    if args.cache_dir:
        os.environ["AIOPS_DAG_CACHE_DIR"] = args.cache_dir

    if not (args.list or args.runbook or args.describe):
        ap.error("需指定 --list / --runbook / --describe 之一")

    try:
        if args.list and not args.runbook:
            _emit(list_runbooks())
            return
        if args.runbook:
            dag = get_dag(args.runbook, cache_dir=args.cache_dir, refresh=args.refresh)
            _emit(_describe(dag) if args.describe else dag)
            return
        # --describe 且无 --runbook: 列出全部 runbook 摘要
        _emit([_describe(get_dag(runbook_id, cache_dir=args.cache_dir, refresh=args.refresh))
               for runbook_id in list_runbooks()])
    except (RunbookNotFoundError, DagValidationError, ValueError, TypeError, KeyError, OSError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
