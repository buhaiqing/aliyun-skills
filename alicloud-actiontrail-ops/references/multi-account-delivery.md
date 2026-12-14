# 多账号投递 — ActionTrail 多账号跟踪执行细节

> 范围：ActionTrail 侧的执行细节（参数语义 / 幂等探测 / 校验 / 回滚 / 成本 / 失败定位）。
> 投递目标选哪个、什么时候做、验收标准由 `alicloud-landing-zone-ops` 决定，本文件不复述该侧内容。
>
> 执行约定（仓库 §15.8）：所有 `aliyun` 调用经 wrapper 执行 —
> `./scripts/actiontrail-harness-wrapper.sh <action> [params]`；下列 `aliyun actiontrail ...` 为底层命令原文。

## 1. 多账号跟踪是什么

| 项 | 值 |
|----|----|
| 定义 | 在资源目录（Resource Directory）管理账号下创建的跟踪，一次配置覆盖目录内全部成员账号的操作事件 |
| 关键开关 | `IsOrganizationTrail=true` |
| 配额 | 每个账号仅一个多账号跟踪 |
| 覆盖地域 | `TrailRegion` = 全部地域（CLI 枚举 `All`，语义等同 `all`） |
| 事件类型 | `EventRW` = `Write` / `Read` / `All` |
| 管理侧命令 | `CreateTrail` / `UpdateTrail` / `DescribeTrails` / `GetTrailStatus` |
| 创建位置 | 资源目录管理账号（LZ 场景下即日志账号，由 LZ 侧确认） |

## 2. 固定命名（幂等锚点）

| 项 | 值 |
|----|----|
| 跟踪名 | `landingzone-enterprise` |
| 复用规则 | 已存在多账号跟踪（名为 `landingzone-enterprise`，或任一 `IsOrganizationTrail=true` 的跟踪）则沿用该跟踪，**不新建第二个** |
| 判定字段 | `DescribeTrails` 返回的 `TrailList[].Name` 与 `TrailList[].IsOrganizationTrail` |
| 复用后动作 | 改投递目标用 `UpdateTrail`；不改名、不重建、不删旧建新 |

## 3. 关键参数

| 参数 | 含义 | 取值 / 注意 |
|------|------|-------------|
| `IsOrganizationTrail` | 是否为多账号跟踪 | `true` = 多账号（覆盖目录成员）；`false` 或缺省 = 只收本账号事件 |
| `TrailRegion` | 事件地域范围 | 全部地域（CLI 枚举 `All`，语义等同 `all`）；不设则只收单地域 |
| `EventRW` | 事件类型 | `Write` / `Read` / `All`；合规审计场景取 `All` |
| `OssBucketName` | OSS 投递目标 | Bucket 名全局唯一；与 `OssKeyPrefix`、`OssWriteRoleArn` 配合 |
| `OssWriteRoleArn` | OSS 写入角色 ARN | 与 `OssBucketName` 成对出现 |
| `SlsProjectArn` | SLS 投递目标 | 形如 `acs:log:<region>:<account>:project/<project>` |
| `SlsWriteRoleArn` | SLS 写入角色 ARN | 与 `SlsProjectArn` 成对出现 |
| `RoleNameForTrail` | 跟踪使用的服务角色名 | 跨账号投递的授权对象，授权时按此角色绑定 |
| `Name` | 跟踪名 | 固定 `landingzone-enterprise` |

## 4. 投递目标

| 目的地 | 参数 | 用途 | 状态 |
|--------|------|------|------|
| OSS | `OssBucketName`（+ `OssKeyPrefix`） | 长期存储 | 默认开启 |
| SLS | `SlsProjectArn` + `SlsWriteRoleArn` | 实时分析 | 默认开启 |

两者可同时开启。目标账号 = LZ 的日志账号（目标由 LZ 侧确定，本文件不重复该侧口径）。

## 5. 跨账号语义

| 环节 | 位置 | 内容 |
|------|------|------|
| 发 | 成员账号 | 成员账号产生操作事件，由多账号跟踪汇聚 |
| 收 | 日志账号 | 事件写入日志账号内的 OSS Bucket / SLS Project |
| 中间 | RAM 角色授权 | 跟踪写 OSS/SLS 需在日志账号内给 ActionTrail 服务角色授权（角色名见 `RoleNameForTrail`） |

三个动作缺一不可：

| # | 动作 | 缺失后果 |
|---|------|---------|
| 1 | 创建多账号跟踪 | 无事件源，成员账号事件无处汇聚 |
| 2 | 投递目标就绪（OSS Bucket / SLS Logstore） | 事件无处落地，投递失败 |
| 3 | 服务角色授权 | 配置可提交但事件写不进去，投递状态不为 logging |

## 6. 幂等探测（执行前）

```bash
# 1) 是否已存在多账号跟踪（任意名称）
aliyun actiontrail DescribeTrails --IncludeOrganizationTrail true

# 2) 固定名是否已被占用
aliyun actiontrail DescribeTrails --NameList landingzone-enterprise

# 3) 当前投递是否在记录
aliyun actiontrail GetTrailStatus --Name landingzone-enterprise
```

| 探测结果 | 动作 |
|----------|------|
| 命中 `landingzone-enterprise` 且 `IsOrganizationTrail=true` | 沿用，跳过创建 |
| 命中任一其他 `IsOrganizationTrail=true` 的跟踪 | 沿用该跟踪（每账号仅一个多账号跟踪，不新建第二个） |
| 命中 `landingzone-enterprise` 但 `IsOrganizationTrail=false` | 名称冲突：沿用已有的多账号跟踪，或另择名称（取舍由 LZ 侧决策） |
| 均未命中 | 新建 `landingzone-enterprise` |
| `GetTrailStatus` 的 `IsLogging=false` | 投递未开启 → `StartLogging`，并查第 5 节的角色授权 |

## 7. 创建与更新

```bash
# 创建（管理账号内执行；投递目的地由 LZ 侧给出）
aliyun actiontrail CreateTrail \
  --Name landingzone-enterprise \
  --IsOrganizationTrail true \
  --TrailRegion All \
  --EventRW All \
  --OssBucketName <oss-bucket> \
  --SlsProjectArn acs:log:<region>:<log-account>:project/<log-project> \
  --SlsWriteRoleArn <sls-write-role-arn>

# 开启投递
aliyun actiontrail StartLogging --Name landingzone-enterprise

# 改投递目标（改回原目标即回滚，见第 9 节）
aliyun actiontrail UpdateTrail \
  --Name landingzone-enterprise \
  --OssBucketName <oss-bucket> \
  --SlsProjectArn acs:log:<region>:<log-account>:project/<log-project>
```

| 项 | 说明 |
|----|------|
| 初始状态 | 跟踪创建后不投递，需 `StartLogging` 才记录并投递 |
| 目的地下限 | `OssBucketName` / `SlsProjectArn` / `MaxComputeProjectArn` 至少一个 |
| 覆盖范围 | 由 `IsOrganizationTrail`（账号范围）与 `TrailRegion`（地域范围）决定 |
| 更新入口 | 投递目标、事件类型走 `UpdateTrail`；建流程不删旧建新 |

## 8. 校验命令

| # | 命令 | 期望 |
|---|------|------|
| 1 | `aliyun actiontrail GetTrailStatus --Name landingzone-enterprise` | `IsLogging=true` |
| 2 | `aliyun actiontrail DescribeTrails` | `TrailList` 含 `landingzone-enterprise`，且 `IsOrganizationTrail=true` |
| 3 | `aliyun oss ls \| grep landingzone-actiontrail` | 命中投递 Bucket（`landingzone-actiontrail` 前缀） |
| 4 | SLS 侧查 logstore（命令见下） | logstore 存在且有来自成员账号的新写入 |

```bash
# 4a) 列 logstore
aliyun sls GET /logstores \
  --header "x-log-apiversion=0.9.0" \
  --project "<log-project>"

# 4b) 查最近 1 小时的投递数据
aliyun sls GET /logstores/<logstore>/logs \
  --header "x-log-apiversion=0.9.0" \
  --project "<log-project>" \
  --from $(date -u -d '1 hour ago' +%s 2>/dev/null || date -u -v-1H +%s 2>/dev/null) \
  --to $(date -u +%s) \
  --line 100
```

## 9. 回滚

| 动作 | 命令 | 破坏性 |
|------|------|:------:|
| 改投递目标 | `UpdateTrail` 改回原目标 | 否 |
| 停投 | `aliyun actiontrail StopLogging --Name landingzone-enterprise` | **是**（停止事件记录）→ 需会话内显式确认 |
| 删跟踪 | `aliyun actiontrail DeleteTrail --Name landingzone-enterprise` | **是** → 需确认已无合规留存要求 |

## 10. 成本与释放

| 项 | 计费 | 释放方式 | 破坏性 |
|----|------|----------|:------:|
| OSS 投递 | 存储费 + 请求费 | 删 Bucket | 是，需确认 |
| SLS 投递 | 存储费 + 索引费 | 调整 Logstore 保存时间；或删 Logstore | 删 Logstore 是；调 `ttl` 否 |
| 跟踪本身 | 不计费 | 随 `DeleteTrail` 一并释放 | 是，需确认 |

## 11. 常见失败

| 症状 | 根因 | 定位 | 处置 |
|------|------|------|------|
| 只有管理账号的事件 | `IsOrganizationTrail` 未开 | `DescribeTrails` 看 `IsOrganizationTrail` | 用 `IsOrganizationTrail=true` 创建多账号跟踪 |
| 只收单地域事件 | `TrailRegion` 未设全部地域 | `DescribeTrails` 看 `TrailRegion` | `UpdateTrail` 改为全部地域 |
| 投递状态非 logging | 投递角色未授权 | `GetTrailStatus` + 日志账号内角色授权 | 按 `RoleNameForTrail` 给服务角色授权 |
| Bucket 名冲突 | OSS Bucket 名全局唯一 | `aliyun oss ls` | 沿用已有 Bucket 或另择名称 |
| 事件重复记录 | 已有单账号跟踪与新多账号跟踪并存 | `DescribeTrails` 看跟踪数量与各自形态 | 停用多余跟踪（`StopLogging`），不直接删 |
| `MaximumNumberOfOrganizationTrailExceeded` | 每账号仅一个多账号跟踪 | — | 沿用已有的多账号跟踪 |
| `InvalidDeliveryConfigurationException` | 三类目的地一个都没配 | — | 至少给一个目的地 |

## 12. 与 landing-zone-ops 的分工

| 事项 | 归属 | 说明 |
|------|------|------|
| 投到哪里（Bucket / Project / 目标账号） | `alicloud-landing-zone-ops` | 该 skill 决定目标与时机 |
| 什么时候做、验收标准 | `alicloud-landing-zone-ops` | 交付节奏与合规留存要求 |
| 多账号跟踪参数、幂等探测、校验、回滚、失败定位 | 本文件（`alicloud-actiontrail-ops`） | ActionTrail 侧执行细节 |
| OSS Bucket / SLS Project / Logstore 资源操作 | `alicloud-oss-ops` / `alicloud-sls-ops` | 资源侧 |

两侧各自维护本侧内容，不互相复述对方口径。
