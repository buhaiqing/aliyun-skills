# 集成与委托（Integration）

> 归属：M2–M5 编排协作。本文件回答「哪些动作本 skill 不自己干、交给谁、交付物是什么」。
> 身份权限子集的细节见 [`identities-sso.md`](identities-sso.md)。

## 1. 范围

| 项 | 规定 |
|----|------|
| 覆盖 | LZ 五支柱中**本 skill 只做决策与编排**的产品级动作归属、交接契约、悬空委派修复 |
| 不覆盖 | 各被委托 skill 的参数细节与错误码（在对方 reference 内查） |
| 硬规则 | 被委托动作**必须**转交对应 skill，不得在本 skill 内重写等价流程 |

## 2. 委托矩阵

| LZ 支柱 | 本 skill 动作 | 委托目标 | 对方交付物 | 回写到本 skill |
|---------|--------------|----------|-----------|--------------|
| 资源规划 / 骨架 | 决策 + 编排 | `alicloud-resourcemanager-ops` | RD 开通状态、资源夹树、成员账号清单 | `{{output.rd_status}}`、`{{output.core_account_ids}}` |
| 合规审计（规则） | 决策 + 编排 | `alicloud-config-ops` | 账号组、防护规则 enabled 状态、合规结果 | `{{output.guardrail_state}}` |
| 合规审计（日志） | 决策 + 编排 | `alicloud-actiontrail-ops` | 多账号跟踪（`landingzone-enterprise`）、事件投递 | `{{output.log_delivery_state}}` |
| 日志投递目的地 | 建议 | `alicloud-sls-ops` | Logstore / project 与索引 | `{{output.log_delivery_state}}` |
| 审计归档 | 建议 | `alicloud-oss-ops` | Bucket、生命周期、加密 | `{{output.log_delivery_state}}` |
| 网络（CEN/DMZ） | 编排 | `alicloud-cen-ops` | CEN 实例、转发路由器、带宽与跨账号连接 | 骨架验收 |
| 网络（VPC / NAT / ALB） | 编排 | `alicloud-vpc-ops` / `alicloud-nat-ops` / `alicloud-alb-ops` | VPC/交换机/EIP、NAT 网关、ALB 监听与后端组 | 骨架验收 |
| 运维平台 | 编排 | `alicloud-ack-ops` | ACK Pro 集群与节点池 | 骨架验收 |
| 身份权限（多账号） | 决策 + 编排 | 本 skill 内 `aliyun cloudsso` 产品域（见 [`identities-sso.md`](identities-sso.md)） | 目录、访问配置、访问分配 | `{{output.sso_state}}` |
| 单账号 RAM（用户/角色/密钥/MFA） | 转交 | `alicloud-ram-ops` | RAM 用户、策略、密钥轮换、MFA 审计 | 权限基线断言 |
| IaC 落地 | 建议 | `alicloud-terraform-ops` | 可重复部署的 TF 模块与 plan/apply 记录 | 部署流水线 |
| GCL 质量门禁 | 调用 | `alicloud-gcl-runner-ops` | 评分、critic 意见、ABORT/GO 结论 | 交付判定 |
| 资源巡检（漂移） | 编排 | `alicloud-topo-discovery` | 全量资源清单与拓扑 | `{{output.lz_check_report}}` 输入 |

## 3. 悬空委派修复记录（已结案）

| 项 | 内容 |
|----|------|
| 位置 | `alicloud-ram-ops/SKILL.md` 的 SHOULD NOT 段（原第 135 行附近） |
| 原文 | `Task is about configuring CloudSSO → delegate to: alicloud-cloudsso-ops (when present)` |
| 缺陷 | 仓内**不存在** `alicloud-cloudsso-ops` ⇒ Agent 被指向不存在的 skill，委托链断在这里 |
| 处置 | **云 SSO 并入 `alicloud-ram-ops`**（2026-12-14 用户裁决）：新增 `alicloud-ram-ops/references/cloudsso-multi-account.md`（96 API 全量 + 9 访问配置 + 执行序列 + 错误码），ram-ops SKILL.md 增加 SHOULD Use / Operation Index / Reference Directory 登记，悬空行改为自指 + 历史说明 |
| 验收 | `rg -c 'cloudsso-ops' alicloud-ram-ops/SKILL.md` ⇒ 0；`rg -c 'cloudsso' alicloud-ram-ops/SKILL.md` ⇒ ≥3 |
| 分工 | 产品能力权威在 `alicloud-ram-ops`；LZ 场景时序（哪一步配、与核心账号/投递的顺序、验收断言）在本 skill 的 [`identities-sso.md`](identities-sso.md)，两者不复述对方内容 |

## 4. 为什么并入 ram-ops，而不是新建独立产品 skill

| # | 理由 | 证据 |
|---|------|------|
| 1 | **同一条用户意图**：用户问"谁能访问我的账号、能做什么"时，可能是单账号（RAM）也可能是多账号（云 SSO），拆成两个 skill 会增加误路由 | ram-ops SHOULD Use 已含"权限管理/授权/身份"类触发词 |
| 2 | **并进不破坏触发面**：只新增一个懒加载 reference（`cloudsso-multi-account.md`），SKILL.md 只加三处登记，篇幅增长可控 | `wc -l alicloud-ram-ops/SKILL.md` 改动前后对比 |
| 3 | **不建独立 skill 的成本更低的理由已失效**：CloudSSO 有 96 个 API（10 组），独立成 skill 会新增一套 wrapper/门禁/维护成本，而仓内目前只有 LZ 一个消费场景 | 仓内 skill 清单：`ls -d alicloud-*sso*` 为空 |
| 4 | **保留升级出口**：需求增长时仍可拆出，判据见 `alicloud-ram-ops/references/cloudsso-multi-account.md` §10 | 该文件 §10 列出三条判据 |

## 5. 与 `alicloud-terraform-ops` 的协作

| 项 | 规定 |
|----|------|
| 分工 | **本 skill 负责决策与验收清单**（蓝图、搭建项、必选性、护栏档位、身份权限模板选择）；**terraform-ops 负责把骨架写成模块并执行**（资源夹、账号、审计投递、防护规则） |
| 何时用 | LZ 需要**可重复部署**（多环境、多地域、灾备重建）时改走 IaC，而不是逐条 API 手工编排 |
| 交接物 | 本 skill 产出「骨架规格 + 验收断言」→ terraform-ops 产出 `.tf` 模块 + plan/apply 记录 |
| 回流 | apply 后的实际资源清单回到本 skill 做基线断言（`{{output.lz_check_report}}`） |
| 注意 | 一次 `aliyun` 调用仍须走 wrapper；Terraform provider 侧调用不在本仓 wrapper 管辖内，但要在交付报告里说明这条路径 |

## 6. 与 `alicloud-topo-discovery` 的协作

| 项 | 规定 |
|----|------|
| 顺序 | **巡检前先拿资源清单**：没有资源清单就无法判断「配置审计/审计投递是否覆盖全部账号与全部资源」 |
| 流程 | `topo-discovery` 出全量资源清单（账号 × 资源类型 × 地域）→ 本 skill 用它做基线断言（护栏作用域是否覆盖、审计跟踪是否含全部账号、日志投递是否落到日志账号） |
| 交接物 | 资源清单（机器可读）+ 账号/地域覆盖矩阵 |
| 三态 | 断言结果记 `pass` / `fail` / `skip` 三态，`skip` 必须写明缺什么（不写 `0`） |

## 7. 升级判据（已移交 ram-ops）

云 SSO 何时拆成独立 `alicloud-cloudsso-ops` 的判据，单一事实源在
`alicloud-ram-ops/references/cloudsso-multi-account.md` §10（非 LZ 需求 ≥3 次 · SCIM/IdP/RAM 用户同步需求 · 该文件超过 300 行）。本文件不再维护第二份判据。

## 8. 交接契约

```json
{
  "skill": "alicloud-landing-zone-ops",
  "identity_scope": {
    "covers": ["CreateDirectory", "ListDirectories", "CreateAccessConfiguration", "AddPermissionPolicyToAccessConfiguration", "CreateUser", "CreateGroup", "AddUserToGroup", "CreateAccessAssignment"],
    "not_implemented": ["scim_sync", "external_saml_idp", "ram_user_sync", "sso_login_flow"]
  },
  "delegation": {
    "resource_directory": "alicloud-resourcemanager-ops",
    "config_audit": "alicloud-config-ops",
    "action_trail": "alicloud-actiontrail-ops",
    "sls": "alicloud-sls-ops",
    "oss": "alicloud-oss-ops",
    "cen": "alicloud-cen-ops",
    "vpc_nat_alb": ["alicloud-vpc-ops", "alicloud-nat-ops", "alicloud-alb-ops"],
    "ack": "alicloud-ack-ops",
    "iac": "alicloud-terraform-ops",
    "gcl": "alicloud-gcl-runner-ops"
  },
  "dangling_delegation_fixed": {
    "file": "alicloud-ram-ops/SKILL.md",
    "line": 135,
    "from": "alicloud-cloudsso-ops (when present)",
    "to": "alicloud-landing-zone-ops"
  }
}
```
