#!/usr/bin/env python3
"""runbook-dispatcher.py 单元测试套件

测试范围:
- compile_dag: 必填字段 / 唯一 id / deps 引用 / 环检测 / exec 白名单+undo / 拓扑排序
- get_dag: 未命中编译 / 命中跳过编译 / 源变更失效 / refresh 绕过 / 损坏缓存重编译
- writer→reader 往返: 写缓存后新调用读缓存, DAG 一致
- list_runbooks: 枚举 *.json
- CLI: --list / --runbook / --describe / --refresh / 未知 id exit 2

运行方式:
    python3 -m unittest test_runbook_dispatcher -v
"""

import importlib
import io
import json
import os
import statistics
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

# 模块文件名含连字符, 只能用 importlib 导入
dispatcher = importlib.import_module("runbook-dispatcher")


def _valid_dag(**overrides):
    """构造一份合法 DAG 源字典 (默认不含 lock_key, 用于测默认值)."""
    dag = {
        "runbook_id": "test-rb",
        "version": "1.0.0",
        "steps": [
            {
                "id": "probe",
                "type": "describe",
                "cli": "aliyun rds DescribeBinlogFiles",
                "deps": [],
                "whitelist_id": None,
            },
            {
                "id": "clean",
                "type": "exec",
                "cli": "CALL mysql.rds_cycle_binlog()",
                "deps": ["probe"],
                "whitelist_id": "W-02",
                "undo": "restore from snapshot",
            },
        ],
        "verify": "aliyun rds DescribeBinlogFiles --check-cleaned",
    }
    dag.update(overrides)
    return dag


def _write_source(source_dir, runbook_id, dag):
    """把 DAG 字典写成真实源文件, 返回 Path."""
    path = Path(source_dir) / f"{runbook_id}.json"
    path.write_text(json.dumps(dag, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


class _EnvDagMixin:
    """为测试提供临时 source/cache 目录并注入环境变量."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.source_dir = self.root / "dags"
        self.cache_dir = self.root / "cache"
        self.source_dir.mkdir()
        self.cache_dir.mkdir()
        self._env = patch.dict(
            os.environ,
            {
                "AIOPS_DAG_SOURCE_DIR": str(self.source_dir),
                "AIOPS_DAG_CACHE_DIR": str(self.cache_dir),
            },
        )
        self._env.start()
        self.addCleanup(self._env.stop)


class TestCompileDagValidation(unittest.TestCase):
    """DAG 编译期的纯校验与归一化."""

    def test_valid_dag_compiles(self):
        result = dispatcher.compile_dag(_valid_dag())
        self.assertEqual(result["runbook_id"], "test-rb")
        self.assertEqual(result["version"], "1.0.0")
        self.assertEqual(len(result["steps"]), 2)
        self.assertEqual(result["execution_order"], ["probe", "clean"])

    def test_required_top_fields(self):
        for field in ("runbook_id", "version", "steps", "verify"):
            with self.subTest(missing=field):
                dag = _valid_dag()
                del dag[field]
                with self.assertRaises(dispatcher.DagValidationError):
                    dispatcher.compile_dag(dag)

    def test_empty_steps_rejected(self):
        with self.assertRaises(dispatcher.DagValidationError):
            dispatcher.compile_dag(_valid_dag(steps=[]))

    def test_duplicate_step_ids_rejected(self):
        dag = _valid_dag()
        dag["steps"][1]["id"] = "probe"
        with self.assertRaises(dispatcher.DagValidationError):
            dispatcher.compile_dag(dag)

    def test_unknown_dep_rejected(self):
        dag = _valid_dag()
        dag["steps"][1]["deps"] = ["not-exist"]
        with self.assertRaises(dispatcher.DagValidationError):
            dispatcher.compile_dag(dag)

    def test_cycle_rejected(self):
        dag = _valid_dag()
        dag["steps"][0]["deps"] = ["clean"]
        with self.assertRaises(dispatcher.DagValidationError):
            dispatcher.compile_dag(dag)

    def test_exec_requires_whitelist_id(self):
        dag = _valid_dag()
        del dag["steps"][1]["whitelist_id"]
        with self.assertRaises(dispatcher.DagValidationError):
            dispatcher.compile_dag(dag)

    def test_exec_requires_undo(self):
        dag = _valid_dag()
        del dag["steps"][1]["undo"]
        with self.assertRaises(dispatcher.DagValidationError):
            dispatcher.compile_dag(dag)

    def test_default_lock_key(self):
        result = dispatcher.compile_dag(_valid_dag())
        self.assertEqual(result["lock_key"], "test-rb")

    def test_explicit_lock_key_preserved(self):
        result = dispatcher.compile_dag(_valid_dag(lock_key="custom-lock"))
        self.assertEqual(result["lock_key"], "custom-lock")

    def test_execution_order_diamond(self):
        dag = _valid_dag(
            steps=[
                {"id": "a", "type": "describe", "cli": "c1", "deps": [], "whitelist_id": None},
                {"id": "b", "type": "describe", "cli": "c2", "deps": ["a"], "whitelist_id": None},
                {"id": "c", "type": "describe", "cli": "c3", "deps": ["a"], "whitelist_id": None},
                {"id": "d", "type": "exec", "cli": "c4", "deps": ["b", "c"], "whitelist_id": "W-02", "undo": "u"},
            ]
        )
        order = dispatcher.compile_dag(dag)["execution_order"]
        self.assertEqual(order[0], "a")
        self.assertEqual(order[-1], "d")
        self.assertEqual(set(order[1:3]), {"b", "c"})

    def test_non_exec_without_undo_allowed(self):
        dag = _valid_dag()
        del dag["steps"][0]["whitelist_id"]  # describe 步骤无 whitelist_id 也合法
        result = dispatcher.compile_dag(dag)
        self.assertEqual(result["execution_order"], ["probe", "clean"])


class TestCache(_EnvDagMixin, unittest.TestCase):
    """缓存命中/失效/原子写/往返一致性."""

    def test_miss_compiles_and_writes_cache(self):
        _write_source(self.source_dir, "test-rb", _valid_dag())
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            dag = dispatcher.get_dag("test-rb")
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(dag["runbook_id"], "test-rb")
        self.assertTrue((self.cache_dir / "test-rb.jsonl").is_file())

    def test_cache_hit_skips_compile_roundtrip(self):
        _write_source(self.source_dir, "test-rb", _valid_dag())
        writer = dispatcher.get_dag("test-rb")
        # 新调用 (模拟新实例) 读缓存, 不应再编译
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            reader = dispatcher.get_dag("test-rb")
        self.assertEqual(spy.call_count, 0)
        self.assertEqual(reader, writer)

    def test_source_change_invalidates(self):
        _write_source(self.source_dir, "test-rb", _valid_dag())
        first = dispatcher.get_dag("test-rb")
        _write_source(self.source_dir, "test-rb", _valid_dag(version="2.0.0"))  # 真改源文件字节
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            second = dispatcher.get_dag("test-rb")
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(first["version"], "1.0.0")
        self.assertEqual(second["version"], "2.0.0")

    def test_refresh_bypasses_cache(self):
        _write_source(self.source_dir, "test-rb", _valid_dag())
        dispatcher.get_dag("test-rb")
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            dispatcher.get_dag("test-rb", refresh=True)
        self.assertEqual(spy.call_count, 1)

    def test_corrupt_cache_recompiles(self):
        _write_source(self.source_dir, "test-rb", _valid_dag())
        (self.cache_dir / "test-rb.jsonl").write_text("garbage\nnot-json\n", encoding="utf-8")
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            dag = dispatcher.get_dag("test-rb")
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(dag["runbook_id"], "test-rb")

    def test_cache_file_is_two_line_jsonl(self):
        _write_source(self.source_dir, "test-rb", _valid_dag())
        dispatcher.get_dag("test-rb")
        lines = (self.cache_dir / "test-rb.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 2)
        meta = json.loads(lines[0])
        self.assertIn("source_sha256", meta)
        self.assertIn("compiled_at", meta)
        self.assertEqual(meta["version"], "1.0.0")
        self.assertEqual(json.loads(lines[1])["runbook_id"], "test-rb")

    def test_unknown_runbook_raises(self):
        with self.assertRaises(dispatcher.RunbookNotFound):
            dispatcher.get_dag("no-such-runbook")


class TestListRunbooks(_EnvDagMixin, unittest.TestCase):
    def test_lists_only_json_basenames(self):
        for rid in ("alpha", "beta"):
            _write_source(self.source_dir, rid, _valid_dag(runbook_id=rid))
        (self.source_dir / "notes.md").write_text("x", encoding="utf-8")
        self.assertEqual(set(dispatcher.list_runbooks()), {"alpha", "beta"})


class TestCLI(_EnvDagMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        _write_source(self.source_dir, "test-rb", _valid_dag())

    def _run(self, *args):
        argv = ["runbook-dispatcher.py", *args]
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", argv), redirect_stdout(out), redirect_stderr(err):
            try:
                dispatcher.main()
                code = 0
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def test_cli_list(self):
        code, out, err = self._run("--list")
        self.assertEqual(code, 0, err)
        self.assertIn("test-rb", json.loads(out))

    def test_cli_runbook(self):
        code, out, err = self._run("--runbook", "test-rb")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["runbook_id"], "test-rb")

    def test_cli_describe(self):
        code, out, err = self._run("--describe", "--runbook", "test-rb")
        self.assertEqual(code, 0, err)
        summary = json.loads(out)
        self.assertEqual(summary["runbook_id"], "test-rb")
        self.assertIn("execution_order", summary)

    def test_cli_refresh(self):
        code, out, err = self._run("--runbook", "test-rb", "--refresh")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["runbook_id"], "test-rb")

    def test_cli_unknown_exit_2(self):
        code, out, err = self._run("--runbook", "no-such")
        self.assertEqual(code, 2)
        self.assertIn("no-such", err)


class TestCacheLatency(unittest.TestCase):
    """性能门禁: 100 次缓存命中均值 < 10ms (SPEC §2.3 绝对上界)."""

    def test_cache_hit_mean_under_10ms(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source_dir, cache_dir = root / "dags", root / "cache"
            source_dir.mkdir()
            cache_dir.mkdir()
            _write_source(source_dir, "test-rb", _valid_dag())
            env = patch.dict(os.environ, {"AIOPS_DAG_SOURCE_DIR": str(source_dir)})
            env.start()
            self.addCleanup(env.stop)
            dispatcher.get_dag("test-rb", cache_dir=cache_dir)  # warm up: 编译并写缓存
            samples_ms = []
            for _ in range(100):
                started = time.perf_counter()
                dispatcher.get_dag("test-rb", cache_dir=cache_dir)
                samples_ms.append((time.perf_counter() - started) * 1000)
        mean_ms = statistics.fmean(samples_ms)
        print(f"\n[PERF] 100 cache hits mean = {mean_ms:.4f} ms (limit < 10ms)")
        self.assertLess(mean_ms, 10.0, f"缓存命中均值 {mean_ms:.4f}ms 超过 10ms")


if __name__ == "__main__":
    unittest.main(verbosity=2)
