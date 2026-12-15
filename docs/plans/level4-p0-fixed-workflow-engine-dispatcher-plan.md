# Level 4 P0 PLAN — 固化工作流引擎 + 预授权白名单

> **关联**: [SPEC](level4-p0-fixed-workflow-engine.md) · [ADR-002](../architecture/ADR-002-fixed-workflow-engine.md) · [TODO.md](../../TODO.md) Level 4 P0
> **范围**: 本轮只交付 **T1 / P0-1.1 `runbook-dispatcher.py`（DAG 编译 + 缓存）**；T2–T8 保持未开始，不在本轮实现。

---

## 1. 契约来源（已冻结）

| 项 | 来源 | 结论 |
|---|---|---|
| DAG schema | SPEC §2.2 | `{runbook_id, version, steps[{id,type,cli,deps,whitelist_id,undo}], verify, lock_key}` |
| 性能 | SPEC §2.3 | 缓存命中 < 10ms；未命中编译 < 100ms |
| DAG 来源 | ADR-002 §2.2 | runbook 的预编译 JSON（不现场跑 `--dry-run`、不调 LLM/云 API） |
| 组件职责 | SPEC §2.3 / ADR-002 §2.4 C4 | runbook 选择路由 + DAG 缓存加载/未命中编译 |
| 安全 | AGENTS.md §8.1 / SPEC §6 | `exec` 步骤必须声明 `whitelist_id` + `undo`；白名单外不静默执行 |

**ADR/SPEC 差异处理**：ADR 把 C4 描述为「选择路由」，SPEC 把 dispatcher 描述为「查 DAG 缓存→编译」。两者不冲突——本轮交付物同时提供 `--runbook <id>`（路由）与 `get_dag()`（缓存/编译），执行语义仍归 `workflow-runner.py`（T2），本轮不改它。

---

## 2. 设计决策

| # | 决策 | 备选 | 理由 |
|---|---|---|---|
| D1 | DAG 源为 checked-in JSON：`alicloud-aiops-cruise/runbooks/dags/<runbook_id>.json` | 现场跑 runbook `--dry-run` | 零 LLM / 零云调用；DAG 可审计、可回归；符合 ADR「预编译 JSON」 |
| D2 | 缓存目录优先级：`AIOPS_DAG_CACHE_DIR` → `ALIYUN_SKILLS_RUNTIME_ROOT` → `SKILLS_DIR` → 推断 `.runtime` fallback；默认落点 `<runtime_root>/audit/aiops-cruise/runbooks/dag-cache` | 内存缓存 | 跨进程共享；沿用 Sprint 18/19 `runtime_root.get_runtime_root()` 的运行时根目录约定（stdlib-only 复刻其优先级，不 import `_shared`） |
| D3 | 缓存文件首行 metadata（`source_sha256`,`compiled_at`,`version`）+ 次行 DAG；源哈希不匹配即重编译 | 按 TTL 过期 | 源变更即刻失效，杜绝陈旧 DAG 导致误执行（Safety） |
| D4 | 原子写：`tempfile.NamedTemporaryFile(dir=...) + os.replace` | 直接 `write_text` | 防并发读半文件；与最近 P2-11 并发修复同源 |
| D5 | `compile_dag()` 纯函数：校验 + 归一化 + Kahn 拓扑排序出 `execution_order` | 副作用式编译 | 可单测、可复用；失败不落缓存 |
| D6 | 仅 stdlib；不依赖 `_shared` 的云路径 | 复用 `q_cached` | DAG 编译与云缓存无关，避免隐式耦合 |

---

## 3. 实施步骤（TDD）

| Step | Action | Verification gate |
|---|---|---|
| T1.1 | 写 `runbooks/scripts/test_runbook_dispatcher.py`：RED 用例覆盖校验、拓扑、缓存命中/失效、未知 runbook、CLI | `python3 -m unittest test_runbook_dispatcher -v` → **必须失败** |
| T1.2 | 新增 `runbooks/dags/rds-disk-cleanup.json`（SPEC §2.2 示例的规范化实例，含 W-02/undo） | 文件存在且 `json.load` 成功 |
| T1.3 | 实现 `runbook-dispatcher.py`：`DagValidationError`, `RunbookNotFoundError`, `compile_dag`, `get_dag`, `list_runbooks`, `main()` | GREEN：同套件全过 |
| T1.4 | 缓存延迟测量：100 次 `get_dag()` 命中取均值 | 均值 < 10ms（SPEC §2.3 绝对上界，不用相对比较） |
| T1.5 | CLI 烟测：`--list` / `--runbook rds-disk-cleanup` / `--refresh` / 未知 id | 输出合法 JSON；未知 id exit 2 |
| T1.6 | `TODO.md` P0-1.1 打勾 + 简述 | 与磁盘实现一致 |

**禁止**：写未验证的 `--dry-run` 调用；在缓存里存 Python 对象（pickle）；让 `exec` 步骤无 `whitelist_id` 通过校验；改动 `workflow-runner.py` / `cruise-orchestrator.py`（属 T2/T4）。

---

## 4. 测试保真要求（GCL Test Fidelity）

- 测试用**真实 DAG 源文件**写进 `tempfile.TemporaryDirectory()`，不 mock `json.load` 的返回形状。
- `writer→reader` round-trip：先 `get_dag()` 写缓存，再用**新实例**读缓存，断言两者 DAG 一致。
- 缓存命中判据用 `unittest.mock.patch.object` 计数 `compile_dag` 调用，不靠字符串/源码文本。
- 缓存失效判据：真改源文件字节后 `get_dag()` 必须重编译（源 sha 变化）。
- 不新增「测试专用的假 DSL」；所有断言针对真实公开函数与 CLI 输出。

---

## 5. 风险与回滚

| 风险 | 缓解 |
|---|---|
| DAG 源与 runbook 实际行为漂移 | 源哈希进缓存 metadata；每份 DAG 附 `version`；变更须重跑 T1.6 测试 |
| 并发两个进程同时编译 | 原子写 + 源哈希校验；最坏情况各写一次，读者不会读到半文件 |
| 误把 L2/L3 操作标成 L1 | `compile_dag` 只校验「exec 必须有 whitelist_id」，**不判定级别**；级别判定属 T6，本轮不越界 |
| 回滚 | 本轮只新增文件 + TODO.md 一行；删除新增文件即完整回滚 |

---

## 6. 完成定义（DoD）

- [ ] RED → GREEN 全流程有据（未修树的失败输出 + 修复后全绿）
- [ ] 2 名 Critic 独立评审通过（Correctness / Safety / Contract alignment）
- [ ] `python3 -m unittest test_runbook_dispatcher -v` 全绿
- [ ] 缓存命中均值 < 10ms，有实测数字
- [ ] CLI 三个路径实测通过（list / runbook / unknown）
- [ ] TODO.md P0-1.1 同步；独立 commit
