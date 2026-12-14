# 云 SSO（CloudSSO）——多账号统一身份

> 本 skill 的身份域第二作用域：`alicloud-ram-ops` 管**单账号内**的 RAM 用户/角色/密钥；本文件管**跨账号**的统一身份与访问分配。
> 源：阿里云云治理中心「统一配置身份权限」文档 + `api.aliyun.com/meta/v1/products/CloudSSO/versions/2021-05-15`（2026-12-14 取证，96 个 API）。

## 1. 两个作用域，一条用户意图

| 作用域 | 管什么 | 产品域 | 本 skill 落点 |
|--------|--------|--------|--------------|
| 单账号 | 谁能登录这个账号、能做什么（RAM 用户/角色/策略/AK/MFA） | `ram` / `sts` | `references/operations/*` |
| 跨账号 | 一个身份一次配置、访问多个 RD 账号（目录/用户/组/访问配置/分配） | `cloudsso` | **本文件** |

判断口径：用户提到"多账号统一登录 / 单点登录 / 员工入离职自动授权 / 访问配置 / 资源目录里给某个人开三个账号"→ 本文件；只提到一个账号内的用户/密钥/策略 → RAM 主流程。

## 2. 产品域事实（合一后必须知道的前置）

| 项 | 值 |
|----|-----|
| 端点 | `cloudsso.<region>.aliyuncs.com`（地域级，无全局端点） |
| CLI | `aliyun cloudsso <ApiName>` |
| 必需插件 | `aliyun-cli-cloudsso`（未装时任何 ApiName 报 `not a valid api`） |
| 安装 | `aliyun plugin install --names aliyun-cli-cloudsso` |
| API 版本 | `2021-05-15`，共 **96** 个 API |
| 依赖 | 必须先开通资源目录（RD）；云 SSO 目录与 RD 一一对应 |
| 计费 | 目录本身不计费；分配的权限决定能操作多少资源（风险不在钱，在放权面） |

## 3. 96 个 API 的 10 组分布（合计校验 9+18+4+6+7+9+6+13+2+22 = 96）

| API 组 | 数量 | 本 skill 是否覆盖 | 代表 API |
|--------|:----:|:----------------:|----------|
| 管理云SSO | 9 | 是 | `EnableService` `GetServiceStatus` `ListDirectories` `GetDirectory` `UpdateDirectory` `EnableDelegateAccount` |
| 管理用户 | 18 | 是 | `SetPasswordPolicy` `SetLoginPreference` `UpdateUserStatus` `ListMFADevicesForUser` |
| 管理用户组 | 4 | 是 | `AddUserToGroup` `RemoveUserFromGroup` `ListJoinedGroupsForUser` `ListGroupMembers` |
| 管理 SCIM 同步 | 6 | 是（对接外部 IdP） | `CreateSCIMServerCredential` `SetSCIMSynchronizationStatus` |
| 管理单点登录 | 7 | 是（SAML IdP） | `SetExternalSAMLIdentityProvider` `AddExternalSAMLIdPCertificate` |
| 管理访问配置 | 9 | 是 | `CreateAccessConfiguration` `AddPermissionPolicyToAccessConfiguration` `ListPermissionPoliciesInAccessConfiguration` |
| 管理多账号授权 | 6 | 是 | `CreateAccessAssignment` `ListAccessAssignments` `DeleteAccessAssignment` `ProvisionAccessConfiguration` |
| 管理 RAM 用户同步 | 13 | 是 | `CreateUserProvisioning` `ListUserProvisioningEvents` `RetryUserProvisioningEvent` |
| 其他（不维护） | 2 | 否（已废弃，勿用） | `SetMFAAuthenticationStatus` `GetMFAAuthenticationStatus` |
| 其他 | 22 | 是 | `CreateDirectory` `CreateUser` `CreateGroup` `ListUsers` `ResetUserPassword` `TagResources` `GetTask` |

## 4. 九个内置访问配置（LZ 搭建自动创建；也可手工建同名）

| 访问配置 | 权限范围 |
|----------|----------|
| `Administrator` | 账号内全局权限，管理所有云资源 |
| `Iam` | 访问控制管理员：员工身份与权限管理 |
| `Billing` | 账单/资金/发票合同等全部财务权限 |
| `AuditAdministrator` | 配置审计 + 操作审计 + 日志管理全部权限，可查看所有资源现状 |
| `LogAdministrator` | 日志管理权限 |
| `LogAudit` | 日志查看权限 |
| `NetworkAdministrator` | 网络服务全部权限，含安全组 |
| `SecurityAudit` | 安全产品数据查询权限，不可改配置 |
| `SecurityAdministrator` | 安全产品全部管理权限 |

最小权限建议：日常业务给 `Iam` 之外的角色（如只读用 `LogAudit` / `SecurityAudit`），`Administrator` 只绑运维组且不要绑到 Root 资源夹。

## 5. 目录参数（`CreateDirectory`）

| 参数 | 约束 |
|------|------|
| 地域 | 就近业务数据主要存储地域 |
| 目录名称 | **全局唯一**，建议企业名前缀 |
| 登录超时时间 | 访问配置会话最长时长，秒，`3600`–`43200`，默认 `3600` |

## 6. 核心执行序列

```bash
# 0) 前置：插件 + 服务状态
aliyun plugin list | grep -q aliyun-cli-cloudsso || aliyun plugin install --names aliyun-cli-cloudsso
aliyun cloudsso GetServiceStatus
# 1) 目录
aliyun cloudsso ListDirectories
aliyun cloudsso CreateDirectory --DirectoryName corp --endpoint cloudsso.cn-shanghai.aliyuncs.com
# 2) 访问配置（复用内置或自建）
aliyun cloudsso ListAccessConfigurations --DirectoryId d-xxxx
aliyun cloudsso CreateAccessConfiguration --DirectoryId d-xxxx --AccessConfigurationName read-only
aliyun cloudsso AddPermissionPolicyToAccessConfiguration --DirectoryId d-xxxx \
  --AccessConfigurationId ac-xxxx --PermissionPolicyName ReadOnlyAccess --PermissionPolicyType System
# 3) 身份
aliyun cloudsso CreateUser --DirectoryId d-xxxx --UserName zhangsan
aliyun cloudsso CreateGroup --DirectoryId d-xxxx --GroupName ops
aliyun cloudsso AddUserToGroup --DirectoryId d-xxxx --GroupId g-xxxx --UserId u-xxxx
# 4) 分配（把访问配置绑到 RD 账号或资源夹）
aliyun cloudsso CreateAccessAssignment --DirectoryId d-xxxx \
  --AccessConfigurationId ac-xxxx --TargetType RD-Account --TargetId 1234567890123456 \
  --PrincipalType Group --PrincipalId g-xxxx
```

## 7. 生命周期场景

| 场景 | 序列 |
|------|------|
| 员工入职 | `CreateUser` → `AddUserToGroup` → 组已有 `AccessAssignment` 则无需逐账号授权 |
| 员工离职 | `UpdateUserStatus`（禁用）→ `RemoveUserFromGroup` → 视审计要求 `DeleteUser` |
| 新账号加入 | 对新 AccountId 追加 `CreateAccessAssignment`；先用 `ProvisionAccessConfiguration` 把配置下发到该账号 |
| 权限收敛 | `ListAccessAssignments` 全量导出 → 找 `Administrator` 绑定 → 换成最小权限 |
| 对接企业 IdP | `SetExternalSAMLIdentityProvider` → `AddExternalSAMLIdPCertificate` → 验证登录；或走 SCIM 自动同步 |

## 8. 幂等与校验

| 目的 | 命令 | 期望 |
|------|------|------|
| 服务已开 | `aliyun cloudsso GetServiceStatus` | `Opened` |
| 目录已存在 | `aliyun cloudsso ListDirectories` | 含同名 `DirectoryName` |
| 访问配置已存在 | `aliyun cloudsso ListAccessConfigurations --DirectoryId d-xxxx` | 含同名 |
| 分配已存在 | `aliyun cloudsso ListAccessAssignments --DirectoryId d-xxxx --TargetId <account>` | 含同 Principal |
| 异步任务 | `aliyun cloudsso GetTask --DirectoryId d-xxxx --TaskId t-xxxx` / `GetTaskStatus` | `Success` |

## 9. 风险与红线

| 风险 | 表现 | 处置 |
|------|------|------|
| 全域放权 | `Administrator` 绑 Root 资源夹或全员组 | 拒绝执行并给出最小权限替代方案；需用户显式确认才继续 |
| 目录名/用户名不可改 | `DirectoryName` 与账号名创建后难改 | 创建前二次确认命名 |
| MFA 未开 | `GetMFAAuthenticationSettings` 显示未启用 | 建议 `UpdateMFAAuthenticationSettings` 开启 |
| 删除目录 | `DeleteDirectory` 使全部 SSO 分配失效 | 破坏性，需会话内显式确认 + 先导出 `ListAccessAssignments` |
| 废弃 API | 用 `SetMFAAuthenticationStatus`（组"其他（不维护）"） | 改用 `UpdateMFAAuthenticationSettings` |

## 10. 升级判据（何时抽成独立 `alicloud-cloudsso-ops`）

满足任一即抽取，本文件内容原样迁入：

1. 非 LZ、非 RAM 关联的云 SSO 专项需求累计 ≥3 次（如纯 SCIM 排障、纯 IdP 证书轮换工单）。
2. 需要覆盖"其他（不维护）"以外的 96 个 API 全量（本文件当前实际引用 42 个常用 API，可用 `rg -o '`[A-Z][A-Za-z]+'` 与官方 meta 求交集复核）。
3. 本文件超过 300 行。

## 11. 与 `alicloud-landing-zone-ops` 的分工（单一事实源）

| 内容 | 权威位置 |
|------|----------|
| 云 SSO 产品能力、96 API、9 访问配置、目录参数 | **本文件** |
| LZ 搭建期"在哪一步配云 SSO、和核心账号/投递的顺序、验收断言" | `alicloud-landing-zone-ops/references/identities-sso.md`（只引用本文件，不复述全表） |

## 12. 错误码

| 错误码 | 含义 | 处置 |
|--------|------|------|
| `EntityNotExist.Directory` | `DirectoryId` 不存在 | `ListDirectories` 取有效 ID |
| `EntityNotExist.User` / `.Group` / `.AccessConfiguration` | 实体不存在 | 对应 `List*` 校验 |
| `Conflict.DirectoryName` | 目录名重复（全局唯一） | 换名 |
| `ServiceNotEnabled` | 云 SSO 未开通 | `EnableService`（写操作） |
| `Forbidden.RAM` | 身份无 cloudsso 权限 | 检查 RAM 策略 |
| `InvalidParameter` | 参数名/格式错 | `aliyun cloudsso <Api> --help` 对齐 |
| `Throttling` | 限流 | 退避重试 |
