# 具体实施文档模板（Landing Zone）

> 契约镜像：逐条落实 `assets/deliverable-contract.yaml`（`contract_version: 1.0`）。
> 产出文件名 `lz-implementation-<slug>.md`；章节标题、字段名、列名、状态词不得改写。
> 上游输入：评估文档 `lz-assessment-<slug>.md`；本文件的验收清单必须回引评估文档的 `G-xx`。

## 生成顺序

1. 读评估文档 `lz-assessment-<slug>.md`，取 `## 3. 差距评估` 的全部 `G-xx` 行（差距项 / 期望 / 状态 / 证据）。
2. 每个 `G-xx` 映射到至少一条验收项 `A-xx`（契约 R5）；`gap` 与 `blocked` 的差距必须落到具体步骤 `S-xx`。
3. 按硬依赖排序生成 `S-xx`：开通 RD → 资源夹 → 核心账号 → 财务托管 → 云 SSO → 审计投递 → 护栏 →（可选）CEN/DMZ →（可选）ACK。乱序即不合格。
4. 每条 `S-xx` 写满四件套：命令 + 幂等探测 + 期望输出 + 回滚（契约 R4），缺一列即不合格。
5. 破坏性操作从 `## 2` 剥离，单列到 `## 4`（契约 R7）：`## 2` 只放常规写操作，破坏性命令原文只出现在 `## 4`。
6. 写 `## 5` 回滚方案（回滚触发条件 / 逐阶段回滚命令 / 数据保全）与 `## 6` 成本与释放（计费项 / 释放命令 / 释放后影响）。
7. 自检契约 R1–R10：状态词只用 `ok` / `gap` / `blocked` / `unknown`；验收命令要么以 `aliyun` 开头，要么写 `[BLOCKED:no-credentials]`；两份文档契约版本一致。

### 执行模式判定（写入 `## 0.` 的「执行模式」字段）

| 模式 | 判定依据 | 本轮取用 |
|------|---------|---------|
| `console-wizard` | 动作只存在于控制台向导，无对应可执行 API | 人执行向导，Agent 只给步骤与验收 |
| `api-orchestration` | 动作有对应 API（RD / Config / ActionTrail / CloudSSO / governance） | Agent 按固定序列调用 |
| `terraform` | 目录内有 Terraform 编排文件，资源由 IaC 落地 | 走 `terraform plan` / `terraform apply` |
| `mixed` | 同一目标里两类并存 | 分段标注哪一段走哪条 |

> Landing Zone 搭建本身没有 OpenAPI（不存在「创建 LZ」的接口），执行模式必须显式判定并写清依据：资源目录开通、结算关系、防护规则档位启用走控制台（`console-wizard`）；资源夹、核心账号、云 SSO、审计投递、账号工厂有 API（`api-orchestration`）；两者并存时取 `mixed`。

## 模板骨架

```text
# Landing Zone 实施文档 — {{user.org_name}}

## 0. 元信息

| 字段 | 值 |
|------|-----|
| 对应评估文档 | {{output.assessment_doc}} |
| 契约版本 | 1.1 |
| 适用蓝图 | {{output.blueprint}} |
| 执行模式 | {{output.execution_mode}} |
| 凭证状态 | {{output.credential_state}} |

执行模式判定依据：{{output.execution_mode_basis}}

## 1. 前置条件

| 项 | 要求 | 校验方式 | 状态 |
|----|------|---------|------|
| CLI 版本 | >= 3.3.23 | `aliyun version` | {{output.pre_cli_status}} |
| 插件 | {{output.pre_plugins}} | `aliyun plugin list` | {{output.pre_plugin_status}} |
| 权限 | {{output.pre_permissions}} | `aliyun sts GetCallerIdentity` | {{output.pre_permission_status}} |
| 凭证 | {{output.pre_credential}} | `aliyun sts GetCallerIdentity` | {{output.pre_credential_status}} |
| 幂等基线 | {{output.pre_idempotent_baseline}} | `aliyun resourcemanager GetResourceDirectory` | {{output.pre_baseline_status}} |

## 2. 实施步骤

| ID | 步骤 | 命令 | 幂等探测 | 期望输出 | 失败处置 | 回滚 |
|----|------|------|---------|---------|---------|------|
| S-01 | {{output.s01_step}} | {{output.s01_command}} | {{output.s01_probe}} | {{output.s01_expect}} | {{output.s01_on_fail}} | {{output.s01_rollback}} |
| S-02 | {{output.s02_step}} | {{output.s02_command}} | {{output.s02_probe}} | {{output.s02_expect}} | {{output.s02_on_fail}} | {{output.s02_rollback}} |

S-03 起同结构逐条展开；破坏性操作不进本表，改列 `## 4`。

## 3. 验收清单

来源差距列填评估文档的差距 ID，形如 `G-03`（契约 R5）。

| ID | 来源差距 | 校验命令 | 期望值 | 状态 |
|----|---------|---------|--------|------|
| A-01 | {{output.a01_gap}} | {{output.a01_command}} | {{output.a01_expect}} | {{output.a01_status}} |
| A-02 | {{output.a02_gap}} | {{output.a02_command}} | {{output.a02_expect}} | {{output.a02_status}} |

## 4. 破坏性操作确认

| ID | 操作 | 影响 | user_confirmation | 替代方案 |
|----|------|------|-------------------|---------|
| D-01 | {{output.d01_operation}} | {{output.d01_impact}} | {{output.d01_confirmation}} | {{output.d01_alternative}} |

## 5. 回滚方案

| 项 | 内容 |
|----|------|
| 回滚触发条件 | {{output.rollback_trigger}} |
| 逐阶段回滚命令 | {{output.rollback_commands}} |
| 数据保全 | {{output.rollback_data_retention}} |

## 6. 成本与释放

| ID | 计费项 | 释放命令 | 释放后影响 |
|----|--------|---------|-----------|
| C-01 | {{output.c01_item}} | {{output.c01_release_command}} | {{output.c01_release_impact}} |
```

## 完整示例

示例文件：`lz-implementation-manufacturing-30.md`。诉求：某离散制造企业 30 个业务账号，要求统一审计与护栏，预算敏感。

## 0. 元信息

| 字段 | 值 |
|------|-----|
| 对应评估文档 | lz-assessment-manufacturing-30.md |
| 契约版本 | 1.1 |
| 适用蓝图 | standard |
| 执行模式 | mixed |
| 凭证状态 | 部分到位：管理账号 AccessKey 已提供（只走环境变量，不进命令行）；成员账号凭证与云 SSO 只读角色未授权 |

执行模式判定依据：资源目录开通、结算关系设置、防护规则档位启用无 CLI 写接口，走控制台（`console-wizard`）；资源夹、核心账号、云 SSO、审计投递、账号工厂有 API（`api-orchestration`）；两段并存故取 `mixed`——S-01、S-07、S-13 由人执行控制台，S-02 至 S-06 与 S-08 至 S-12 走 CLI/API。

## 1. 前置条件

| 项 | 要求 | 校验方式 | 状态 |
|----|------|---------|------|
| CLI 版本 | >= 3.3.23 | `aliyun version` | ok |
| 插件 | `aliyun-cli-governance`、`aliyun-cli-cloudsso`、`aliyun-cli-resourcemanager`、`aliyun-cli-config`、`aliyun-cli-actiontrail` | `aliyun plugin list` | ok |
| 权限 | 管理账号具备资源目录管控、账号工厂、配置审计规则读写、操作审计写、云 SSO 目录与访问配置写 | `aliyun sts GetCallerIdentity` | ok |
| 凭证 | 管理账号 AK/SK 经 `ALIBABA_CLOUD_ACCESS_KEY_ID` 与 `ALIBABA_CLOUD_ACCESS_KEY_SECRET` 环境变量注入 | `aliyun sts GetCallerIdentity` | ok |
| 幂等基线 | RD 目录、已有资源夹、已有账号组、已有跟踪、已有云 SSO 目录的现状快照已存档 | `aliyun resourcemanager GetResourceDirectory` | ok |

## 2. 实施步骤

| ID | 步骤 | 命令 | 幂等探测 | 期望输出 | 失败处置 | 回滚 |
|----|------|------|---------|---------|---------|------|
| S-01 | 开通资源目录（控制台向导） | 控制台「资源目录」向导，无 CLI 写接口 | `aliyun resourcemanager GetResourceDirectory` | `Status=Enabled` 并返回目录 Id；已开通记 reused=true 不重复开通 | `ResourceDirectoryNotOpened` 按 troubleshooting.md §6（E-RD）处理；向导未完成则停在本步 | RD 开通后不可关闭，回滚点为 S-01 之前，释放后续新建资源（§4 D-01、D-02） |
| S-02 | 建 Core 与 Applications 资源夹 | `aliyun resourcemanager CreateFolder --ParentFolderId r-xxx --FolderName Core`（Applications 同形） | `aliyun resourcemanager ListFoldersForParent --ParentFolderId r-xxx` | 返回 `FolderId`；同名资源夹已存在则复用并记 reused=true | `EntityNotExists.Folder` 复核 ParentFolderId；`InvalidParameter` 查 `aliyun help resourcemanager CreateFolder` 后重跑一次 | §5 阶段 1；释放资源夹的命令登记在 §4 D-01，需会话内确认后执行 |
| S-03 | 建日志核心账号 | `aliyun governance enroll-account --account-name-prefix corp-log --display-name "日志账号" --folder-id fd-xxx --payer-account-uid <财务账号UID>` | `aliyun governance list-enrolled-accounts --max-results 50` | 返回账号标识，轮询至 `Status=Success` | `AccountNameConflict` 改前缀后复用；`ServiceNotOpened` 先执行 `aliyun governance open-governance-service` | §5 阶段 1；账号释放动作登记在 §4 D-01 |
| S-04 | 建财务、安全、共享服务三类核心账号 | `aliyun governance batch-enroll-accounts --biz-region-id <region> --baseline-id bf-xxx --accounts AccountUid=1111111111111111 --accounts AccountUid=2222222222222222` | `aliyun governance list-enrolled-accounts --max-results 50` | 3 个账号 `Status=Success`；每批不超过 5 个 AccountUid | `InvalidParameter.ArraySize` 拆成 5 个一批；`AccountNameConflict` 复用同名账号 | §5 阶段 1 |
| S-05 | 建账号工厂基线并核对基线项 | `aliyun governance create-account-factory-baseline --biz-region-id <region> --baseline-name corp-baseline --baseline-items Name=<item> Version=<v> --baseline-items Name=<item> Version=<v>` | `aliyun governance list-account-factory-baselines` | 返回新 `BaselineId`；同名基线已存在则复用 | `InvalidParameter` 用 `aliyun governance list-account-factory-baseline-items --max-results 50` 对齐基线项名 | §5 阶段 1；删除基线的命令登记在 §4 D-03 |
| S-06 | 邀请 30 个业务账号入 Applications（3 批，每批不超过 10 个） | `aliyun resourcemanager InviteAccountToResourceDirectory --TargetEntity <account-id> --TargetType Account --Note "Landing Zone 邀请"` | `aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50` | 每批返回邀请受理；邀请邮件 12 小时内确认 | `Throttling` 退避重试一次；超 12 小时未确认则重新发起同批邀请 | 未确认的邀请作废即回滚；已确认成员需移出时按 §4 D-02 |
| S-07 | 设置财务托管关系（控制台结算设置，无 CLI 写接口） | 控制台「资源目录 → 结算设置」：结算方式选财务托管，托管账号选财务账号 | `aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50` | 30 个业务账号的结算账号指向财务账号 UID | 读回不一致时以控制台为准重设一次，仍不一致则停在本步 | 结算方式改回各账号自主结算即回滚，无破坏性动作 |
| S-08 | 建云 SSO 目录与 9 个内置访问配置 | `aliyun cloudsso CreateDirectory --DirectoryName corp-lz --endpoint cloudsso.<region>.aliyuncs.com`，再 `aliyun cloudsso CreateAccessConfiguration --DirectoryId d-xxx --AccessConfigurationName Administrator` | `aliyun cloudsso ListDirectories` 与 `aliyun cloudsso ListAccessConfigurations --DirectoryId d-xxx` | 目录 Id 与 9 个内置访问配置就位；同名目录或访问配置已存在则复用 | `InvalidParameter` 查 `aliyun cloudsso <Api> --help`；`AccessConfigurationNameConflict` 复用同名配置 | §5 阶段 3；解绑命令登记在 §4 D-06 |
| S-09 | 把访问配置绑定到 Core 资源夹 | `aliyun cloudsso CreateAccessAssignment --DirectoryId d-xxx --AccessConfigurationId ac-xxx --TargetType Folder --TargetId fd-core` | `aliyun cloudsso ListAccessAssignments --DirectoryId d-xxx` | 绑定关系存在且目标为 Core 资源夹；已存在则跳过 | `EntityNotExists.AccessConfiguration` 复核访问配置 Id | §5 阶段 3；解绑命令登记在 §4 D-06 |
| S-10 | 建投递目的地（Logstore 与 Bucket） | `aliyun sls POST /logstores --header "x-log-apiversion=0.9.0" --body '{"project":"landingzone-actiontrail-xxx","region":"cn-hangzhou","logstore":"audit","ttl":30}'`，再 `aliyun oss PutBucket --Bucket landingzone-actiontrail-xxx --StorageClass Standard --Acl private` | `aliyun sls GET /logstores --header "x-log-apiversion=0.9.0"` 与 `aliyun oss ListBuckets` | Logstore 与 Bucket 均存在，地域对齐 cn-hangzhou | `BucketAlreadyExists` 复核 Bucket 名（跨租户不可复用）；`SlsProjectDoesNotExistException` 先建 Project | §5 阶段 4；释放命令登记在 §4 D-08 |
| S-11 | 创建操作审计多账号跟踪 `landingzone-enterprise` | `aliyun actiontrail CreateTrail --Name landingzone-enterprise --IsOrganizationTrail true --TrailRegion All --EventRW All --SlsProjectArn acs:log:cn-hangzhou:<log-acct>:project/landingzone-actiontrail-xxx --OssBucketName landingzone-actiontrail-xxx` | `aliyun actiontrail DescribeTrails --IncludeOrganizationTrail true` | 返回跟踪 Id；同名跟踪已存在则沿用，不新建第 6 条 | `TrailAlreadyExistsException` 改走 UpdateTrail；`InsufficientSlsPolicyException` 补日志账号侧 RAM 授权 | §5 阶段 4；删除跟踪的命令登记在 §4 D-07 |
| S-12 | 创建配置审计全局账号组 `enterprise` | `证据:CreateAggregator 无 CLI ⇒ SDK config-20200907 或控制台`（写操作属 2020-09-07 面，CLI 报 `not a valid api` 时改走 SDK 路径） | `证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators（见 cli-usage §4.6）` | 存在名为 `enterprise` 的账号组并返回 AggregatorId；已存在则复用 | `not a valid api` 改走 2020-09-07 SDK；`Throttling` 退避重试一次 | §5 阶段 4；删除命令登记在 §4 D-07 |
| S-13 | 启用防护规则（必选档先开，再按推荐档分批） | 控制台「资源目录治理 → 防护规则」按档启用（CLI 写面未在 `aliyun config` 2019-01-08 提供） | `证据:聚合规则清单无 CLI ⇒ SDK config-20200907 ListAggregateConfigRules` | 必选 7 条 `Status=ACTIVE`；推荐档逐批开启并留命中清单 | 规则状态异常按 troubleshooting.md §3 处理；存量资源命中先只读统计再分批启用 | §5 阶段 5；批量关闭命令登记在 §4 D-04 |
| S-14 | 触发治理成熟度检测并留档 | `aliyun governance run-evaluation --evaluation-domain CloudGovernance`，再 `aliyun governance list-evaluation-results` | `aliyun governance list-evaluation-results` | 终态字段出五支柱分数；`cloud` 与 `ai` 两套独立计分不混用 | `Throttling` 退避重试；`ServiceNotOpened` 先执行 `aliyun governance open-governance-service` | 检测与报告为只读性质，无需回滚；报告链接取 `aliyun governance generate-evaluation-report --report-type EvaluationAccountExcelReport --evaluation-domain CloudGovernance` |

本轮不执行 CEN/DMZ 与 ACK：网络要求未提出统一出入口，约束条件为预算敏感；后续启用时按「护栏 → CEN/DMZ → ACK」顺序追加步骤。

## 3. 验收清单

| ID | 来源差距 | 校验命令 | 期望值 | 状态 |
|----|---------|---------|--------|------|
| A-01 | G-09 | `aliyun resourcemanager GetResourceDirectory` | `Status=Enabled` 且返回目录 Id | ok |
| A-02 | G-02 | `aliyun resourcemanager ListFoldersForParent --ParentFolderId r-xxx` | 返回 Core 与 Applications 两个资源夹的 FolderId | ok |
| A-03 | G-10 | `aliyun governance list-enrolled-accounts --max-results 50` | 4 类核心账号 `Status=Success` | ok |
| A-04 | G-08 | `aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50` | 成员数 35（管理 1 + 核心 4 + 业务 30） | gap |
| A-05 | G-11 | `aliyun actiontrail GetTrailStatus --Name landingzone-enterprise` | 状态为 Enable 且投递目标指向 Logstore 与 Bucket | gap |
| A-06 | G-12 | `证据:聚合规则清单无 CLI ⇒ SDK config-20200907 ListAggregateConfigRules` | 必选 7 条 ACTIVE，推荐档未开 | gap |
| A-07 | G-12 | [BLOCKED:no-credentials] | 30 个成员账号内规则实际生效范围与命中项清单 | blocked |
| A-08 | G-13 | [BLOCKED:no-credentials] | 云 SSO 目录存在且 9 个内置访问配置就位 | blocked |
| A-09 | G-03 | `证据:聚合规则清单无 CLI ⇒ SDK config-20200907 ListAggregateConfigRules` | 必选 7 条加用户指定档位全部 ACTIVE | unknown |

A-04 缺口为第 2 批 10 个账号邀请未在 12 小时窗口内确认；A-05 缺口为日志账号侧 RAM 授权未补齐，事件写入被拒；A-06 缺口为推荐档按批推进中；A-07 与 A-08 缺成员账号凭证与云 SSO 只读角色；A-09 待用户确认护栏档位。

## 4. 破坏性操作确认

| ID | 操作 | 影响 | user_confirmation | 替代方案 |
|----|------|------|-------------------|---------|
| D-01 | 释放本轮新建的资源夹与核心账号：`aliyun resourcemanager DeleteFolder --FolderId fd-xxx` | 资源夹及其成员在目录树中不可见，目录治理与护栏作用域同步失效 | 待会话内确认 | 保留资源夹并冻结成员，不做删除 |
| D-02 | 移除 RD 成员账号：`aliyun resourcemanager RemoveCloudAccount --AccountId <uid>` | 成员账号退出目录，账号本身与云上资源不删除，目录内护栏不再覆盖该账号 | 待会话内确认 | 保留成员关系，改用云 SSO 访问配置收敛权限 |
| D-03 | 删除账号工厂基线：`aliyun governance delete-account-factory-baseline --baseline-id bf-xxx` | 该基线不能再用于批量开号，已开账号不受影响 | 待会话内确认 | 保留基线并停止引用 |
| D-04 | 批量关闭防护规则：`aliyun config delete-config-rules --config-rule-ids <id1>,<id2>` | 护栏失效，存量资源失去合规约束；必选 7 条本就不可删 | 待会话内确认 | 只停用非必选档，必选档保持 ACTIVE |
| D-05 | 注销治理服务：`aliyun governance decommission-governance` | 账号工厂与成熟度检测整体停用，不可恢复 | 待会话内确认 | 不注销，仅停用账号工厂入口 |
| D-06 | 解绑云 SSO 访问配置：`aliyun cloudsso DeleteAccessAssignment --DirectoryId d-xxx --AccessConfigurationId ac-xxx --TargetType RD-Account --TargetId <uid> --PrincipalType Group --PrincipalId g-xxx` | 统一登录入口失效，成员需改用 RAM 直连 | 待会话内确认 | 保留绑定并收窄访问配置权限 |
| D-07 | 删除审计投递对象：`aliyun actiontrail DeleteTrail --Name landingzone-enterprise` 与 `证据:DeleteAggregators 无 CLI ⇒ SDK config-20200907 --AggregatorIds ca-xxx` | 统一投递停止，事件不再进入日志账号 | 待会话内确认 | 保留跟踪与账号组，只调投递目的地范围 |
| D-08 | 释放投递目的地：`aliyun sls DELETE /logstores/audit --header "x-log-apiversion=0.9.0"` 与 `aliyun oss DeleteBucket --Bucket landingzone-actiontrail-xxx` | 审计事件停止落盘，归档不可查；同名 Bucket 删后不可重建 | 待会话内确认 | 只调 Logstore 保存期，不删 Logstore 与 Bucket |

## 5. 回滚方案

| 项 | 内容 |
|----|------|
| 回滚触发条件 | 任一 S 步骤按 troubleshooting.md 固定五步处理后仍失败；A-04、A-05、A-06 连续两轮验收未收敛；护栏误伤存量业务造成生产影响；结算关系指向错误账号导致账单归属错位 |
| 逐阶段回滚命令 | 按下表顺序执行；破坏性命令原文登记在 §4 对应 D 行，执行前需会话内显式确认并写入 trace 的 user_confirmation |
| 数据保全 | 回滚前导出审计事件（Logstore 与 Bucket 双份留存）、成员账号 AccountUid 清单、账号工厂基线清单、规则命中清单；回滚窗口内不删 Logstore 与 Bucket；成员账号业务数据不在回滚范围 |

| 阶段 | 回滚动作 | 命令 | 破坏性确认项 | 数据保全 |
|------|---------|------|-------------|---------|
| 阶段 1 骨架（RD / 资源夹 / 核心账号） | 释放本轮新建的资源夹与核心账号 | §4 D-01 | D-01 | 新建核心账号内无业务数据；账号清单导出留档 |
| 阶段 2 纳管（邀请 30 个业务账号） | 撤销未确认的邀请；已确认成员移出目录 | §4 D-02 | D-02 | 成员账号业务数据不受影响；AccountUid 清单留档 |
| 阶段 3 身份（云 SSO 目录与访问配置） | 解绑访问配置 | §4 D-06 | D-06 | 无业务数据；绑定关系导出留档 |
| 阶段 4 审计投递（跟踪与账号组） | 停用统一投递与投递目的地 | §4 D-07、D-08 | D-07、D-08 | 事件已在 Logstore 与 Bucket 双份留存，回滚前先导出 |
| 阶段 5 护栏 | 停用本轮开启的推荐档规则 | §4 D-04 | D-04 | 规则命中清单导出留档；必选 7 条保持 ACTIVE |

## 6. 成本与释放

| ID | 计费项 | 释放命令 | 释放后影响 |
|----|--------|---------|-----------|
| C-01 | SLS Logstore 存储与索引费用（操作审计与配置审计投递） | `aliyun sls DELETE /logstores/audit --header "x-log-apiversion=0.9.0"`；或调 Logstore `ttl` 缩短保存期，不删 Logstore | 删 Logstore 后审计事件停止落盘，后续事件丢弃；已归档到 Bucket 的副本不受影响 |
| C-02 | OSS Bucket 存储与请求费用（审计归档） | `aliyun oss DeleteBucket --Bucket landingzone-actiontrail-xxx`（需先清空对象） | 归档不可查；Bucket 名跨租户不可复用，删除后同名不能再建 |
| C-03 | 云企业网络实例费与转发路由器带宽费 | `aliyun cen DeleteTransitRouter --TransitRouterId tr-xxx` 或 `aliyun cen DeleteCenInstance --CenId cen-xxx` | 本轮未创建，无费用；后续启用时删除后跨账号互通中断 |
| C-04 | NAT 网关实例费与 EIP 带宽费 | `aliyun vpc DeleteNatGateway --NatGatewayId ngw-xxx`；`aliyun ecs ReleaseEipAddress --AllocationId eip-xxx` | 本轮未创建，无费用；后续启用时释放后公网出入流量中断 |
| C-05 | ACK Pro 集群管理费与节点费 | `aliyun cs DeleteCluster --Id c-xxx` | 本轮未部署，无费用；后续部署时删集群后工作负载一并下线 |

上表释放命令中属破坏性动作的（删 Bucket、删 Logstore、删 TR 或 CEN、删 NAT、释放 EIP、删集群）执行前按 §4 的确认要求取得会话内显式确认。

## 不合格样例对照

| # | 不合格样例 | 违反 | 合格写法 |
|---|-----------|------|---------|
| 1 | 步骤行只有命令与期望输出，幂等探测或回滚列空着 | 契约 R4：步骤缺四件套 | 每个 S 行写满命令 + 幂等探测 + 期望输出 + 回滚，缺一列即不合格 |
| 2 | 验收行「来源差距」列写「护栏相关问题」而不是 `G-12` | 契约 R5：验收项未引用差距 ID | 来源差距列逐条写评估文档的 `G-xx`，一个验收项只对一个差距 |
| 3 | 把移除成员账号写进 `## 2` 主流程，与建资源夹同级执行 | 契约 R7：破坏性操作未隔离 | 破坏性操作移入 `## 4`，`user_confirmation` 列写待会话内确认或用户原话 |
| 4 | `## 0.` 的执行模式留空，或写「按需执行」 | 执行模式未判定，实施者无法决定谁动手 | 按「console-wizard / api-orchestration / terraform / mixed」四选一，并在同节写出判定依据 |
| 5 | 成本行只写「SLS 费用」，释放方式列写「视情况清理」 | 契约要求每项成本给出释放命令与释放后影响 | 每行给出可执行的释放命令与释放后的业务影响 |
| 6 | 状态列写词表之外的自造值（表示「不涉及」或「部分完成」的近义词） | 契约 R8：状态词表是封闭集合 | 只用 `ok` / `gap` / `blocked` / `unknown`；未取证写 `blocked` 并带 `[BLOCKED:no-credentials]` |
| 7 | 步骤顺序把「启用防护规则」排在「开通 RD」之前 | 硬依赖乱序，执行必然失败 | 开通 RD → 资源夹 → 核心账号 → 财务托管 → 云 SSO → 审计投递 → 护栏 →（可选）CEN/DMZ →（可选）ACK |
