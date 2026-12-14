#!/usr/bin/env python3
"""runbook-dispatcher.py — 固化工作流 DAG 编译器 + 缓存 (Level 4 P0 / T1)

职责: 加载 checked-in DAG JSON → 校验归一化 → Kahn 拓扑排序 → 缓存命中/未命中编译.
边界: 不判定 L0/L1 级别 (属 T6); 不执行任何 CLI / 云调用 / LLM.

缓存协议 (2 行 JSONL):
  line1: {"source_sha256", "compiled_at", "version"}
  line2: 编译后的 DAG 对象
源文件字节 sha256 不匹配即重编译; 写入用 tempfile + os.replace 原子落盘.

环境变量:
  AIOPS_DAG_SOURCE_DIR  DAG JSON 源目录 (默认 runbooks/dags)
  AIOPS_DAG_CACHE_DIR   缓存目录 (默认 <runbooks output dir>/dag-cache)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from collections import deque
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

__all__ = [
    "DagValidationError",
    "RunbookNotFound",
    "compile_dag",
    "get_dag",
    "list_runbooks",
    "main",
]


class DagValidationError(ValueError):
    """DAG 结构非法: 缺字段 / 重复 id / 悬空 dep / 环 / exec 缺白名单或 undo."""


class RunbookNotFound(FileNotFoundError):
    """runbook 源文件不存在."""


_REQUIRED_TOP = ("runbook_id", "version", "steps", "verify")
_REQUIRED_STEP = ("id", "type", "cli", "deps")
_EXEC_TYPE = "exec"


def _source_dir() -> Path:
    """DAG 源目录: 优先环境变量, 否则 runbooks/dags."""
    env = os.environ.get("AIOPS_DAG_SOURCE_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent.parent / "dags"


def _default_cache_dir() -> Path:
    """默认缓存目录: 优先环境变量, 否则 <repo>/.runtime/audit/aiops-cruise/runbooks/dag-cache."""
    env = os.environ.get("AIOPS_DAG_CACHE_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[3] / ".runtime" / "audit" / "aiops-cruise" / "runbooks" / "dag-cache"


def _require_str(value: Any, label: str) -> str:
    """非空字符串校验 (fail fast)."""
    if not isinstance(value, str) or not value.strip():
        raise DagValidationError(f"{label} 必须是非空字符串")
    return value


def _topological_order(steps: list[dict]) -> list[str]:
    """Kahn 拓扑排序; 同层保持源文件声明顺序. 有环抛 DagValidationError."""
    ids = [step["id"] for step in steps]
    in_degree = {step["id"]: len(step["deps"]) for step in steps}
    dependents: dict[str, list[str]] = {step_id: [] for step_id in ids}
    for step in steps:
        for dep in step["deps"]:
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


def compile_dag(source: dict) -> dict:
    """纯函数: 校验 + 归一化 DAG 源字典, 输出带 execution_order 的编译结果.

    校验规则:
      - 顶层必须含 runbook_id/version/steps/verify; lock_key 缺省回填 runbook_id
      - steps 非空; 每步含 id/type/cli/deps; id 唯一; deps 引用已存在 id
      - type=exec 的步骤必须声明非空 whitelist_id 与 undo (Safety=0 零容忍)
      - 仅校验"是否声明", 不判定级别 (L0/L1 归 T6)
    """
    if not isinstance(source, dict):
        raise DagValidationError("DAG 源必须是 dict")
    for field in _REQUIRED_TOP:
        if field not in source:
            raise DagValidationError(f"DAG 缺少必填字段: {field}")

    runbook_id = _require_str(source["runbook_id"], "runbook_id")
    version = _require_str(source["version"], "version")
    _require_str(source["verify"], "verify")

    steps = source["steps"]
    if not isinstance(steps, list) or not steps:
        raise DagValidationError("steps 必须是非空列表")

    seen: set[str] = set()
    for index, step in enumerate(steps):
        label = f"steps[{index}]"
        if not isinstance(step, dict):
            raise DagValidationError(f"{label} 必须是 dict")
        for field in _REQUIRED_STEP:
            if field not in step:
                raise DagValidationError(f"{label} 缺少必填字段: {field}")
        step_id = _require_str(step["id"], f"{label}.id")
        _require_str(step["type"], f"{label}.type")
        _require_str(step["cli"], f"{label}.cli")
        if step_id in seen:
            raise DagValidationError(f"重复的 step id: {step_id}")
        seen.add(step_id)

        deps = step["deps"]
        if not isinstance(deps, list) or any(not isinstance(dep, str) for dep in deps):
            raise DagValidationError(f"{label}.deps 必须是字符串列表")

        if step["type"] == _EXEC_TYPE:
            whitelist_id = step.get("whitelist_id")
            undo = step.get("undo")
            if not isinstance(whitelist_id, str) or not whitelist_id.strip():
                raise DagValidationError(f"exec 步骤 {step_id} 必须声明非空 whitelist_id")
            if not isinstance(undo, str) or not undo.strip():
                raise DagValidationError(f"exec 步骤 {step_id} 必须声明非空 undo")

    for step in steps:
        for dep in step["deps"]:
            if dep not in seen:
                raise DagValidationError(f"step {step['id']} 的 dep '{dep}' 不存在")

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


def _read_cache(cache_file: Path, expected_sha: str) -> dict | None:
    """命中返回 DAG; 缺失/损坏/sha 不符返回 None (触发重编译)."""
    try:
        lines = cache_file.read_text(encoding="utf-8").splitlines()
        if len(lines) != 2:
            return None
        meta = json.loads(lines[0])
        if not isinstance(meta, dict) or meta.get("source_sha256") != expected_sha:
            return None
        dag = json.loads(lines[1])
        return dag if isinstance(dag, dict) else None
    except (OSError, ValueError, TypeError):
        return None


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
    源文件缺失抛 RunbookNotFound.
    """
    source_file = _source_dir() / f"{runbook_id}.json"
    if not source_file.is_file():
        raise RunbookNotFound(f"runbook '{runbook_id}' 源文件不存在: {source_file}")

    cache_root = Path(cache_dir) if cache_dir is not None else _default_cache_dir()
    cache_file = cache_root / f"{runbook_id}.jsonl"

    source_bytes = source_file.read_bytes()
    source_sha = hashlib.sha256(source_bytes).hexdigest()

    if not refresh:
        cached = _read_cache(cache_file, source_sha)
        if cached is not None:
            return cached

    source = json.loads(source_bytes)
    if not isinstance(source, dict):
        raise DagValidationError("DAG 源 JSON 顶层必须是对象")
    dag = compile_dag(source)
    meta = {
        "source_sha256": source_sha,
        "compiled_at": datetime.now(UTC).isoformat(),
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
    except (RunbookNotFound, DagValidationError, ValueError, TypeError, OSError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
