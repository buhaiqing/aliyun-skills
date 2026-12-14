# PLAN — verify-gate-teeth.py 并发安全

> 上游 SPEC：`docs/specs/verify-gate-teeth-concurrency.md` · 实施：GCL（Generator 经济型 + 2 Critic 并行异构）

---

## 1. 涉及文件

| 文件 | 改动 |
|---|---|
| `alicloud-landing-zone-ops/scripts/verify-gate-teeth.py` | 改为临时副本执行，删除还原链路 |
| `alicloud-landing-zone-ops/scripts/verify-gate-teeth_concurrency_test.py`（新增） | 并发回归测试：两实例同时跑 + 真实目录 sha 不变 |
| `TODO.md` | 同步登记（AGENTS.md §11 F8） |
| `docs/specs/verify-gate-teeth-concurrency.md` / `docs/plans/verify-gate-teeth-concurrency-plan.md` | Spec/Plan 产物 |

## 2. 任务分解

### Task 1 — 副本隔离（Generator）
- `import shutil, tempfile`；新增 `IGNORE = shutil.ignore_patterns("__pycache__", ".runtime", ".git")`
- `run_gate(args, cwd)` 接收 `cwd: Path`，`subprocess.run(..., cwd=cwd)`
- `main()` 非 list 分支：`with tempfile.TemporaryDirectory(prefix="lz-teeth-") as td:` → `work = Path(td)/SKILL_ROOT.name` → `shutil.copytree(SKILL_ROOT, work, ignore=IGNORE)`
- 用例循环：`target = work / c.target`；去掉 `original/before/after/sha/RESTORE_FAIL`；`finally` 块整体删除（副本自动清理）
- 锚点检查与打印保持原样
- **验证点**：`python3 scripts/verify-gate-teeth.py` ⇒ `killed=8/8 survived=0 harness_error=0` rc=0
- **GCL Critic 追加（round 1）**：`make_work()` 复制被 `../../<name>/` 引用的兄弟 skill（不用符号链接，杜绝写穿），恢复 `../../alicloud-ram-ops/` 解析；否则 case 8 pristine 副本即红、恒真假绿。`test_pristine_copy_gates_are_green` 覆盖全部 6 个门禁；变异读写改回字节级以保行尾

### Task 2 — 并发回归测试（Generator，TDD RED 先行）
- 测试文件用 `unittest`（仓库 Python 基线，无新依赖）
- `test_two_instances_run_concurrently`: `subprocess.Popen` 同时起 2 个 harness，均 `communicate(timeout=120)`，断言 rc=0 且 stdout 含 `killed=8/8`
- `test_real_tree_unchanged`: 运行前后对 skill 目录所有文件 sha256 映射比较，断言相等
- `test_no_injection_residue`: 断言 `git status --porcelain` 为空、注入片段（如 `--AccountUid`）不在真实文件中
- **验证点（RED）**：在改动前写测试并跑 ⇒ 当前实现应 FAIL（并发实例互相干扰 / 真实目录被写）；改动后 GREEN
- **注意**：测试必须验证真实行为，禁止把 `count` 断言写死为恒真；用真实两进程与真实 sha

### Task 3 — GCL 评审
- Generator 完成后并行派 2 Critic（不同维度）：①正确性/测试保真 ②并发安全/破坏性/回归
- 每轮 Critic 结论注入 Generator 修复；≤3 轮；Safety=0 立即中止
- **验证点**：Critic 六维打分，`safety=1`，`test_fidelity>=0.5`

### Task 4 — 收尾门禁
- `python3 scripts/verify-gate-teeth.py`（单次）· 并发测试 · `python3 scripts/verify-acceptance.sh`
- `python3 -m py_compile` · `git status` 干净（除有意改动）· TODO.md 同步
- **验证点**：全绿后 commit

## 3. 风险 / 回滚
- 副本运行若某门禁因路径变化失败 ⇒ 立即回退该文件到 HEAD，改走「锁文件」备选方案（已在 SPEC §4 记录）
- 回归测试若在某些 CI 上因进程资源不足超时 ⇒ 用 `--list` 之外的最小并发（2 实例）保持低成本

## 4. GCL 模型公示
- Generator：`aliyun-coding/qwen3.7-plus`（`@task` 经济型）
- Critic-1：`minimax-cn/MiniMax-M2.7`（`@judge`，异构旗舰）
- Critic-2：`opencode-go/iceman-contributor-free:high`（`@slow`，异构旗舰）
- 最大轮次 3；Orchestrator = 主 Agent
