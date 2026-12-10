---
name: alicloud-mlps-assessment-ops-integration
description: >-
  Runtime Harness 集成：环境变量、.runtime/ 目录布局、trace 字段（含
  invocation.entrypoint="wrapper"）、日志格式、wrapper 链与跨 skill 委派。
license: MIT
metadata:
  skill: alicloud-mlps-assessment-ops
  runtime_harness: alicloud-runtime-harness-ops
  last_updated: "2026-12-10"
  parent: ../SKILL.md
---

# 集成（Integration）

本 skill 的运行时不拥有 trace 存储：它复用 Runtime Harness
（`alicloud-runtime-harness-ops/scripts/harness-core-lib.sh`），只提供产品配置
（`scripts/harness-lib.sh`）与 wrapper。

## 1. 环境变量

| 变量 | 必填 | 来源 | 用途 |
|---|---|---|---|
| `ALIBABA_CLOUD_ACCESS_KEY_ID` | 是 | 环境（永不向用户索取明文） | CLI 凭证 |
| `ALIBABA_CLOUD_ACCESS_KEY_SECRET` | 是 | 环境 | CLI 凭证；日志中永不出现 |
| `ALIBABA_CLOUD_REGION_ID` | 是 | 环境 | 默认 region（缺省 `cn-hangzhou`） |
| `ASSESSMENT_SESSION_ID` | 否 | Agent/Harness | bundle 目录名与跨 skill 关联；未设置时由 `HARNESS_SESSION_ID` 派生，再缺省为 `mlps-<UTC ts>-<4 hex>` |
| `SKILLOPT_SESSION_ID` | 否 | Harness | trace 的 `session_id`；trace 文件按 skill 隔离 |
| `SKILLOPT_HARNESS_LIB_VERSION` | 自动 | lib | 写入 `invocation.wrapper_version` |
| `SKILLOPT_ENABLED` | 否 | env / `.env` / flag | Harness 开关（`true` 才有完整 trace/日志） |
| `SKILLOPT_LOG_FORMAT` | 否 | env | `text`（默认）/ `json` |
| `SKILLOPT_RETRIES` / `SKILLOPT_BACKOFF` | 否 | lib 默认 | 3 次，退避 1/2/4 秒 |
| `ALIBABA_CLOUD_RUNTIME_DIR` / `ALIYUN_SKILLS_RUNTIME_ROOT` | 否 | env | 覆盖 `.runtime` 根 |
| `SKILLOPT_SHARED_ROOT` | 否 | lib | 共享库根（缺省 `alicloud-skillopt-ops/`） |
| `MLPS_READ_ONLY_POLICY` | 否 | env | 覆盖策略路径（测试用；缺失即拒绝） |
| `MLPS_WRITE_CONFIRMATION` | 否 | 用户原话 | 写 action 的唯一放行凭证；**评估流程不应设置** |
| `_SKILLOPT_SKIP_WRAPPER_CHECK` | 否 | 测试 | `1` = 跳过 wrapper-first 守卫（仅测试） |
| `SKILLOPT_LANGFUSE_ENABLED` / `LANGFUSE_HOST` / `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` | 否 | env | 可选远端 trace；密钥永不落盘 |

凭证规则：只从环境读取；缺任一即 HALT；不在命令行、日志、报告、trace 里出现；
`payload` 落盘前脱敏，`redactions` 登记每处替换。

## 2. `.runtime/` 布局

```text
.runtime/
├── traces/<skill_tag>/<trace_id>.json     # 每次 wrapper 调用一份（Harness 写）
├── sessions/<ASSESSMENT_SESSION_ID>/      # 本 skill 的评估 bundle（见下）
│   ├── intake.yaml                        # 原始输入（内部）
│   ├── assessment.json                    # 归一化不可变声明（确认后）
│   ├── scope.json                         # 边界契约 + boundary_digest
│   ├── baseline.json / index.json         # 条款基线（含 baseline_version）
│   ├── evidence/                          # EV-*.json + *.payload.json + *.params.json
│   │   ├── index.jsonl                    # append-only 索引
│   │   └── manifest.json                  # 证据清单（含 type/sha256）
│   ├── controls.jsonl                     # 判定结果（append-only，修订带 supersedes）
│   ├── score.json                         # 计分契约
│   ├── matrix.json / matrix.csv           # 条款矩阵（导出层写；render 读）
│   ├── analysis.json                      # Generator 产出
│   ├── critic-input.json                  # Gate 1
│   ├── critic-report.json                 # Gate 2
│   ├── round-hashes.json                  # 历轮 body 哈希（受信）
│   ├── report.md                          # 内部全量
│   ├── report.public.md                   # 可外发（脱敏）
│   ├── manifest.public.json               # 可外发清单（无资源标识）
│   ├── management-checklist.csv / .md     # 管理要求清单
│   ├── conversions.json                   # 转换记录（source_sha256 + 工具版本）
│   ├── redaction-map.json                 # 内部，禁止外发
│   └── run.log                            # 运行日志
├── logs/<skill_tag>/mlps-skillopt-<YYYYMMDD>.log
├── audit/                                 # GCL trace：gcl-<session8>-r<round>.json
└── metrics/<skill_tag>/mlps-skillopt-runtime.json
```

规则：

1. `.runtime/` 全部 gitignored；**不得** `git add`。提交只含模板（`assets/*.example`）。
2. bundle 目录名 = `mlps-<system_slug>-L<level>-<as_of>-<session8>`（对外命名）与
   `<ASSESSMENT_SESSION_ID>`（内部目录）二选一，同一会话内保持一致。
3. Harness 自身的 `sessions/<skill_tag>/` 与本 skill 的 `sessions/<ASSESSMENT_SESSION_ID>/`
   是两层，不要混用；bundle 路径以 `ASSESSMENT_SESSION_ID` 为准（由 `HARNESS_SESSION_ID` 派生）。
4. 外发只允许 `report.public.md`、`manifest.public.json`、脱敏后的 docx/pdf。

## 3. trace 契约

每次经 wrapper 的只读调用写 `.runtime/traces/alicloud-mlps-assessment-ops/<trace_id>.json`：

```jsonc
{
  "trace_id": "skillopt-20261210-101500-abc123",
  "session_id": "mlps-20261210T021500Z-7f3a",
  "user_id": "local",
  "skill": "alicloud-mlps-assessment-ops",
  "coding_agent": "harness",
  "product": "config",
  "action": "DescribeComplianceSummary",
  "params": "--RegionId cn-hangzhou ",
  "input": {},
  "resource_dimensions": {"missing_dimensions": [], "warning": null},
  "start_time": "2026-12-10T02:15:00+0800",
  "status": "running",
  "spans": [],
  "llm_generations": [],
  "llm_usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
  "invocation": {
    "entrypoint": "wrapper",
    "wrapper": "alicloud-mlps-assessment-ops-harness-wrapper.sh",
    "wrapper_version": "<SKILLOPT_HARNESS_LIB_VERSION>",
    "raw_command": null
  }
}
```

| 字段 | 硬要求 |
|---|---|
| `invocation.entrypoint` | 必须是 `wrapper`；`direct` = 绕过了 wrapper（审计失败，B2），该 trace 不得作为交付证据 |
| `invocation.wrapper` | `<skill>-harness-wrapper.sh`；`skillopt-wrapper` 是 legacy shim，`exec` canonical wrapper |
| `invocation.wrapper_version` | 来自 lib 版本；升级 lib 会改变该值 |
| `invocation.raw_command` | wrapper 路径为 `null`；`direct` 路径为原始 argv（含参数，故脱敏后才可外发） |
| `product` / `action` | 必须与 `assets/read-only-policy.json` 命中项一致 |
| `status` | `running` → `success` / `error`；终止时补齐 spans |
| `spans[]` | 至少包含 `product.action` 主 span 与失败时的 error span |

审计命令（CI 闭环）：

```bash
# TRACE_DIR 必须是本次运行的新鲜目录（不要扫长期累积的 .runtime/traces）
bash scripts/audit-wrapper-coverage.sh --strict .runtime/traces/alicloud-mlps-assessment-ops
# 默认模式：仅"缺 invocation 块"判 exit 1，direct 只 WARN
# --strict：任何 entrypoint != wrapper 都 exit 1（零容忍，交付前用这个）
```

## 4. 日志格式

```text
[HH:MM:SS] [PHASE] key=value
```

| PHASE | 出现时机 | 必带键 |
|---|---|---|
| `DIAG` | 前置检查 | `cli_version` / `wrapper` / `region` / `account` |
| `INSTALL` | 装转换器 | `tool` / `result` |
| `EXEC` | 每次 API/wrapper 调用 | `product` / `action` / `attempt`（脱敏参数） |
| `RESULT` | 调用返回 | `product` / `action` / `status` / `count` |
| `WARN` | 降级 | `degraded` / `reason` / `affected_controls` |
| `ERROR` | 失败 | `code` / `phase` / `next` |
| `SUMMARY` | 结束 | `controls` / `coverage` / `conclusion` / `gcl` |

日志文件：`.runtime/logs/alicloud-mlps-assessment-ops/mlps-skillopt-<YYYYMMDD>.log`；
bundle 内另有 `run.log`（同一格式，随会话归档）。日志**永不**包含 AK/SK/payload 原文。

## 5. wrapper 链

```text
scripts/mlps-skillopt-wrapper.sh   # legacy shim，exec 下一个
        -> scripts/mlps-harness-wrapper.sh   # 产品策略门禁（config|sts，deny-by-default）
                -> scripts/harness-lib.sh    # 产品配置（变量、日志、策略校验）
                        -> alicloud-runtime-harness-ops/scripts/harness-core-lib.sh
                                -> aliyun <product> <Action> ...
```

| 环节 | 责任 |
|---|---|
| `mlps-harness-wrapper.sh` | 解析产品（`config` / `sts` / 非属主 exit 2）；读策略；`skillopt_wrap` |
| `harness-lib.sh` | 产品常量、`mlps_policy_check`、策略文件路径、日志标签；**不注入产品不接受的参数** |
| `harness-core-lib.sh` | trace/span、重试与退避、错误码抽取、Langfuse（可选）、direct trace 兜底 |

非属主产品（`sas` / `actiontrail` / `resourcemanager` / `ecs` / …）必须走对方
`alicloud-<product>-ops/scripts/<product>-harness-wrapper.sh`；本 wrapper 以 exit 2 拒绝，
不静默降级为裸调。

## 6. GCL trace

`audit/gcl-<session8>-r<round>.json` 由编排器写，结构见 [rubric.md](rubric.md) §5；
关键字段：`analysis_phase.rubric_scores[]`（机器 + Critic + final）、`blocking_reasons[]`、
`suggestions[]`、`invariant_report{}`（校验器注入）、`critic_input_sha256`、`overall`。
GCL trace 属内部件，不随报告外发。

## 7. 跨 skill 委派

| 需要 | 走哪里 |
|---|---|
| Config 规则/合规/资源清单 | `alicloud-config-ops/scripts/config-harness-wrapper.sh` |
| SAS 基线/漏洞/资产 | `alicloud-sas-ops/scripts/sas-harness-wrapper.sh` |
| ActionTrail 跟踪/事件 | `alicloud-actiontrail-ops/scripts/actiontrail-harness-wrapper.sh` |
| 多账号枚举 | `alicloud-resourcemanager-ops/scripts/resourcemanager-harness-wrapper.sh` |
| 资源级配置 | 对应产品 skill 的 wrapper |
| 身份 ARN | 本 skill wrapper 的 `sts GetCallerIdentity`（仓库无独立 sts skill，禁裸调） |

委派时共享 `ASSESSMENT_SESSION_ID`（由 `HARNESS_SESSION_ID` 派生）；证据统一落本 bundle 的 `evidence/`；`source.service`
写真实产品名。对方不可用 ⇒ DEGRADED + 相关条款 `unknown`，不得写 `na` 或 `pass`。

## 8. 常见集成故障

| 现象 | 原因 | 处置 |
|---|---|---|
| trace 里 `entrypoint="direct"` | 裸调 `aliyun` | 改用 wrapper；该次运行不计交付 |
| wrapper exit 2（非属主产品） | 用了本 skill wrapper 调 `sas`/`ecs` | 换对方 wrapper |
| wrapper exit 2（action 不在允许集） | 策略文件未包含该只读 action | 补策略需评审；不得临时放宽 |
| `SKILLOPT_ENABLED != true` | Harness 关闭 | 仍可运行，但无完整 trace；交付前补齐 |
| `.runtime` 被提交 | 误 `git add` | 移出索引并确认 `.gitignore` 覆盖 |
