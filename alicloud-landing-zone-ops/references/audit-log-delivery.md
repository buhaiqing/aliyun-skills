# 审计日志统一投递 — ActionTrail / Config → 日志账号 → OSS / SLS

> 定位：LZ 建成后的**审计闭环**。成员账号产生的事件与配置变更，统统汇到**日志账号**，再投递到 OSS（长期存储）或 SLS（实时分析）。
> 固定命名是幂等锚点：**ActionTrail 多账号跟踪 `landingzone-enterprise`**、**Config 全局账号组 `enterprise`**。已存在则沿用，不新建。

## 1. 两类投递源

| 投递源 | 记录什么 | 载体 | 覆盖面 |
|--------|---------|------|--------|
| 操作审计（ActionTrail） | 谁在什么时候对哪个资源做了什么（API 调用事件） | ActionTrail 多账号跟踪 | 全地域、全类型事件（读 + 写） |
| 配置审计（Config） | 资源**配置项**的变更历史与合规判定 | Config 全局账号组（聚合器） | 聚合器覆盖的成员账号 |

两者互补：ActionTrail 回答"谁做了什么"，Config 回答"资源现在长什么样、之前是否合规"。只配其中一个，审计链路不完整。

## 2. 目标账号与目的地

| 项 | 取值 | 说明 |
|----|------|------|
| 目标账号 | **默认日志账号** | LZ 核心账号之一（log） |
| 目的地 | OSS / SLS / 两者都开 | OSS = 长期存储；SLS = 实时分析；合规场景通常两者都开 |
| 目的地归属 | 日志账号 | 存储与日志的付费方都是日志账号 |

## 3. 固定命名（幂等锚点）

| 对象 | 固定名 | 语义 | 幂等规则 |
|------|--------|------|----------|
| ActionTrail 多账号跟踪 | `landingzone-enterprise` | 覆盖全地域、全类型事件 | **已存在多账号跟踪则沿用不新建**（`DescribeTrails --IncludeOrganizationTrail true` 命中即 `reused=true`） |
| Config 全局账号组（聚合器） | `enterprise` | 聚合目录内成员账号的配置审计数据 | **已有全局账号组则沿用不新建**（`ListAggregators` 命中即 `reused=true`） |

> 名字一旦落地就是跨账号、跨项目的检索键；换名会让既有仪表盘、告警规则、归档任务同时失效。

## 4. 参数面

### 4.1 SLS 侧（实时分析）

| 参数 | 要求 | 说明 |
|------|------|------|
| 地域 | 必填 | SLS 所在地域（`region`） |
| 日志空间名 | 全局唯一，建议企业名前缀：`landingzone-actiontrail-xxx` / `landingzone-config-xxx` | 3–63 字符，小写字母 / 数字 / 连字符；同名即冲突 |
| 数据保存时间（Config 侧） | 按留存要求设定 | 对应 SLS logstore 的 `ttl`：1–3650 天，默认 30；`0` = 永久不过期 |

> SLS CLI 是 **REST 风格**（`aliyun sls <METHOD> <path> --header "x-log-apiversion=0.9.0" --body '...'`），不是 `aliyun sls <ApiName> --Param` 形态。命令形态见 `alicloud-sls-ops/references/cli-usage.md`。

### 4.2 OSS 侧（长期存储）

| 参数 | 要求 | 说明 |
|------|------|------|
| 地域 | 必填 | Bucket 所在地域（`aliyun oss` 侧由 endpoint / ossutil 配置决定） |
| 存储空间名（Bucket） | 全局唯一：`landingzone-actiontrail-xxx` / `landingzone-config-xxx` | 小写字母 / 数字 / 连字符；Bucket 名跨租户不可复用 |

> Bucket 创建用 `aliyun oss PutBucket --Bucket <name> --StorageClass Standard --Acl private`（**不是** `CreateBucket`）；删除用 `aliyun oss DeleteBucket --Bucket <name>`。

### 4.3 ActionTrail 侧关键入参（引用 `alicloud-actiontrail-ops`）

| 参数 | 取值 | 说明 |
|------|------|------|
| `Name` | `landingzone-enterprise` | 6–36 字符，小写字母开头，`[a-z0-9_-]` |
| `IsOrganizationTrail` | `true` | 多账号跟踪（组织级） |
| `TrailRegion` | 全地域 | 默认即全地域 |
| `EventRW` | `All` | 全类型事件（读 + 写） |
| `OssBucketName` / `OssKeyPrefix` / `OssWriteRoleArn` | OSS 目的地三元组 | 至少要配一个目的地 |
| `SlsProjectArn` / `SlsWriteRoleArn` | SLS 目的地二元组 | 同上 |

## 5. 投递的先决条件（硬依赖）

```
核心账号（含日志账号）已建 → 才能配置投递
```

**没有日志账号就没有投递目的地**，审计事件无处可去。这就是 LZ 搭建顺序里"核心账号 → 投递"不可乱序的原因：

```text
RD 开通 → 资源夹 → 核心账号 → 财务托管关系 → 云 SSO → 审计投递 → 护栏 → （可选）CEN/DMZ / ACK
```

| 缺失项 | 症状 | 处置 |
|--------|------|------|
| 日志账号未建 | 投递配置无目标账号 | 先建日志账号（账号工厂 / RD），再配置投递 |
| SLS 日志空间未建 | `SlsProjectDoesNotExistException` | 先建 Project + Logstore |
| OSS Bucket 未建 | `BucketDoesNotExistException` | 先建 Bucket |

## 6. 幂等探测命令

```bash
# 1) ActionTrail：多账号跟踪是否已存在（固定名 landingzone-enterprise）
aliyun actiontrail DescribeTrails --IncludeOrganizationTrail true
# 2) Config：全局账号组是否已存在（固定名 enterprise）
证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators
```

命中固定名 → **沿用**，记 `reused=true`，不新建；未命中 → 才进入创建流程。

> CLI 版本边界：`aliyun config` 面向 `2019-01-08`，账号组的**写**操作（`CreateAggregator` / `UpdateAggregator`）属 `2020-09-07` 面。若 CLI 返回 `not a valid api`，改走 2020-09-07 的 SDK 路径（见 `alicloud-config-ops/references/api-sdk-usage.md`）。

## 7. 跨账号语义（谁收、谁发、靠什么打通）

| 角色 | 账号 | 动作 |
|------|------|------|
| 发 | 成员账号 | 产生操作事件 / 配置变更 |
| 收 | 日志账号 | 承载跟踪、账号组、投递目的地（OSS Bucket / SLS Project） |
| 中间 | RAM 授权 | 成员账号的 ActionTrail / Config 服务角色被授权把数据写进日志账号的 OSS / SLS 目的地；日志账号侧策略也需放行 |

没有这层 RAM 授权，配置能提交但事件写不进去（`InsufficientBucketPolicyException` / `InsufficientSlsPolicyException`）。

**委托执行**：

| 动作 | 委托 skill |
|------|-----------|
| ActionTrail 多账号跟踪 | `alicloud-actiontrail-ops` |
| Config 账号组 / 规则 / 投递渠道 | `alicloud-config-ops` |
| SLS Project / Logstore | `alicloud-sls-ops` |
| OSS Bucket / 生命周期 | `alicloud-oss-ops` |

## 8. 成本与释放

| 目的地 | 成本项 | 释放方式 | 破坏性 |
|--------|--------|---------|:------:|
| OSS | 存储费 + 请求费 | 删 Bucket（`aliyun oss DeleteBucket --Bucket <name>`）——需先清空对象 | **是**，需会话内显式确认 |
| SLS | 存储费 + 索引费 | 调整保存时间（改 logstore `ttl`）；或删 Logstore（`DeleteLogStore`） | 删 Logstore **是**；调 `ttl` 否 |

> Bucket 名跨租户不可复用，删掉后同名不能再建；`ttl=0` 表示永久不过期，等于持续计费。

## 9. 最小可执行序列

```bash
# 1) 幂等探测：多账号跟踪 / 全局账号组是否已存在
aliyun actiontrail DescribeTrails --IncludeOrganizationTrail true
证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators
# 2) 建投递目的地（SLS 日志空间 + OSS Bucket，日志账号内；SLS 为 REST 风格）
aliyun sls POST / --header "x-log-apiversion=0.9.0" --body '{"project":"landingzone-actiontrail-xxx","region":"cn-hangzhou"}'
aliyun oss PutBucket --Bucket landingzone-actiontrail-xxx --StorageClass Standard --Acl private
# 3) 配多账号跟踪（固定名；已存在则跳过，记 reused=true）
aliyun actiontrail CreateTrail --Name landingzone-enterprise --IsOrganizationTrail true --TrailRegion All --EventRW All --SlsProjectArn acs:log:cn-hangzhou:<log-acct>:project/landingzone-actiontrail-xxx --OssBucketName landingzone-actiontrail-xxx
# 4) 校验投递健康
aliyun actiontrail GetTrailStatus --Name landingzone-enterprise
```

## 10. 常见失败与定位

| 错误码 | 含义 | 处置 |
|--------|------|------|
| `TrailAlreadyExistsException` | 同名跟踪已存在 | 沿用 + `UpdateTrail`，不新建 |
| `MaximumNumberOfOrganizationTrailExceeded` | 组织级跟踪已存在 | 沿用现有的 |
| `InvalidDeliveryConfigurationException` | OSS / SLS / MaxCompute 一个都没配 | 至少给一个目的地 |
| `BucketDoesNotExistException` | Bucket 不存在或地域错 | 先建 Bucket 且地域对齐 |
| `SlsProjectDoesNotExistException` | SLS Project ARN 错 | 核对 ARN 与地域 |
| `InsufficientBucketPolicyException` / `InsufficientSlsPolicyException` | 服务关联角色缺授权 | 修 Bucket / SLS 侧策略 |
