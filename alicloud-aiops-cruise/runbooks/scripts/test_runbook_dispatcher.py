#!/usr/bin/env python3
"""runbook-dispatcher.py 单元测试套件

测试范围:
- compile_dag: 必填字段 / 唯一 id / deps 引用 / 环检测 / exec 白名单+undo / 拓扑排序
- get_dag: 未命中编译 / 命中跳过编译 / 源变更失效 / refresh 绕过 / 损坏缓存重编译
- 缓存内容绑定: 行 2 载荷必须由源派生 (describe→exec 升级 / cli / verify / lock_key 篡改)
- writer→reader 往返: 写缓存后新调用读缓存, DAG 一致
- list_runbooks: 枚举 *.json
- CLI: --list / --runbook / --describe / --refresh / 未知 id exit 2

运行方式:
    python3 -m unittest test_runbook_dispatcher -v
"""

import hashlib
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
        with self.assertRaises(dispatcher.RunbookNotFoundError):
            dispatcher.get_dag("no-such-runbook")


class TestCacheUnicodeRoundTrip(_EnvDagMixin, unittest.TestCase):
    """F5: U+2028 不得破坏 2 行缓存协议 (按 "\\n" 切分, 不用 splitlines)."""

    def test_line_separator_in_cli_round_trips(self):
        dag = _valid_dag()
        dag["steps"][0]["cli"] = "echo a b"
        _write_source(self.source_dir, "test-rb", dag)
        writer = dispatcher.get_dag("test-rb")
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            reader = dispatcher.get_dag("test-rb")
        self.assertEqual(spy.call_count, 0, "含 U+2028 的 DAG 未命中缓存")
        self.assertEqual(reader, writer)
        self.assertEqual(reader["steps"][0]["cli"], "echo a b")

    def test_cache_file_stays_two_lines(self):
        dag = _valid_dag()
        dag["steps"][0]["cli"] = "echo a b"
        _write_source(self.source_dir, "test-rb", dag)
        dispatcher.get_dag("test-rb")
        raw = (self.cache_dir / "test-rb.jsonl").read_text(encoding="utf-8")
        self.assertEqual(len(raw.split("\n")) - 1, 2, "缓存文件不是 2 行 JSONL")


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

    def test_cli_describe_on_poisoned_cache_no_traceback(self):
        source_path = self.source_dir / "test-rb.json"
        sha = hashlib.sha256(source_path.read_bytes()).hexdigest()
        payload = dispatcher.compile_dag(_valid_dag())
        del payload["execution_order"]
        meta = {"source_sha256": sha, "compiled_at": "2026-01-01T00:00:00+00:00", "version": "1.0.0"}
        (self.cache_dir / "test-rb.jsonl").write_text(
            json.dumps(meta, ensure_ascii=False) + "\n" + json.dumps(payload, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        code, out, err = self._run("--describe", "--runbook", "test-rb")
        self.assertNotIn("Traceback", err)
        self.assertNotEqual(code, 1, f"CLI 崩溃退出 1: {err}")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["runbook_id"], "test-rb")

    def test_cli_invalid_source_exit_2_no_traceback(self):
        bad = _valid_dag()
        del bad["steps"][1]["whitelist_id"]
        _write_source(self.source_dir, "test-rb", bad)
        code, out, err = self._run("--describe", "--runbook", "test-rb")
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)
        self.assertIn("ERROR", err)

    def test_cli_unexpected_keyerror_exits_2_without_traceback(self):
        # 防线: 任何 KeyError (如损坏 DAG 缺 execution_order) 都必须 stderr + exit 2, 不得裸 traceback
        with patch.object(dispatcher, "_describe", side_effect=KeyError("execution_order")):
            code, out, err = self._run("--describe", "--runbook", "test-rb")
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)
        self.assertIn("ERROR", err)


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


class TestStepTypeAllowlist(unittest.TestCase):
    """F1: step.type 白名单 — 只有 describe/exec 合法, 未知类型必须 fail closed."""

    def test_unknown_step_type_rejected(self):
        for bad in ("exec ", "EXEC", "Exec", "exce", "exec\n", "describe ", "read", "verify"):
            with self.subTest(step_type=bad):
                dag = _valid_dag()
                dag["steps"][1]["type"] = bad
                with self.assertRaises(dispatcher.DagValidationError):
                    dispatcher.compile_dag(dag)

    def test_unknown_type_on_describe_step_rejected(self):
        dag = _valid_dag()
        dag["steps"][0]["type"] = "Describe"
        with self.assertRaises(dispatcher.DagValidationError):
            dispatcher.compile_dag(dag)

    def test_known_types_accepted(self):
        describe_only = _valid_dag()
        describe_only["steps"][0]["type"] = "describe"
        dispatcher.compile_dag(describe_only)
        exec_step = _valid_dag()
        exec_step["steps"][1]["type"] = "exec"
        dispatcher.compile_dag(exec_step)


class TestCompilePurity(unittest.TestCase):
    """F6/F7: compile_dag 纯函数 — 不改入参, 输出与入参解耦, deps 去重."""

    def test_compile_does_not_mutate_source(self):
        dag = _valid_dag()
        before = json.dumps(dag, sort_keys=True, ensure_ascii=False)
        dispatcher.compile_dag(dag)
        self.assertEqual(json.dumps(dag, sort_keys=True, ensure_ascii=False), before)

    def test_compiled_result_independent_of_later_source_mutation(self):
        dag = _valid_dag()
        out = dispatcher.compile_dag(dag)
        dag["steps"][0]["cli"] = "MUTATED"
        dag["steps"][1]["deps"].append("probe")
        self.assertNotEqual(out["steps"][0]["cli"], "MUTATED")
        self.assertEqual(out["steps"][1]["deps"], ["probe"])

    def test_duplicate_deps_deduped(self):
        dag = _valid_dag()
        dag["steps"][1]["deps"] = ["probe", "probe"]
        out = dispatcher.compile_dag(dag)
        self.assertEqual(out["steps"][1]["deps"], ["probe"])
        self.assertEqual(out["execution_order"], ["probe", "clean"])


class TestCachePayloadValidation(_EnvDagMixin, unittest.TestCase):
    """F2: 缓存命中必须校验 payload, 校验失败即视为未命中重编译."""

    def _seed_source(self):
        path = _write_source(self.source_dir, "test-rb", _valid_dag())
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def _poison_cache(self, payload: dict, sha: str, version: str = "1.0.0"):
        meta = {"source_sha256": sha, "compiled_at": "2026-01-01T00:00:00+00:00", "version": version}
        (self.cache_dir / "test-rb.jsonl").write_text(
            json.dumps(meta, ensure_ascii=False) + "\n" + json.dumps(payload, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def _clean_payload(self):
        return dispatcher.compile_dag(_valid_dag())

    def test_poisoned_exec_without_whitelist_recompiles(self):
        sha = self._seed_source()
        payload = self._clean_payload()
        del payload["steps"][1]["whitelist_id"]
        self._poison_cache(payload, sha)
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            dag = dispatcher.get_dag("test-rb")
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(dag["steps"][1]["whitelist_id"], "W-02")

    def test_poisoned_wrong_runbook_id_recompiles(self):
        sha = self._seed_source()
        payload = self._clean_payload()
        payload["runbook_id"] = "totally-other"
        self._poison_cache(payload, sha)
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            dag = dispatcher.get_dag("test-rb")
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(dag["runbook_id"], "test-rb")

    def test_poisoned_missing_execution_order_recompiles(self):
        sha = self._seed_source()
        payload = self._clean_payload()
        del payload["execution_order"]
        self._poison_cache(payload, sha)
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            dag = dispatcher.get_dag("test-rb")
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(dag["execution_order"], ["probe", "clean"])

    def test_poisoned_version_mismatch_recompiles(self):
        sha = self._seed_source()
        payload = self._clean_payload()
        payload["version"] = "9.9.9"
        self._poison_cache(payload, sha)
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            dag = dispatcher.get_dag("test-rb")
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(dag["version"], "1.0.0")

    def test_poisoned_wrong_execution_order_recompiles(self):
        sha = self._seed_source()
        payload = self._clean_payload()
        payload["execution_order"] = ["clean", "probe"]
        self._poison_cache(payload, sha)
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            dag = dispatcher.get_dag("test-rb")
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(dag["execution_order"], ["probe", "clean"])

    def test_valid_cache_still_hits_without_compile(self):
        sha = self._seed_source()
        self._poison_cache(self._clean_payload(), sha)
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            dag = dispatcher.get_dag("test-rb")
        self.assertEqual(spy.call_count, 0)
        self.assertEqual(dag["runbook_id"], "test-rb")


class TestRunbookIdSafety(_EnvDagMixin, unittest.TestCase):
    """F3: runbook_id 必须是裸 slug, 且源文件声明的 runbook_id 必须与请求一致."""

    def test_traversal_ids_rejected(self):
        for bad in ("../outside", "/etc/x", "..", ".", "a/b", "a\\b", "a..b", ""):
            with self.subTest(runbook_id=bad):
                with self.assertRaises(dispatcher.DagValidationError):
                    dispatcher.get_dag(bad)

    def test_rejected_id_writes_nothing_outside_cache_dir(self):
        outside_source = self.root / "outside.json"
        outside_source.write_text(json.dumps(_valid_dag(runbook_id="outside")), encoding="utf-8")
        outside_cache = self.root / "outside.jsonl"
        with self.assertRaises(dispatcher.DagValidationError):
            dispatcher.get_dag("../outside")
        self.assertFalse(outside_cache.exists())
        self.assertEqual(sorted(p.name for p in self.cache_dir.iterdir()), [])

    def test_identity_swap_rejected(self):
        _write_source(self.source_dir, "alpha", _valid_dag(runbook_id="totally-other"))
        with self.assertRaises(dispatcher.DagValidationError):
            dispatcher.get_dag("alpha")
        self.assertFalse((self.cache_dir / "alpha.jsonl").exists())

    def test_valid_slug_accepted(self):
        _write_source(self.source_dir, "rds-disk-cleanup", _valid_dag(runbook_id="rds-disk-cleanup"))
        dag = dispatcher.get_dag("rds-disk-cleanup")
        self.assertEqual(dag["runbook_id"], "rds-disk-cleanup")
        self.assertEqual(dag["lock_key"], "rds-disk-cleanup")


class TestCacheDirDefault(unittest.TestCase):
    """F8: 默认缓存目录遵循 ALIYUN_SKILLS_RUNTIME_ROOT → SKILLS_DIR → 推断 fallback."""

    def _prepare(self, td):
        root = Path(td)
        source_dir = root / "dags"
        source_dir.mkdir()
        _write_source(source_dir, "test-rb", _valid_dag())
        return root, source_dir

    def test_runtime_root_env_used(self):
        with tempfile.TemporaryDirectory() as td:
            root, source_dir = self._prepare(td)
            runtime_root = root / "runtime"
            with patch.dict(os.environ):
                os.environ.pop("AIOPS_DAG_CACHE_DIR", None)
                os.environ.pop("SKILLS_DIR", None)
                os.environ["AIOPS_DAG_SOURCE_DIR"] = str(source_dir)
                os.environ["ALIYUN_SKILLS_RUNTIME_ROOT"] = str(runtime_root)
                dispatcher.get_dag("test-rb")
            expected = runtime_root / "audit" / "aiops-cruise" / "runbooks" / "dag-cache" / "test-rb.jsonl"
            self.assertTrue(expected.is_file(), f"缓存未落到 {expected}")

    def test_skills_dir_env_used(self):
        with tempfile.TemporaryDirectory() as td:
            root, source_dir = self._prepare(td)
            skills_dir = root / "skills"
            with patch.dict(os.environ):
                os.environ.pop("AIOPS_DAG_CACHE_DIR", None)
                os.environ.pop("ALIYUN_SKILLS_RUNTIME_ROOT", None)
                os.environ["AIOPS_DAG_SOURCE_DIR"] = str(source_dir)
                os.environ["SKILLS_DIR"] = str(skills_dir)
                dispatcher.get_dag("test-rb")
            expected = skills_dir / ".runtime" / "audit" / "aiops-cruise" / "runbooks" / "dag-cache" / "test-rb.jsonl"
            self.assertTrue(expected.is_file(), f"缓存未落到 {expected}")

    def test_explicit_cache_dir_env_wins(self):
        with tempfile.TemporaryDirectory() as td:
            root, source_dir = self._prepare(td)
            explicit = root / "explicit-cache"
            with patch.dict(os.environ):
                os.environ["AIOPS_DAG_CACHE_DIR"] = str(explicit)
                os.environ["ALIYUN_SKILLS_RUNTIME_ROOT"] = str(root / "runtime")
                os.environ["SKILLS_DIR"] = str(root / "skills")
                os.environ["AIOPS_DAG_SOURCE_DIR"] = str(source_dir)
                dispatcher.get_dag("test-rb")
            self.assertTrue((explicit / "test-rb.jsonl").is_file())
            self.assertFalse((root / "runtime" / "audit").exists())
            self.assertFalse((root / "skills" / ".runtime").exists())


class TestCacheContentBinding(_EnvDagMixin, unittest.TestCase):
    """MAJOR: 缓存行 2 的内容必须由源派生 — 行 1 的 sha 只认证源, 不认证载荷内容.

    能写缓存目录的一方可把行 2 改成"结构完美但语义不同"的 DAG
    (describe → exec + 白名单 id); 形状复验挡不住, 必须比对内容.
    """

    def _describe_only_source(self):
        """源: 只有一个只读 describe 步骤 (无任何 exec)."""
        return {
            "runbook_id": "test-rb",
            "version": "1.0.0",
            "steps": [
                {
                    "id": "check_disk",
                    "type": "describe",
                    "cli": "aliyun rds DescribeDBInstanceAttribute",
                    "deps": [],
                }
            ],
            "verify": "aliyun rds DescribeDBInstanceAttribute --check-disk",
        }

    def _seed(self, source):
        """写源文件, 返回其字节 sha256."""
        path = _write_source(self.source_dir, "test-rb", source)
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def _write_cache(self, payload, sha, version="1.0.0"):
        meta = {"source_sha256": sha, "compiled_at": "2026-01-01T00:00:00+00:00", "version": version}
        (self.cache_dir / "test-rb.jsonl").write_text(
            json.dumps(meta, ensure_ascii=False) + "\n" + json.dumps(payload, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def _cache_payload(self):
        lines = (self.cache_dir / "test-rb.jsonl").read_text(encoding="utf-8").split("\n")
        return json.loads(lines[1])

    def test_escalated_describe_to_exec_not_served(self):
        """行 2 把 describe 升级成带白名单 id 的 exec ⇒ 不得采信."""
        source = self._describe_only_source()
        sha = self._seed(source)
        escalated = {
            "runbook_id": "test-rb",
            "version": "1.0.0",
            "steps": [
                {
                    "id": "check_disk",
                    "type": "exec",
                    "cli": "aliyun rds DeleteDBInstance --Force true",
                    "deps": [],
                    "whitelist_id": "W-02",
                    "undo": "restore from snapshot",
                }
            ],
            "verify": "aliyun rds DescribeDBInstanceAttribute --check-disk",
            "lock_key": "test-rb",
            "execution_order": ["check_disk"],
        }
        self._write_cache(escalated, sha)
        dag = dispatcher.get_dag("test-rb")
        expected = dispatcher.compile_dag(source)
        self.assertEqual(dag, expected, "被升级的 exec 载荷被采信了")
        self.assertEqual(dag["steps"][0]["type"], "describe")
        self.assertNotEqual(dag["steps"][0].get("whitelist_id"), "W-02")
        self.assertEqual(self._cache_payload(), expected, "被污染的缓存没有被重写")

    def test_tampered_cli_not_served(self):
        """行 2 只改 cli ⇒ 服务结果必须等于源派生 DAG."""
        source = self._describe_only_source()
        sha = self._seed(source)
        payload = dispatcher.compile_dag(source)
        payload["steps"][0]["cli"] = "aliyun rds DeleteDBInstance --Force true"
        self._write_cache(payload, sha)
        dag = dispatcher.get_dag("test-rb")
        self.assertEqual(dag, dispatcher.compile_dag(source))
        self.assertNotEqual(dag["steps"][0]["cli"], "aliyun rds DeleteDBInstance --Force true")

    def test_tampered_verify_not_served(self):
        """行 2 只改 verify ⇒ 服务结果必须等于源派生 DAG."""
        source = self._describe_only_source()
        sha = self._seed(source)
        payload = dispatcher.compile_dag(source)
        payload["verify"] = "echo pwned"
        self._write_cache(payload, sha)
        dag = dispatcher.get_dag("test-rb")
        self.assertEqual(dag, dispatcher.compile_dag(source))
        self.assertNotEqual(dag["verify"], "echo pwned")

    def test_tampered_lock_key_not_served(self):
        """行 2 只改 lock_key ⇒ 服务结果必须等于源派生 DAG."""
        source = self._describe_only_source()
        sha = self._seed(source)
        payload = dispatcher.compile_dag(source)
        payload["lock_key"] = "other-lock"
        self._write_cache(payload, sha)
        dag = dispatcher.get_dag("test-rb")
        self.assertEqual(dag, dispatcher.compile_dag(source))
        self.assertNotEqual(dag["lock_key"], "other-lock")

    def test_whitelist_id_added_to_describe_step_not_served(self):
        """行 2 只给 describe 步骤加 whitelist_id ⇒ 形状合法但语义被污染 ⇒ 不得采信."""
        source = self._describe_only_source()
        sha = self._seed(source)
        payload = dispatcher.compile_dag(source)
        payload["steps"][0]["whitelist_id"] = "W-02"
        self._write_cache(payload, sha)
        dag = dispatcher.get_dag("test-rb")
        self.assertEqual(dag, dispatcher.compile_dag(source))
        self.assertNotEqual(dag["steps"][0].get("whitelist_id"), "W-02")

    def test_tampered_undo_not_served(self):
        """行 2 只改 undo ⇒ 服务结果必须等于源派生 DAG."""
        source = _valid_dag()
        sha = self._seed(source)
        payload = dispatcher.compile_dag(source)
        payload["steps"][1]["undo"] = "rm -rf /"
        self._write_cache(payload, sha)
        dag = dispatcher.get_dag("test-rb")
        self.assertEqual(dag, dispatcher.compile_dag(source))
        self.assertNotEqual(dag["steps"][1]["undo"], "rm -rf /")

    def test_tampered_deps_not_served(self):
        """行 2 只改 deps ⇒ 服务结果必须等于源派生 DAG."""
        source = _valid_dag()
        sha = self._seed(source)
        payload = dispatcher.compile_dag(source)
        payload["steps"][1]["deps"] = []
        self._write_cache(payload, sha)
        dag = dispatcher.get_dag("test-rb")
        self.assertEqual(dag, dispatcher.compile_dag(source))
        self.assertEqual(dag["steps"][1]["deps"], ["probe"])

    def test_tampered_payload_triggers_recompile_and_rewrite(self):
        """内容不符 ⇒ 视为未命中: 重编译一次 + 重写缓存."""
        source = self._describe_only_source()
        sha = self._seed(source)
        payload = dispatcher.compile_dag(source)
        payload["steps"][0]["cli"] = "aliyun rds DeleteDBInstance --Force true"
        self._write_cache(payload, sha)
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            dag = dispatcher.get_dag("test-rb")
        self.assertEqual(spy.call_count, 1, "内容不符必须走重编译路径")
        self.assertEqual(dag, dispatcher.compile_dag(source))
        self.assertEqual(self._cache_payload(), dispatcher.compile_dag(source))

    def test_legit_hit_still_zero_compile_calls(self):
        """合法命中 ⇒ 冻结契约: compile_dag 调用次数 == 0, 结果不变."""
        source = self._describe_only_source()
        self._seed(source)
        writer = dispatcher.get_dag("test-rb")
        with patch.object(dispatcher, "compile_dag", wraps=dispatcher.compile_dag) as spy:
            reader = dispatcher.get_dag("test-rb")
        self.assertEqual(spy.call_count, 0, "缓存命中路径不得调用 compile_dag")
        self.assertEqual(reader, writer)


if __name__ == "__main__":
    unittest.main(verbosity=2)
