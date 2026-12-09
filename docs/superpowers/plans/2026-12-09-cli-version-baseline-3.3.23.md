# SPEC + PLAN — 阿里云 CLI 版本基线统一为 >= 3.3.23

> 日期：2026-12-09 ｜ 分支：main（用户确认不建 worktree）｜ 触发：GCL 核心文件 AGENTS.md 命中

---

## SPEC

### 问题

仓库对 `aliyun` CLI 的最低版本要求散落在 6 类位置，且互相矛盾：

| 位置 | 现有表述 | 数量 |
|---|---|---|
| `alicloud-*/SKILL.md` 的 `compatibility` 块 | 多数只写「Go binary」，不带版本号 | 45 |
| 文档内显式版本号 | `v3.0.0+` / `3.3.14+` / `3.3.15` / `3.3.0` / `3.0.167` / `3.0.6` | 15 处 |
| `AGENTS.md` | 无 CLI 版本要求 | 0 |
| `README.md` / `README_CN.md` / `REQUIREMENTS.md` | 只写安装命令，无最低版本 | 3 文件 |
| `alicloud-skill-generator/references/alicloud-skill-template.md` | 模板 `compatibility` 无版本号 | 1 |
| `alicloud-*/scripts/preflight-check.sh` | 只打印版本，不做判断 | 2 |

后果：同一份 skill farm 里，`clickhouse-ops` 说 3.0.0、`cms-ops` 说 3.3.15、`billing-ops` 说 3.3.14+，Agent 无法判断某条命令是否可用。

### 目标

建立**单一事实源**：`aliyun` CLI `>= 3.3.23`。

- 本机实测：`/opt/homebrew/bin/aliyun` → `3.3.23`，凭证 `Valid`（region `cn-hangzhou`）→ **已满足，无需安装或配置**。
- 选 3.3.23 而非更高：本机即此版本，且为当前已装版本，避免文档要求一个本机都不满足的版本。

### 成功判据（可核验）

1. `AGENTS.md` 含唯一的 `>= 3.3.23` 声明，其他文件引用它。
2. 全仓库 `grep -rE '3\.0\.0\+|>= ?3\.3\.(0|1[45])|3\.3\.(14|15)\+'` 结果为 **0**。
3. `grep -rc '3\.3\.23'` 覆盖：AGENTS.md + README×2 + REQUIREMENTS + template + 45 个 SKILL.md compatibility 块。
4. `python3 scripts/validate_all_skills.py` 退出码 0（frontmatter 未被破坏）。
5. `npx markdownlint-cli2` 无新增 error。

### 范围

**In**：上述 6 类位置 + `TODO.md` 同步（F8）。
**Out**：`preflight-check.sh` 增加真实版本比较（用户选「全仓库统一基线」，未选「加门禁脚本」）；`alicloud-sandbox-dev`（不调用 aliyun CLI，只有 AgentRun HTTP）；历史 plan 文档（`docs/superpowers/plans/` 旧文件是时间快照，不改写）。

---

## PLAN

| # | 步骤 | 验证点 |
|---|---|---|
| 1 | `AGENTS.md` §14 增加 `14.0 CLI 版本基线`，声明 `>= 3.3.23`，并在 §9 Quick Reference 加一行自检命令 | `grep -n "3.3.23" AGENTS.md` ≥ 2 |
| 2 | `alicloud-skill-generator/references/alicloud-skill-template.md` 模板 compatibility 改为含版本号 | 模板含 `>= 3.3.23` |
| 3 | 45 个 `SKILL.md` compatibility 批量替换（按 5 种变体分别处理） | `grep -l '3\.3\.23' alicloud-*/SKILL.md \| wc -l` = 45 |
| 4 | 15 处显式旧版本号替换 | 判据 2 的 grep = 0 |
| 5 | `README.md` / `README_CN.md` 安装章节加最低版本；`REQUIREMENTS.md` §7.1 加版本 | 三文件各 ≥1 处 |
| 6 | `TODO.md` 记录本次变更（F8） | TODO.md 含本次条目 |
| 7 | 回归：`validate_all_skills.py` + markdownlint | exit 0 / 无新 error |

### 风险

| 风险 | 缓解 |
|---|---|
| 批量替换误伤 `203.0.113.x` 示例 IP | 替换模式限定 `aliyun` 上下文，不用裸 `3.0.x` 全局替换 |
| 45 个文件 sed 改坏 YAML frontmatter | 只改 `compatibility:` 块内的文本，不改缩进结构；改后跑 `validate_all_skills.py` |
| 把 SDK-only skill 也强行加 CLI 版本 | 已排除 `das-ops`/`elasticsearch-ops` 的「CLI 不支持」说明，只在其 CLI 调用处标注 |
