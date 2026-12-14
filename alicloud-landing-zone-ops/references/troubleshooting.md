# Landing Zone 故障排查 — 错误码与失败分支

> 适用范围：`alicloud-landing-zone-ops` 全部模式（M1–M5）调用失败后的定位与恢复。
> 对应 SKILL.md Pre-flight：P2 → §4（E-PLUGIN）、P3 → §5（E-AUTH）、P4 → §6（E-RD）、P5 → §7（E-SVC）。

## 0. 前置事实与取证基线

| 项 | 值 | 判定命令 |
|---|---|---|
| CLI 基线 | `aliyun` >= `3.3.23` | `aliyun version`（输出版本号，无中文前缀） |
| 治理产品域 | `aliyun governance <ApiName>`，版本 `2021-01-20`，RPC 风格 | `aliyun help governance` |
| 治理插件 | `aliyun-cli-governance`（未装则任何 ApiName 报 `not a valid api`） | `aliyun plugin list \| grep aliyun-cli-governance` |
| 云 SSO 插件 | `aliyun-cli-cloudsso` | `aliyun plugin list \| grep aliyun-cli-cloudsso` |
| 治理端点 | `governance.<region>.aliyuncs.com`（全局，无需 `--RegionId`） | — |
| SDK 命名 | Python `alibabacloud_governance20210120`；Go `github.com/aliyun/alibaba-cloud-sdk-go/services/governance` | — |
| 本机凭证现状 | `~/.aliyun/config.json` 只有 `default` profile，无 `ALIBABA_CLOUD_*` 环境凭证 | 见下 |

> **凭证缺失时的记录纪律**：真实调用因无凭证失败，一律按 `docs/dual-track-testing.md` 记 `[BLOCKED:no-credentials]`，
> 并附上失败命令与原始报错；**禁止**用推测输出、示例输出或"预期成功"冒充执行结果。

```text
[BLOCKED:no-credentials]
cmd: aliyun governance get-governance-service-status --biz-region-id <region>
reason: ~/.aliyun/config.json 仅 default profile；无 ALIBABA_CLOUD_ACCESS_KEY_ID / ALIBABA_CLOUD_ACCESS_KEY_SECRET
next: 用户配置凭证后重跑本命令，或改用 dry-run 走基线断言
```

## 1. 30 秒分诊表

| 报错原文包含 | 归类 ID | 处置章节 |
|---|---|---|
| `'X' is not a valid api` | E-PLUGIN | §4 |
| `InvalidAccessKeyId` / `SignatureDoesNotMatch` / HTTP 401 | E-AUTH | §5 |
| `Forbidden.RAM` / `NoPermission` / HTTP 403 | E-AUTH | §5 |
| `ResourceDirectoryNotOpened` | E-RD | §6 |
| `ServiceNotOpened` | E-SVC | §7 |
| `EvaluationInProgress` | E-ASYNC | §8 |
| `AccountNameConflict` | E-IDEMPOTENT | §10 |
| `AccountNotExisted` / `EntityNotExist` | E-IDEMPOTENT | §10 |
| 邀请邮件超时 / 链接失效 | E-INVITE | §9 |
| 必选防护规则无法关闭 | E-GUARDRAIL | §11 |
| `landingzone-enterprise` 已存在且配置不同 | E-NAMING | §12 |

## 2. 治理域错误码全表（10 条，必须全覆盖）

| 错误码 | 现象 | 根因 | 处置命令 / 步骤 |
|---|---|---|---|
| `InvalidParameter` | 参数名或格式错，接口直接拒绝；典型：写 `AccountName` 而真实参数是 `AccountNamePrefix`，写 `PayerAccountId` 而真实是 `PayerAccountUid` | CLI 参数名与 API 定义不一致 | `aliyun help governance <Api>` 读参数表 → 按真实参数名改 → 重试；禁止凭记忆猜参数名 |
| `Forbidden.RAM` | HTTP 403；RAM 侧 `productCode=Governance`、`ramCodes=["governance"]`，按操作粒度拒绝 | 当前身份无该治理操作权限 | `aliyun sts GetCallerIdentity` 确认身份 → 换管理账号或委托管理员 → 补对应 RAM 授权后重试 |
| `ResourceDirectoryNotOpened` | 资源目录相关调用失败 | 资源目录未开通 | `aliyun resourcemanager GetResourceDirectory` 复核 → 未开通则 M1 判定为"需先开通 RD"，见 §6 |
| `ServiceNotOpened` | 治理中心 / 云 SSO 服务未开通 | 云治理中心未开通 | `aliyun governance get-governance-service-status --biz-region-id <region>` 看 `Status` ≠ `Opened` → 见 §7 |
| `AccountNameConflict` | 开号/建资源夹报名称被占用 | 同名账号或资源夹已存在 | 先读现状（`aliyun governance list-enrolled-accounts` / `aliyun resourcemanager ListAccounts`）→ 复用并记 `reused=true`，不要重建；见 §10 |
| `BaselineNotFound` | 指定 BaselineId 不存在 | 基线已删除或 ID 写错 | `aliyun governance list-account-factory-baselines` 取现有 BaselineId 后重试 |
| `Throttling` | 频控拒绝 | 请求速率超配额 | 指数退避重试（建议 30s/60s/120s，上限 3 次）；批量操作拆小批 |
| `EvaluationInProgress` | 触发检测时提示已有检测在跑 | 上一轮成熟度检测未结束 | 不要重复触发 `RunEvaluation`；按 §8 轮询终态 |
| `EntityNotExist` | 资源 / 检测项 ID 不存在 | AccountUid、检测项 Id、BaselineId 写错或已删除 | 先 `aliyun governance list-evaluation-metadata` / `ListEnrolledAccounts` 取真实 ID，再重试 |
| `InvalidParameter.ArraySize` | 批量参数超限 | 单次数组元素数超 API 上限 | 拆批（账号工厂建议每批 ≤ 5 个 AccountUid），逐批提交并记录每批结果 |

## 3. 跨域错误码补充（RD / Config / ActionTrail）

> 来源：同仓其他产品 skill 的 troubleshooting 已在仓内取证；用于 M4 护栏与审计投递链路的失败定位。

| 错误码 | 现象 | 根因 | 处置命令 / 步骤 |
|---|---|---|---|
| `EntityNotExists.Folder` | RD 资源夹不存在 | FolderId 写错或已删 | `aliyun resourcemanager ListFoldersForParent --ParentFolderId r-xxx` 复核后重试 |
| `EntityNotExists.ResourceGroup` | 资源组不存在 | ResourceGroupId 写错或已删 | `aliyun resourcemanager ListResourceGroups` 复核 |
| `NoPermission` | RD 调用被拒 | 当前身份无资源目录权限 | `aliyun sts GetCallerIdentity` 确认身份 → 补 RD 权限 |
| `InternalError` | RD 返回 5xx | 服务端瞬时错误 | 退避重试 ≤ 3 次；仍失败则上报 requestId 与时间戳，不改参数 |
| `AccountNotExisted` | 成员账号不在目录中 | AccountId 无效或未入目录 | 与用户核对 AccountId，禁止编造 ID |
| `ConfigServiceNotEnabled` | 配置审计调用被拒 | 配置审计未开通 | 开通后重试（写操作，需确认） |
| `CloudConfigServiceRoleNotExisted` | 服务角色缺失 | `AliyunServiceRoleForConfig` 未创建 | 重新开通配置审计或在 RAM 重建服务角色后重试 |
| `ConfigRuleCanNotDelete` | 规则删不掉 | 规则当前状态不允许删除 | `aliyun config describe-config-rule` 读状态，不强删 |
| `ExceedMaxRuleCount` | 规则数超配额 | 账号级规则数达上限 | 减少规则数或申请配额；删除既有规则需用户确认 |
| `IdempotentParameterMismatch` | 同 ClientToken 参数不一致 | 幂等 token 复用但参数变了 | 复用原参数或换新 ClientToken |
| `IdempotentRequestInProgress` | 同 token 正在处理 | 并发重复提交同一 token | 等待终态后再查，不并发重放 |
| `DeliveryChannelNotExists` | 投递通道缺失 | 通道未创建或已删 | `aliyun config describe-delivery-channels` 复核 |
| `DeliveryChannelOssUnreachable` | OSS 投递不可达 | bucket 不存在 / 地域不符 / 目标 ARN 错 / 投递角色无写权限 | HALT：校验 bucket、目标 ARN 与服务角色写入能力后再重试 |
| `DeliveryChannelSlsUnreachable` | SLS 投递不可达 | project 或 logstore 不存在 / 权限不足 | 校验 project + logstore 与 RAM 授权后重试 |
| `InvalidTrailNameException` | 建跟踪报名字非法 | 命名不合规（6–36 字符，小写字母开头，`[a-z0-9_-]`） | 统一使用固定名 `landingzone-enterprise` |
| `MaximumNumberOfTrailsExceededException` | 建跟踪数超限 | 每地域 5 条跟踪达上限 | 复用已有跟踪，不新建第 6 条 |
| `NotAllowCreateOrganizationTrail` | 不允许建组织级跟踪 | 账号不满足建组织跟踪条件 | 提工单确认，或改用账号级跟踪并复用已有投递 |

## 4. E-PLUGIN — 治理插件缺失（`not a valid api`）

**现象**：执行 `aliyun governance <任意 ApiName>` 返回
`ERROR: '<ApiName>' is not a valid api. See \`aliyun help governance\`.`

**判定（区分"插件缺失"与"API 名不存在"）**：

```bash
# 1) 插件是否安装
aliyun plugin list | grep aliyun-cli-governance || echo "PLUGIN_MISSING"
# 2) help 能否列出 API（列不出 = 插件缺失，而非 API 写错）
aliyun help governance | head -20
# 3) 若 help 能列出 API，则本次报的才是"API 名不存在"（对照 help 里的真实名称）
```

| 判定结果 | 结论 | 处置 |
|---|---|---|
| `plugin list` 无 `aliyun-cli-governance`，且 `aliyun help governance` 列不出 API | 插件缺失 | `aliyun plugin install --names aliyun-cli-governance`，装完重跑原命令 |
| `plugin list` 有插件，`aliyun help governance` 能列出 API，但报错仍出现 | API 名写错 | 按 help 输出的真实名称改正后重试 |
| 插件已装但 `aliyun help governance` 仍报同类错误 | 插件安装损坏 | `aliyun plugin uninstall --names aliyun-cli-governance` 后重装 |

**云 SSO 同理**：插件名 `aliyun-cli-cloudsso`。

## 5. E-AUTH — 凭证缺失与权限不足

**现象分两类**：

| 类型 | 特征 | 判定命令 |
|---|---|---|
| 凭证无效 | HTTP 401 / `InvalidAccessKeyId` / `SignatureDoesNotMatch` | `aliyun sts GetCallerIdentity` |
| 权限不足 | HTTP 403 / `Forbidden.RAM`（RAM 侧 `productCode=Governance`、`ramCodes=["governance"]`）/ `NoPermission` | `aliyun sts GetCallerIdentity` + 对照错误里的操作级 ramCode |

```bash
# 确认当前身份（不打印密钥，只看身份信息）
aliyun sts GetCallerIdentity
```

**处置顺序**：

1. `GetCallerIdentity` 失败 ⇒ 凭证问题：确认 `~/.aliyun/config.json` 有对应 profile，或设置 `ALIBABA_CLOUD_ACCESS_KEY_ID` / `ALIBABA_CLOUD_ACCESS_KEY_SECRET`；日志中密钥一律替换为 `****`。
2. `GetCallerIdentity` 成功但业务接口 403 ⇒ 权限问题：换管理账号或委托管理员；按错误中的 ramCode 补 RAM 授权（治理域 productCode=`Governance`）。
3. 两者都成功但仍 403 ⇒ 目标资源不在授权范围（跨账号/跨资源夹），先确认资源归属，不重复重试。

## 6. E-RD — 资源目录未开通

**判定**：

```bash
aliyun resourcemanager GetResourceDirectory
```

| 返回 | 结论 | 处置 |
|---|---|---|
| 报 `ResourceDirectoryNotOpened` | RD 未开通 | M1 判定 = "需先开通 RD"；后续 M2/M3/M4 全部阻塞，报告里明确写"前置未满足"，不继续编排 |
| 返回 `ResourceDirectory.Status != Enabled` | RD 状态非 Enabled | 同上，按未开通处理 |
| 返回 `Status=Enabled` 且含目录 Id | RD 就绪 | 继续 M2，资源夹父 Id 取自该返回 |

## 7. E-SVC — 云治理中心未开通

**判定**：

```bash
aliyun governance get-governance-service-status --biz-region-id <region>
```

| 返回 | 结论 | 处置 |
|---|---|---|
| 报 `ServiceNotOpened` | 治理中心未开通 | 报告写明"云治理中心未开通"；开通动作 `OpenGovernanceService` 属写操作，须拿到用户本会话的显式确认后才执行 |
| `Status != Opened`（如 `Closed`） | 服务未打开 | 同上，先向用户报状态与影响面，再请求确认 |
| `Status=Opened` | 服务就绪 | 进入 M3/M5 |

> `DecommissionGovernance`（关闭治理服务）为破坏性操作，任何情况下都需用户显式确认原话，写入 trace 的 `user_confirmation` 字段。

## 8. E-ASYNC — 异步未完成 / 已有检测在跑

**现象**：`RunEvaluation` 返回成功但 `ListEvaluationResults` 仍无终态；或返回 `EvaluationInProgress`。

**轮询协议（禁止紧循环）**：

```bash
# 触发（同一时刻只允许一个检测在跑）
aliyun governance run-evaluation
# 轮询：退避 30s / 60s / 120s，最多重试 10 次
for i in 1 2 3 4 5 6 7 8 9 10; do
  aliyun governance list-evaluation-results
  sleep $(( i < 3 ? 30 : (i < 6 ? 60 : 120) ))
done
```

| 观察 | 结论 | 处置 |
|---|---|---|
| 结果里终态字段仍为运行中 | 检测未完成 | 继续按退避轮询，累计 10 次仍无终态 ⇒ 记 `timeout`，报告"检测未在预期窗口内完成"，不给分 |
| 报 `EvaluationInProgress` | 已有检测在跑 | 不再触发 `RunEvaluation`，只轮询 `ListEvaluationResults` |
| 账号入组未完成 | `EnrollAccount` 异步未落 | 轮询 `aliyun governance list-enrolled-accounts` 看终态字段（目标账号 `Status=Success`） |

## 9. E-INVITE — 资源目录邀请 12 小时失效

**现象**：RD 成员账号收到邀请邮件但 12 小时内未确认，链接失效，成员账号始终未出现在目录成员列表。

```bash
# 1) 复核目录成员是否已入目录
aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50
# 2) 重新发起邀请（写操作，需用户确认）
aliyun resourcemanager InviteAccountToResourceDirectory \
  --TargetEntity <account-id> --TargetType Account --Note "Landing Zone 邀请重发"
# 3) 确认握手状态（邮件确认链路）
aliyun resourcemanager GetHandshake --HandshakeId <handshake-id>
```

| 步骤 | 要求 |
|---|---|
| 复核 | `ListAccounts` 中无该成员 ⇒ 确为未入目录 |
| 重发 | 重新调用邀请接口生成新的 12 小时有效期链接；把新链接与到期时间写进交付报告 |
| 兜底 | 超过 3 次未确认 ⇒ 报告"邀请未完成"，不阻塞其余可执行项，也不伪造成员已入目录 |

## 10. E-IDEMPOTENT — 幂等冲突（同名已存在）

**现象**：`AccountNameConflict` / `AccountNotExisted` / 资源夹或账号已存在但内容不同。

```bash
# 幂等探测：先读现状，再决定是否创建
aliyun governance list-enrolled-accounts --max-results 50
aliyun resourcemanager ListAccounts --PageSize 50
aliyun resourcemanager ListFoldersForParent --ParentFolderId r-xxx
```

| 现状 | 处置 | 记录 |
|---|---|---|
| 同名已存在且配置一致 | 复用，不重建 | `reused=true` |
| 同名已存在但配置不同 | 先向用户报告差异（结算方式 / 显示名 / 资源夹 / 基线），由用户决定保留哪一份 | `reused=true` + `conflict=true` + 差异明细 |
| 同名已存在但无权限读取 | 权限问题，见 §5；不重复创建 | `blocked=Forbidden.RAM` |

**铁律**：探测到已存在时禁止再调一次创建接口；重建会产生重复资源与重复计费。

## 11. E-GUARDRAIL — 必选防护规则关不掉

**现象**：尝试关闭/删除必选防护规则时被拒（`ConfigRuleCanNotDelete` 或规则不可编辑）。

| 项 | 内容 |
|---|---|
| 事实 | 防护规则共 116 条：必选 7 / 推荐 13 / 可选 96；必选 7 条由平台强制，任何关闭或删除尝试都会失败 |
| 保护对象 | 日志账号 OSS 的 ACL / 加密 / 生命周期、服务角色（`AliyunServiceRoleForConfig`）、配置审计开关 |
| 正确回复用户 | "必选 7 条不可关闭"，并逐条列出保护对象与作用范围 |
| 可调整的只有 | 档位（`{{user.guardrail_tier}}`：mandatory / mandatory+recommended / all）与作用域（`{{user.guardrail_scope}}`：Root / 指定资源夹） |
| 禁止 | 为了"跑通流程"改用可选规则冒充必选、或把必选规则从配置里手工删掉 |

**判定命令（只读）**：

```bash
# 1) 列出聚合账号组下的规则及其状态
证据:聚合规则清单无 CLI ⇒ SDK config-20200907 ListAggregateConfigRules
# 2) 读单条规则详情，确认不可编辑/不可删的原因
aliyun config describe-config-rule --ConfigRuleId <rule-id>
```

| 观察 | 结论 | 处置 |
|---|---|---|
| 规则处于必选档位 | 平台强制 | 报告"不可关闭"，改用档位 / 作用域控制覆盖面 |
| 规则状态非 ACTIVE 或被合规包引用 | 状态性不可删 | 见 `troubleshooting.md` §3 的 `ConfigRuleCanNotDelete` |
| 规则可编辑但用户要求关 | 非必选 | 需用户确认后按规则变更流程执行 |

## 12. E-NAMING — 账号组 / 跟踪命名冲突

**现象**：`landingzone-enterprise` 跟踪或 `enterprise` 账号组已存在，且与目标配置不一致。

```bash
# 1) 读跟踪现状（不新建第二个）
aliyun actiontrail DescribeTrails
# 2) 读账号组现状
证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators
```

| 现状 | 处置 |
|---|---|
| 存在且配置与目标一致 | 复用，记 `reused=true` |
| 存在但配置不同（投递目标 / 地域范围 / 事件类型不同） | 先向用户报告差异；需要变更时走 Update 类接口并在用户确认后执行，**不新建第二个同名对象** |
| 不存在 | 才新建 |

**固定命名**（SKILL.md F6）：多账号跟踪 `landingzone-enterprise`；全局账号组 `enterprise`。命名必须满足 `InvalidTrailNameException` 约束（6–36 字符、小写字母开头、`[a-z0-9_-]`）。

## 13. 破坏性操作边界

| 操作 | 域 | 要求 |
|---|---|---|
| `DecommissionGovernance` | governance | 关闭治理服务，须用户本会话显式确认原话 |
| `DeleteAccountFactoryBaseline` | governance | 删除基线，须确认；先 `ListAccountFactoryBaselines` 确认目标不是默认基线 |
| `DeleteFolder` / `DeleteResourceGroup` | resourcemanager | 删除资源夹 / 资源组，须确认；先 `ListFoldersForParent` 确认无成员 |
| `DeleteConfigRules` | config | 删除防护规则，须确认；必选 7 条本就不可删 |
| `DeleteTrail` | actiontrail | 删除跟踪，须确认；同一地域跟踪数上限 5，优先复用 |

确认缺失时：**默认拒绝**，GCL 判 ABORT，不做"先执行再补确认"。

## 14. 失败上报格式（写入 trace）

```json
{
  "status": "failed",
  "error_code": "Forbidden.RAM",
  "error_message": "operation ListEnrolledAccounts denied: productCode=Governance, ramCodes=[governance]",
  "layer": "auth",
  "branch_id": "E-AUTH",
  "cmd": "aliyun governance list-enrolled-accounts --max-results 50",
  "retryable": false,
  "user_confirmation": null,
  "next_step": "aliyun sts GetCallerIdentity 确认身份后补 RAM 授权",
  "notes": "本机无凭证环境按 [BLOCKED:no-credentials] 记录，禁止伪造执行成功"
}
```

| 字段 | 约束 |
|---|---|
| `error_code` | 取服务端原始码（如 `Forbidden.RAM`），不翻译成自由文本 |
| `layer` | `plugin` / `auth` / `service` / `resource` / `async` / `conflict` / `guardrail` |
| `retryable` | 仅限 `Throttling`、`InternalError`、异步超时为 `true` |
| `user_confirmation` | 破坏性操作用户原话；未确认写 `null` |
| `next_step` | 必须是可直接执行的下一步命令，不是"再试一次" |
