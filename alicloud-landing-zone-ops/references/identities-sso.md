# 身份与权限（云 SSO / CloudSSO）

> 归属：M4 身份权限。源：`https://www.alibabacloud.com/help/zh/cgc/user-guide/configure-identities-and-permissions`（2026-12-14 取证）。
> 产品域事实：服务端点 `cloudsso.<region>.aliyuncs.com`；CLI 产品域 `aliyun cloudsso`；插件 `aliyun-cli-cloudsso`。

## 1. 云 SSO 是什么

| 项 | 事实 |
|----|------|
| 定位 | 基于**资源目录（RD）**的多账号统一身份管理与访问控制 |
| 粒度 | 一次配置即可面向多账号做身份与权限配置，不必逐账号重复搭建 |
| 官方推荐 | 阿里云推荐用它管理企业用户身份与权限 |
| 与 LZ 的关系 | LZ 多账号骨架的身份层：**目录（Directory）→ 访问配置 → 访问分配** |
| 与 RAM 的关系 | 云 SSO 管「多账号统一入口与权限包」；单账号内的 RAM 用户/角色/密钥仍属 `alicloud-ram-ops` |

## 2. 产品域事实（单一事实源在 ram-ops）

| 项 | 值 |
| API 总数 | 96（10 组） |
| CLI 产品域 | `aliyun cloudsso` |
| 必需插件 | `aliyun-cli-cloudsso` |
| 端点 | **地域级**：`cloudsso.<region>.aliyuncs.com`（如 `cloudsso.cn-shanghai.aliyuncs.com`）。实测全局端点 `cloudsso.aliyuncs.com` 不存在（DNS NXDOMAIN），CLI 也无法按地域自动解析 ⇒ 必须显式 `--endpoint` |
| 归属 | 云 SSO 已**并入** `alicloud-ram-ops`（2026-12-14 裁决），产品面细节（96 API 全表、分组、生命周期场景、错误码）权威位置：`alicloud-ram-ops/references/cloudsso-multi-account.md` |

> 本文件不复述 96 个 API 的分组明细（避免两处漂移）。本 skill 只负责 **LZ 场景时序**：在哪一步配、与核心账号/投递的顺序、幂等探测、验收断言。

## 3. 本 skill 只覆盖 LZ 场景子集

| 项 | 规定 |
| 覆盖 | LZ 多账号身份子集，**约 6 个动作**（见 §6） |
| 覆盖外 | SCIM 同步、外部 SAML IdP 对接、RAM 用户同步、单点登录细节 → 产品能力见 `alicloud-ram-ops/references/cloudsso-multi-account.md`（该文件含升级判据：何时才拆成独立 skill） |
| 响应话术 | 遇到超集需求：说明「LZ 环节只做 X；完整云 SSO 能力在 ram-ops」，**不得编造 API** |

## 4. 目录（Directory）创建参数

| 参数 | 语义 | 取值 / 建议 |
|------|------|------------|
| 地域 | 目录所在地域 | 就近选（如 `cn-hangzhou`） |
| 目录名称 | 全局唯一 | 建议带企业名前缀（如 `corp-lz`） |
| 登录超时时间 | 访问配置会话的最长时长，单位秒 | 范围 **3600–43200**，默认 **3600** |

## 5. 内置 9 个访问配置模板

| 访问配置 | 权限 |
|----------|------|
| Administrator | 账号内全局权限，管理所有云资源 |
| Iam | 访问控制管理员，管员工身份权限 |
| Billing | 账单/资金/发票合同等全部财务权限 |
| AuditAdministrator | 配置审计+操作审计+日志管理全部权限，可查看所有资源现状 |
| LogAdministrator | 日志管理权限 |
| LogAudit | 日志查看权限 |
| NetworkAdministrator | 网络相关服务全部权限，含安全组 |
| SecurityAudit | 安全产品数据查询权限，不可改安全产品配置 |
| SecurityAdministrator | 所有安全产品管理权限 |

命名规则：模板名即**访问配置名**，创建时直接复用即可，不必自造权限策略；只有当 LZ 明确要求收窄权限时才用 `AddPermissionPolicyToAccessConfiguration` 追加策略。

## 6. LZ 子集动作（约 6 个）

| # | 动作 | 目的 | 命令形态（`aliyun cloudsso`） |
|---|------|------|--------------------------------|
| 1 | `CreateDirectory` | 建云 SSO 目录（身份根） | `aliyun cloudsso CreateDirectory --DirectoryName corp-lz --endpoint cloudsso.cn-shanghai.aliyuncs.com` |
| 2 | `ListDirectories` | 探测已存在目录 | `aliyun cloudsso ListDirectories` |
| 3 | `CreateAccessConfiguration` | 建访问配置（可复用 §5 内置模板名） | `aliyun cloudsso CreateAccessConfiguration --DirectoryId d-xxx --AccessConfigurationName Administrator` |
| 4 | `AddPermissionPolicyToAccessConfiguration` | 追加/收窄权限策略 | `aliyun cloudsso AddPermissionPolicyToAccessConfiguration --AccessConfigurationId ac-xxx ...` |
| 5 | `CreateUser` / `CreateGroup` / `AddUserToGroup` | 建用户、建组、加入组 | `aliyun cloudsso CreateGroup --DirectoryId d-xxx --GroupName corp-auditors` / `aliyun cloudsso AddUserToGroup --DirectoryId d-xxx --UserId u-xxx --GroupId g-xxx` |
| 6 | `CreateAccessAssignment` | 把访问配置绑到 RD 账号或资源夹 | `aliyun cloudsso CreateAccessAssignment --DirectoryId d-xxx --AccessConfigurationId ac-xxx --TargetType Folder --TargetId fd-xxx` |

参数名以 `aliyun cloudsso <Action> --help` 为准（CLI 只读命令可用 `aliyun cloudsso <Action> --help` 自查，不要凭记忆写参数）。

## 7. 最小可执行序列（骨架验证）

```bash
aliyun cloudsso ListDirectories
aliyun cloudsso CreateDirectory --DirectoryName corp-lz --endpoint cloudsso.cn-shanghai.aliyuncs.com
# 登录超时（3600–43200s）在控制台目录会话策略里设置；UpdateDirectory 仅支持 --NewDirectoryName
aliyun cloudsso ListAccessConfigurations --DirectoryId d-xxx
aliyun cloudsso CreateAccessAssignment --DirectoryId d-xxx --AccessConfigurationId ac-xxx --TargetType Folder --TargetId fd-core
```

> 按 SKILL.md §EXECUTION MANDATORY RULE，实际执行时把每行 `aliyun cloudsso` 换成 `./scripts/landing-zone-harness-wrapper.sh cloudsso`，产出含 `invocation` 块的 trace。

## 8. 幂等探测（写操作前必做）

| 探测命令 | 判定 | 动作 |
|----------|------|------|
| `aliyun cloudsso ListDirectories` | 已存在同名目录 → 取其 DirectoryId | `reused=true`，跳过 `CreateDirectory` |
| `aliyun cloudsso ListAccessConfigurations --DirectoryId d-xxx` | 已存在同名访问配置 → 取其 AccessConfigurationId | `reused=true`，跳过 `CreateAccessConfiguration` |
| `aliyun cloudsso ListAccessAssignments` | 目标账号/资源夹已有相同绑定 | 跳过 `CreateAccessAssignment` |

## 9. 超集能力归属（不在本 skill 范围）

| 需求 | 归属 | 状态 |
|------|------|------|
| SCIM 同步（外部 IdP → 云 SSO 用户/组自动供给） | `alicloud-ram-ops/references/cloudsso-multi-account.md` | 本文件不覆盖，产品面在该文件 |
| 外部 SAML IdP 对接 | `alicloud-ram-ops`（cloudsso 参考） | 本文件不覆盖 |
| RAM 用户同步（RAM 用户 → 云 SSO） | `alicloud-ram-ops`（cloudsso 参考） | 本文件不覆盖 |
| 单点登录（SSO 登录流细节） | `alicloud-ram-ops`（cloudsso 参考） | 本文件不覆盖 |

处理方式：登记为超集需求 → 记入 [升级判据](../../alicloud-ram-ops/references/cloudsso-multi-account.md#10-升级判据何时抽成独立-alicloud-cloudsso-ops) 计数 → 不在本 skill 内实现。

## 10. 成本与风险

| 项 | 结论 |
|----|------|
| 成本 | 云 SSO **目录不计费**；访问配置、用户组、访问分配本身不产生资源费用 |
| 风险（高） | 把 **Administrator** 访问配置绑到整个 **Root 资源夹** = 全目录全域放权，等价于把超级管理员权限发给所有被授权人 |
| 风险（中） | 把 **SecurityAdministrator** / **NetworkAdministrator** 绑到超出业务需要的资源夹，越权到安全组、SLB、网络设备 |
| 风险（中） | 会话超时拉到 43200s（12 小时）会延长暴露窗口（在控制台目录策略里设置） |
| 最小权限建议 | 按资源夹分权：审计类 → `AuditAdministrator`/`LogAudit` 绑日志与安全账号；网络类 → `NetworkAdministrator` 只绑网络账号；财务类 → `Billing` 只绑财务账号；`Administrator` 仅保留给平台管理员且绑到最小资源夹 |
| 凭证 | AK/SK 只走 `{{env.*}}`，日志与报告一律 `****` |

## 11. 关联 reference

| 文件 | 关系 |
|------|------|
| [`integration.md`](integration.md) | 委托矩阵、悬空委派修复、升级判据 |
| [`blueprints-and-build-items.md`](blueprints-and-build-items.md) | 资源夹树与账号归属（决定访问分配的目标） |
| [`audit-log-delivery.md`](audit-log-delivery.md) | 审计日志统一投递（`AuditAdministrator` 权限面） |
| [`cli-usage.md`](cli-usage.md) | RepeatList `.N` 后缀与参数拼装 |
