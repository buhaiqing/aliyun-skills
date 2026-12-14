# SPEC — verify-gate-teeth.py 并发安全

> 状态：Accepted · 日期：2026-12-14 · 上游：`AGENTS.md` §4 Spec→Plan→Implement、§12 GCL
> 目标文件：`alicloud-landing-zone-ops/scripts/verify-gate-teeth.py`

---

## 1. 问题与动机

`verify-gate-teeth.py` 当前对真实仓库文件做**原地变异 → 跑门禁 → 内存快照还原**：
`read_bytes()` → `write_text(mutated)` → `run_gate()` → `write_bytes(original)`。

2026-12-14 实测两个实例交叠时产生：`HARNESS_ERROR ... 命中 0 次`（B 读到 A 已变异的文本）、
注入行累积、`RESTORE_FAIL` 且工作区残留脏文件；其他 Agent 同时编辑同一目标文件也会被还原悄悄抹掉。
SIGKILL/断电时 `finally` 无法执行，变异永久残留。

## 2. 目标与成功标准

| # | 标准 | 验证方式 |
|---|------|----------|
| S1 | 一次 teeth 运行期间，真实 skill 目录内**任何非缓存/运行时文件都不被写入** | 运行前后对 `alicloud-landing-zone-ops/` 全部非 `__pycache__/.runtime/.git` 文件计算 sha256，逐一相等 |
| S2 | 两个实例**同时**运行，各自报告 `killed=8/8 survived=0 harness_error=0`，退出码 0 | 并发回归测试（同时启动 2 进程并 `wait`） |
| S3 | 并发运行结束后工作区无残留变异（git status 干净、无注入行）。硬杀（SIGKILL）无法执行 Python 清理，最多在系统临时目录遗留一个 `lz-teeth-*`；真实仓库/工作区仍零写入 | `git status --porcelain` + grep 注入片段不存在；SIGKILL/SIGINT 实测真实目录 sha 不变（Critic 复算） |
| S4 | 既有 8 个变异用例的判据不变：命中锚点恰好 1 次、rc!=0、特有信号出现 | 现有 `verify-gate-teeth.py` 输出逐例 KILLED |
| S5 | 保留 `--list` 与退出码契约（0=全杀 / 1=SURVIVED 或 harness_error / 2=目标缺失） | 手工跑 `--list` 与缺文件场景 |
| S6 | 无竞态窗口：不需锁文件，因为无共享可变状态 | 代码审阅 + S1/S2 证明 |

## 3. 设计契约

**核心决策**：把变异场地从真实仓库移到每次运行私有的临时副本。不写真实文件 ⇒ 从结构上消除
TOCTOU、跨实例覆盖、跨 Agent 抹改、硬中断残留四类问题（而非只加互斥锁）。

- `tempfile.TemporaryDirectory()` + `shutil.copytree(SKILL_ROOT, tmp/SKILL_ROOT.name,
  ignore=忽略 __pycache__/.runtime/.git)`；退出时自动清理。
- 每个用例在副本上变异并运行门禁；门禁 `cwd` 改为副本根目录，命令行保持相对路径。
- 删除 `original/before/after/sha/RESTORE_FAIL` 还原链路（副本丢弃即还原）。
- 保留锚点 `text.count(c.old) == 1` 检查（反假绿判据），针对副本内容执行。
- `run_gate` 增加 `cwd` 参数；默认仍为模块级 `SKILL_ROOT` 以保持其它调用语义。

**排除范围**：不改任何门禁脚本自身；不改变异用例内容；不引入 flock；不改验收脚本。

## 4. 风险与边界

| 风险 | 缓解 |
|---|---|
| 门禁脚本通过 `parents[2]` 读仓库外文件 ⇒ 副本内跑不通 | 已核查 6 个门禁：`SKILL_ROOT=parents[1]`，全部资产在 skill 内；副本运行实测 S4 |
| `copytree` 复制陈旧 `.pyc` | ignore `__pycache__` |
| 副本遗漏隐藏文件 | `copytree` 默认复制隐藏文件；仅显式忽略三类运行时目录 |
| **副本缺少兄弟 skill ⇒ case 8 恒真假绿**（GCL Critic 复算：`../../alicloud-ram-ops/` 在 pristine 副本上解析失败，`ANCHORS_BAD=1` rc=1，变异前后都红） | `make_work()` 只**复制**被 `../../<name>/` 引用的兄弟 skill（不用符号链接，杜绝写穿回真实仓库）；`test_pristine_copy_gates_are_green` 断言全部 6 个门禁在 pristine 副本 rc=0 |

## 5. 复利沉淀

本模式可复用为「变异型门禁的隔离执行」：任何对真实文件做破坏注入的 harness 都应改为
临时副本执行，而不是依赖还原。**追加教训（GCL 复算）**：副本必须保留原目录兄弟结构——
被检文档含 `../../<sibling>/` 相对链接时，缺兄弟目录会让门禁在 pristine 副本上就红，
注入用例变成恒真假绿；兄弟目录用**复制**而非符号链接，否则门禁经仓库相对路径写穿回真实树；
隔离执行后必须补「全部门禁在 pristine 副本为绿」的保真断言，并对目标文件用字节级读写保真。
决策记入本节，便于下次 teeth/mutation 脚本直接套用。
