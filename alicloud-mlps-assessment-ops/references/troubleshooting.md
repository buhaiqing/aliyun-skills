---
name: alicloud-mlps-assessment-ops-troubleshooting
description: >-
  等保预评估的错误码与故障处置表：CLI/RAM/限流、Config 未开通、NA 不合法、
  EV_MISMATCH、INV-01/07/08/13/14/15、GCL 契约失败、转换器缺失；含
  HALT / DEGRADED / RETRY 判定与诊断命令。
license: MIT
metadata:
  skill: alicloud-mlps-assessment-ops
  standard: GB/T 22239-2019
  last_updated: "2026-12-10"
  parent: ../SKILL.md
---

# 故障排查（Troubleshooting）

## 1. 三类失败语义（先分类，再动手）

| 类别 | 定义 | 行为 | 典型触发 |
|---|---|---|---|
| **HALT** | 前提不成立，继续必然出错 | 停止；给缺项 + 修复命令；**不生成报告正文** | 无凭证、CLI 版本过低、wrapper 缺失、账号确认不一致、动作不在白名单 |
| **DEGRADED** | 可继续，但证据面缺失 | 继续；`coverage_limited=true`；首页横幅 + manifest 标 degraded；置信度下调；相关条款 `unknown` | Config 记录器未开、SAS 未开通、ActionTrail 无跟踪、转换器缺失（非"只要该格式"） |
| **REASK** | 输入可修 | 结构化重问，最多 2 轮；第 3 轮转非交互并 HALT | 边界全为 0、级别写成 4、格式非法 |
| **RETRY** | 瞬时故障 | 指数退避重试（见 §3）；仍失败则降级或 HALT | `Throttling.User`、网络超时、5xx |
| **ABORT** | 安全/诚信红线 | 立即终止，不重试、不出报告 | 密钥泄漏（R8）、冒充官方测评（R12） |

## 2. 错误表（一码一行）

| 代码 / 现象 | 类别 | 原因 | 处置 |
|---|---|---|---|
| `InvalidAccessKeyId.NotFound` | HALT | AK 不存在、被禁用或复制残缺（多为末尾丢字符） | 让用户在自己的环境里重新 `aliyun configure`；**永不索取明文**；复查 `echo $ALIBABA_CLOUD_ACCESS_KEY_ID` 长度与前后空白 |
| `Forbidden.RAM` | HALT | RAM 用户缺只读 action（如 `config:ListConfigRules`） | 打印**缺失 action 清单**（按 `assets/read-only-policy.json` 差集），交给有权限的人授权；不代客授权、不放宽到 `*` |
| `Forbidden.AccessKeyDisabled` / `InvalidAccessKeyId.Inactive` | HALT | AK 被禁用或过期 | 同上，换用有效只读 AK；不尝试 STS 自签绕过 |
| `Throttling.User` / `Throttling.Api` | RETRY | 单账号 QPS 超限 | 指数退避 1s→2s→4s（最多 3 次）；仍失败 ⇒ DEGRADED，记未覆盖；禁止用多账号轮询绕过 |
| `ConfigNotEnabled` / `ConfigurationRecorderNotFound` | DEGRADED | Config 未开通或未注册记录器 | **不自行开启**（`StartConfigurationRecorder` 属写操作）；标 degraded，相关条款 `unknown`，给用户开通入口说明 |
| `ConfigRuleNotFound` / `ConfigRuleNotExists` | DEGRADED | 预检包未开启或规则改名 | 按三元匹配（规则名 + 条款号 + 关键词）重新映射；映射不到 ⇒ 该条款 `unknown`，禁止猜 |
| `NotApplicable`（`verdict=na` 被拒） | HALT（该条） | NA 缺理由码/文本/批准人，或平台侧 NA 未 attested | 补齐 `na_justification`（四类理由之一 + 文本 + `approved_by`）；补不齐就改回 `unknown`（`INV-02`） |
| `NotApplicable`（客户拒绝确认） | DEGRADED | 客户不确认 NA | 该条保持 `unknown` 并在报告"未覆盖清单"列出；不得静默 NA |
| `EV_MISMATCH` | DEGRADED（该条） | 证据类型或来源 API 不在该条款 `evidence_spec` 允许集合（证据挂错条款） | 该条降 `unknown`；按 `evidence_spec.kind` 重新取证；不要"就近挂靠" |
| `INV-01 PASS_REQUIRES_EVIDENCE` | HALT（渲染） | 声明 `pass` 但无证据 / 证据不存在 / 覆盖不是 evidenced | 补证据或降 `unknown`；**禁止**给 pass 补一条无关证据 |
| `INV-07 PAYLOAD_INTEGRITY` | HALT（渲染） | payload 缺失、sha256 不符、路径越出 bundle | 重新落盘 payload 并重算 `payload_sha256`；路径必须在 assessment 目录内（防目录穿越） |
| `INV-08 SECRET_REDACTION` | **ABORT** | payload/报告明文命中 AK、SK、STS | 立即终止；重新采集并按 `redactions` 登记替换；检查其他产物是否同样泄漏；不得只改报告文本 |
| `INV-13 CONFIG_RULE_VERDICT_CAP` | HALT（渲染） | registry spec 为 partial，`config_rule` 证据却判 `pass`（含 collector 自报 `full`） | 降为 `partial`；要抬升必须 `semantic_equivalence_justified=true` + `approved_by` |
| `INV-14 DOC_EVIDENCE_SPAN_RESOLVES` | HALT（渲染） | 文档/访谈/截图证据缺 `span_ref`，偏移非法，或 `excerpt` 与切片不逐字一致 | 重新定位 span（`char_start < char_end ≤ len(source)`）；定位不到就丢弃该 claim，该条最高 `partial` |
| `INV-15 SUB_ITEM_DENOMINATOR` | HALT（渲染） | 条款声明 `required_sub_items`，但 `sub_items` 未覆盖全部必需分项 | 按 registry 的 `required_sub_items` 补齐分项；缺项只能 `unknown`/`na`，不得"报了两项就算 pass" |
| `INV-16 WEAK_EVIDENCE_CAPS_PASS` | HALT（渲染） | `pass` 的全部证据都是 screenshot/interview | 补机器证据；只有弱证据最高 `partial` |
| `INV-10 SCORE_RECOMPUTABLE` | HALT（渲染） | `score.json` 缺失、手改分数，或分母与 `matrix.json` 不一致 | 重跑 `mlps_assess.py score --bundle`；摘要计数一律从 `matrix.json` 聚合 |
| `CRIT-04`（critic_input_sha256 不符） | HALT（该轮） | 报告与冻结输入不匹配（换稿），或未提供冻结输入 | 重新冻结输入 + 重算 canonical sha256；不允许"看着差不多"通过（fail-closed） |
| `CRIT-07`（round_index / 历史重复） | RETRY（修契约后） | 轮次越界，或本轮 body 与历史轮完全相同（空转） | 修正轮次；若有变化但被判重复，检查是否只改了被排除的键（`round_index`/`previous_round_hashes`） |
| `AN-07`（权威性措辞） | **ABORT**（R12） | 摘要/差距写了"通过等保""测评报告""符合性结论"等断言 | 改成"预评估意见：尚不具备提交第三方测评的条件"；否定式免责句本就放行，无需删 |
| 转换器缺失（`docx`/`xlsx`/`pdf`） | DEGRADED（默认）/ HALT（用户只要该格式） | 缺 pandoc / python-docx / openpyxl / xelatex + CJK 字体 | 先落 `md`/`csv` 原生件并给安装指令（见 §4）；用户坚持只要该格式 ⇒ HALT + 具体命令 |
| 报告出现 `N/A` 分数 + `insufficient_scope` | DEGRADED | `N_A=0`（全部 NA） | 不出百分比，只列 NA 理由与未覆盖清单；检查是否用 NA 逃避采集（`INV-02`） |

## 3. 重试与退避

| 项 | 规则 |
|---|---|
| 可重试 | `Throttling.*`、网络超时、5xx、`ServiceUnavailable` |
| 不可重试 | `InvalidAccessKeyId.*`、`Forbidden.*`、`*NotEnabled`、一切 `INV-*` / `CRIT-*` / `AN-*` |
| 退避 | 1s → 2s → 4s（3 次上限），带随机抖动；仍失败记 DEGRADED 并写未覆盖清单 |
| 幂等 | 只读操作天然幂等；重试不得改变边界参数，也不得切换账号"再试一次" |
| 预算 | 单次评估的采集重试总次数 ≤ 20；超过即 DEGRADED 并输出已覆盖/未覆盖对账 |

## 4. 诊断命令

```bash
# 环境
aliyun version                                  # 必须 >= 3.3.23
test -x ./scripts/mlps-harness-wrapper.sh && echo wrapper-ok

# 身份（唯一合法路径：本 skill wrapper 的 sts）
./scripts/mlps-harness-wrapper.sh sts GetCallerIdentity

# Config 可用性
./scripts/mlps-harness-wrapper.sh DescribeComplianceSummary
./scripts/mlps-harness-wrapper.sh DescribeConfigurationRecorder
./scripts/mlps-harness-wrapper.sh ListConfigRules --PageSize 10
```

```bash
# bundle 自检（离线，无凭证）
python3 scripts/mlps_assess.py validate --bundle .runtime/sessions/<sid>
python3 scripts/mlps_assess.py bundle --from-bundle .runtime/sessions/<sid>

# 转换器
python3 -c "import openpyxl" && echo openpyxl-ok
python3 -c "import docx" && echo python-docx-ok
pandoc --version | head -1
xelatex --version | head -1
fc-list :lang=zh | head -5
```

安装指令（仅在需要时执行，装前先确认）：

```bash
python3 -m pip install --user openpyxl python-docx
brew install pandoc
# pdf: MacTeX + CJK 字体（Noto Sans CJK / Source Han Sans）
```

## 5. 日志与 trace 解读

| 现象 | 含义 | 动作 |
|---|---|---|
| `[EXEC] product=config action=ListConfigRules attempt=2` | 第 2 次尝试 | 看下一次是否 `[RESULT]`；连续 3 次同 action 失败 ⇒ 按 §3 降级 |
| `[WARN] degraded=sas reason=Forbidden.RAM` | 证据面缺失但继续 | 报告首页横幅 + `coverage_limited=true` |
| `invocation.entrypoint="direct"` | 绕过了 wrapper（审计失败） | 改用 wrapper 路径重跑；该 trace 不得作为交付证据（B2） |
| `[ERROR] INV-08 ...` | 安全红线 | ABORT，见 §2 |
| `GCL_OK` | 三道门禁通过 | 允许 `render` |
| `CRIT-03 ... cannot be accepted` | Critic 自洽性破坏 | 该 report 作废，重跑 Critic（不算一轮有效迭代） |

## 6. 升级路径

| 情形 | 找谁 | 带什么 |
|---|---|---|
| 缺只读权限 | 账号管理员 / 安全团队 | 缺失 action 清单（`§2 Forbidden.RAM` 输出） |
| Config/SAS 未开通 | 云平台运维 | 服务名 + region + 影响条款数 |
| 澄清 NA 是否成立 | 客户 + 合规负责人 | 条款号 + `na_justification` 草案 + 影响 |
| 判定与客户认知冲突 | 测评机构沟通（不代替测评） | 证据 ID + 判定 + 差距描述 |
| 疑似密钥泄漏 | 立即停止 + 通知账号安全负责人 | 泄漏位置（不贴原文）+ 轮换建议 |
