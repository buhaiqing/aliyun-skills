---
name: alicloud-mlps-assessment-ops-well-architected-assessment
description: >-
  用阿里云卓越架构六支柱（安全/稳定/性能/成本/效率/可持续）评估本 skill 自身：
  检查项、证据、反模式、缺口与改进方向。
license: MIT
metadata:
  skill: alicloud-mlps-assessment-ops
  framework: Alibaba Cloud Well-Architected (6 pillars)
  last_updated: "2026-12-10"
  parent: ../SKILL.md
---

# 卓越架构评估（Well-Architected Assessment）

对象是**本 skill 自身**（只读预评估运行手册 + 确定性引擎），不是被评估的客户系统。
结论口径：`通过` / `有条件通过` / `不适用`，每条检查必须有证据（命令或文件）。

## 0. 总览

| 支柱 | 结论 | 关键依据 | 主要缺口 |
|---|---|---|---|
| §1 安全 Security | 通过 | deny-by-default 策略、INV-08 密钥零泄漏、只读白名单、GCL 隔离 | 写 action 的确认仍在 env（`MLPS_WRITE_CONFIRMATION`），需审计留存 |
| §2 稳定 Reliability | 通过 | 离线可复算（`bundle --from-bundle`）、INV 硬门禁、HALT/DEGRADED 语义、幂等只读 | `judge` 覆盖写 `controls.jsonl`，修订历史需另存 |
| §3 性能 Performance | 有条件通过 | 计数 API 定边界、分页、不拉全量、`index.json` 单文件查表 | > 5000 资源不抽样，长耗时只能靠拆边界 |
| §4 成本 Cost | 有条件通过 | 只读调用 + 计数优先；无中间件、无数据库 | 调用次数随账号 × region 线性增长，无预算仪表 |
| §5 效率 Operations | 通过 | Intake 一次问全、产物模板化、三道 GCL 门禁、日志可诊断 | 编排器尚未把 `analysis/critic-*` 自动落盘（TODO） |
| §6 可持续 Sustainability | 通过 | 编译基线（`index.json` + `compilation-decisions.yml`）、family+patch、三层文档 | 条款内容仍需人工校对（约 168 子条款） |

## §1 安全（Security）

### 检查项

| # | 检查 | 期望 | 证据 |
|---|---|---|---|
| S1 | 最小只读权限 | 只用 `assets/read-only-policy.json` 允许的 action；写 action 默认拒绝 | `scripts/harness-lib.sh` 的 `mlps_policy_check`；wrapper exit 2 |
| S2 | 不代客授权/整改 | 评估过程不发写请求 | 策略 + `AN-07`/责任矩阵（`INV-11`） |
| S3 | 密钥零泄漏 | 报告/payload/日志 AK 命中 = 0 | `validate` 的 `INV-08`、`scan_secrets` |
| S4 | 外发脱敏 | `report.public.md` / `manifest.public.json` 无资源 ID、无 `evidence/` 路径 | `redact_public` + 外发前 grep |
| S5 | Critic 隔离 | 看不到用户需求与 Generator 推理 | `gcl_validate.py input` 的 `CRIT-05` |
| S6 | 审计可追 | 每次调用有 wrapper trace，`entrypoint="wrapper"` | `scripts/audit-wrapper-coverage.sh --strict <dir>` |
| S7 | 不冒充官方 | 全文只称预评估；D1–D5 + 尾句齐备 | `AN-07`、报告 §8 |

### 证据

```bash
python3 scripts/mlps_assess.py validate --bundle .runtime/sessions/<sid>  # INV-08 在内
grep -nE 'LTAI[0-9A-Za-z]{12,}|AKIA[0-9A-Z]{16}' .runtime/sessions/<sid>/report.public.md
bash scripts/audit-wrapper-coverage.sh --strict .runtime/traces/<本次目录>
```

### 反模式

- 为了让某条款"跑通"临时把 action 加进允许集（应走评审）。
- 把 `MLPS_WRITE_CONFIRMATION` 设为常量以便自动化（等于取消确认门）。
- 脱敏只改报告文本、不改 payload（`INV-08` 仍会命中）。

## §2 稳定（Reliability）

### 检查项

| # | 检查 | 期望 | 证据 |
|---|---|---|---|
| R1 | 可复现 | 同一 bundle 重算，分数差 < 1e-6 | `bundle --from-bundle` 的 `recomputed=true` |
| R2 | 无证据不判定 | `pass` 必须有可核验证据 | `INV-01` / `INV-03` |
| R3 | 失败语义明确 | HALT / DEGRADED / REASK 三分，不静默继续 | [troubleshooting.md](troubleshooting.md) §1 |
| R4 | 幂等 | 只读调用可重试；重试不改边界 | `SKILLOPT_RETRIES=3`，退避 1/2/4s |
| R5 | 证据完整 | payload sha256、span 偏移、必需分项都能复算 | `INV-07` / `INV-14` / `INV-15` |
| R6 | 渲染前门禁 | INV 不过不渲染 | `mlps_assess.py validate` exit 1 阻断 |

### 证据

```bash
python3 scripts/mlps_assess.py bundle --from-bundle .runtime/sessions/<sid>
python3 scripts/mlps_assess.py validate --bundle .runtime/sessions/<sid>
```

### 反模式

- 采集失败就"跳过这条"（应 `unknown` + 未覆盖清单）。
- 手改 `score.json` 让结论好看（`INV-10` 会抓到）。
- 用 `na` 逃避无法采集的条款（`INV-02` + R6 论证要求）。

## §3 性能（Performance）

### 检查项

| # | 检查 | 期望 | 证据 |
|---|---|---|---|
| P1 | 计数优先 | 边界用 `GetDiscoveredResourceCounts` / SAS 资产数 / `ListAccounts`，不拉明细 | `scope.json.counts` |
| P2 | 分页有界 | 单页 ≤ 100，取满 `TotalCount` 或 `NextToken` 空 | 请求参数与响应计数 |
| P3 | 不抽样 | 抽样破坏覆盖率语义 | `scope.json.mode` 非 `sampled` |
| P4 | 只读查表 | 判定走 `index.json` 精确 `control_id` 查找，无检索排序开销 | `judge_bundle` 一次线性扫描 |
| P5 | Token 效率 | `SKILL.md` ≤ 300 行；细节在 `references/`；`cli-usage.md` 顶部集中 JSON 路径 | 文件行数 |

### 证据

```bash
wc -l SKILL.md
./scripts/mlps-harness-wrapper.sh GetDiscoveredResourceCounts --ResourceTypes '["ACS::RDS::DBInstance"]'
```

### 缺口与改进

| 缺口 | 影响 | 改进 |
|---|---|---|
| > 5000 资源不抽样，只能按 VPC/资源组/tag 拆分 | 大批量评估耗时长 | 引导用户先拆边界；输出分区域计数让用户选择 |
| 无并发控制说明 | 并发过高易触发 `Throttling` | 采集层串行 + 退避；同账号并发 ≤ 2 |

## §4 成本（Cost）

### 检查项

| # | 检查 | 期望 | 证据 |
|---|---|---|---|
| C1 | 无额外基础设施 | 不用数据库/向量库/中间件；产物是文件 | 仓库目录结构 |
| C2 | 调用量可控 | 计数 API 代替全量枚举；只读不写不产生变更 | trace 条数 |
| C3 | 无隐藏计费 | 不创建任何资源；不开启 Config 记录器 | 只读策略、写 action 默认拒绝 |
| C4 | 成本可见 | 每次运行可统计 action 调用次数 | `traces/` 计数 |

计费口径以阿里云官方计费页为准（Config 规则评估、SAS 版本、ActionTrail 投递各有口径）；
本 skill **不估算价格**，只控制调用次数，避免用未核实的单价做承诺。

### 证据

```bash
ls .runtime/traces/alicloud-mlps-assessment-ops/*.json | wc -l
```

### 缺口与改进

| 缺口 | 影响 | 改进 |
|---|---|---|
| 账号 × region 增长线性 | 大客户成本高 | 先确认边界必要性，再逐 region 展开；输出预估调用数 |
| 无预算上限告警 | 意外跑量 | 采集前打印"计划调用数"让用户确认 |

## §5 效率（Operations）

### 检查项

| # | 检查 | 期望 | 证据 |
|---|---|---|---|
| O1 | Intake 一次问全 | Q1–Q12 一次性问完并回显确认 | `assessment.json.user_confirmation[]` |
| O2 | 产物模板化 | 报告 0–8 章、管理清单固定列 | [report-templates.md](report-templates.md) |
| O3 | 质量门禁机器化 | 三道 GCL 门禁 + INV 校验，不靠人眼 | `GCL_OK` |
| O4 | 可诊断 | 日志 `[PHASE] key=value`，错误码有处置 | `run.log` |
| O5 | 离线可测 | Track 1 全离线，无需凭证 | `pytest tests/test_mlps_assess.py` |
| O6 | 边界清晰 | 委派规则固定，跨产品走对方 wrapper | [prompt-examples.md](prompt-examples.md) §8 |

### 证据

```bash
python3 -m pytest tests/test_mlps_assess.py -q
python3 -m pytest tests/test_gcl_validate.py -q
```

### 缺口与改进

| 缺口 | 影响 | 改进 |
|---|---|---|
| 编排器未自动落 `analysis.json` / `critic-*.json` | 手工步骤多 | 见 `TODO.md` Follow-ups |
| `render --format csv/json` 未真正导出 | 使用者误解 | 用导出层生成 `matrix.csv`；文档已标注事实 |

## §6 可持续（Sustainability）

### 检查项

| # | 检查 | 期望 | 证据 |
|---|---|---|---|
| U1 | 知识编译可摊销 | 基线编译一次，运行期只读 `index.json` | `baseline_version` |
| U2 | 决策留痕 | `compilation-decisions.yml` 记录"为什么编译、为什么不建向量腿、失效条件" | 决策 `decision_id`（附录 E） |
| U3 | 标准升级低成本 | family + patch：新增标准版本只改 patch | `references/data/patches/` |
| U4 | 文档三层 | ARCHITECTURE → SPEC → PLAN + runbook | `docs/superpowers/` |
| U5 | 条款可维护 | 条目带 `extractor_version` / `risk_basis` / `required_sub_items` | registry 字段 |
| U6 | 不重复论证 | 下一个标准版本复用同一编译决策与证据模型 | `compilation-decisions.yml` |

### 证据

```bash
python3 scripts/validate_registry.py
python3 -c "import json;d=json.load(open('references/data/index.json'));print(d['baseline_version'])"
```

### 缺口与改进

| 缺口 | 影响 | 改进 |
|---|---|---|
| 条款文本来源依赖公开副本；7.1.10.10 页面版式损坏、8.1.3.2 c)–e) 仅镜像可读（见 TODO G-3） | 个别条款措辞可能偏差 | 拿到正式印刷本后人工复核这两处；ID/字母集合已逐条比对 |
| 探针名与平台材料类型尚未在真实账号验证（TODO G-4） | 真实运行时可能拿到空证据，退化为 `unknown` | Track 2 只读端到端一次，按实际返回修正 `evidence-map.yml` |

## 7. 复评触发条件

| 触发 | 复评范围 |
|---|---|
| 新增标准版本或条款集变更 | §6 可持续 + `baseline_version` |
| 新增只读 action 或产品 | §1 安全（策略评审）+ §3 性能 |
| 出现 `entrypoint="direct"` 的交付证据 | §1 安全（审计闭环） |
| 单次运行调用数超预算 | §4 成本 + §3 性能 |
| GCL 出现 `CRIT-04/05/07/08` | §5 效率（契约与编排） |
