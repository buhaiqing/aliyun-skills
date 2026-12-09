# Prompts Guide — Alibaba Cloud ActionTrail (操作审计)

> **Purpose:** Ready-to-use prompt templates for common ActionTrail scenarios.
> Copy-paste a prompt (or adapt it) when interacting with an agent that has this skill.
> Every prompt below maps to real `aliyun actiontrail` operations (46 of 48 OpenAPI
> operations; the 2 SDK-only ones are marked **SDK**).

## How to Use

1. Pick the scenario, copy the template, fill `{{placeholders}}`.
2. Time values are ISO 8601 UTC: `{{start_time}}` = `2026-05-01T00:00:00Z`.
3. Destructive prompts (`DeleteTrail`, `StopLogging`, `DeleteDataEventSelector`,
   `DeleteDeliveryHistoryJob`) make the agent ask for explicit confirmation — expected.
4. If `aliyun actiontrail <Api> --help` rejects a flag, the API name/parameter is wrong;
   ask the agent to fix the command, not to retry it.

---

## 1. 事件查询（LookupEvents）

### 1.1 按时间窗口查事件

```markdown
请查询 {{start_time}} 到 {{end_time}} 之间的操作审计事件，
只返回前 {{max_results|50}} 条，按时间倒序，并汇总涉及的云服务和使用者。
```

**示例：**

```markdown
请查询 2026-05-01T00:00:00Z 到 2026-05-02T00:00:00Z 之间的操作审计事件，
只返回前 50 条，按时间倒序，并汇总涉及的云服务和使用者。
```

### 1.2 按服务 + 事件名定位

```markdown
查询服务 {{service_name}} 上执行过 {{event_name}} 的记录，时间范围
{{start_time}} ~ {{end_time}}，列出操作者、源 IP 和资源名。
```

**示例：**

```markdown
查询服务 Ecs 上执行过 DeleteInstances 的记录，时间范围
2026-05-01T00:00:00Z ~ 2026-05-02T00:00:00Z，列出操作者、源 IP 和资源名。
```

### 1.3 按调用者追行为

```markdown
查询用户 {{user_name}} 在 {{start_time}} ~ {{end_time}} 的全部写操作，
按服务分组统计次数，并标出敏感操作。
```

### 1.4 控制台登录与会话

```markdown
列出最近 {{hours|24}} 小时的控制台登录事件（EventType=ConsoleSignin），
标出来源 IP、登录结果和异常地区。
```

### 1.5 只读 / 读写过滤

```markdown
查询 {{service_name}} 在最近 {{days|7}} 天内的事件，只看 ReadWriteType=Write，
按事件名聚合，给出 Top 10。
```

### 1.6 按资源名回溯生命周期

```markdown
资源 {{resource_name}} 经历过哪些操作？时间范围 {{start_time}} ~ {{end_time}}，
按时间顺序列出创建、修改、删除与授权类事件。
```

> 过滤参数只能通过 `--LookupAttribute.n.Key/Value` 传入（1–2 组）；没有
> `--EventName` / `--ServiceName` 这类独立 flag。

---

## 2. AccessKey 审计

### 2.1 AK 最后一次使用

```markdown
AccessKey {{ak_id}} 最近一次被使用是什么时候、来自哪个服务、哪个 IP？
如果没有使用记录，请明确说明。
```

### 2.2 AK 的完整操作画像

```markdown
审计 AccessKey {{ak_id}}：
1）最近使用的服务列表；
2）在 {{service_name}} 上最近 {{page_size|50}} 条事件；
3）使用过的源 IP；
4）访问过的资源。
按可疑程度排序，并给出处置建议。
```

### 2.3 疑似泄露 AK 的应急排查

```markdown
怀疑 AccessKey {{ak_id}} 已泄露。请拉取该 AK 的服务、IP、事件和资源四类信息，
找出非办公网 IP、非预期服务和删除/授权类操作，输出时间线。
```

> `GetAccessKeyLastUsed*` 的参数是 `--AccessKey`；`Events` / `Ips` / `Resources`
> 必须同时给 `--ServiceName`。

---

## 3. Insight 事件排查

### 3.1 单类 Insight

```markdown
查询 {{insight_type}} 类型的 Insight 事件，时间范围 {{start_time}} ~ {{end_time}}，
列出事件摘要和涉及的资源。
```

**示例：**

```markdown
查询 IpInsight 类型的 Insight 事件，时间范围 2026-05-01T00:00:00Z ~ 2026-05-15T00:00:00Z，
列出事件摘要和涉及的资源。
```

### 3.2 洞察类型总览

```markdown
列出当前账号已启用的 Insight 类型及各自状态；未启用的类型按风险高低排序，
说明建议启用哪些以及原因。
```

### 3.3 错误率突增

```markdown
ApiErrorRateInsight 最近是否触发？给出触发时间段、涉及的 API 和调用者，
并对比前一周同期。
```

### 3.4 审计被绕过 / 篡改

```markdown
检查 TrailConcealmentInsight 与 PolicyChangeInsight：最近 {{days|7}} 天是否有
Trail 被停止、删除或权限被修改的事件？输出时间线并标出操作者。
```

> Insight 查询用 `--LookupAttribute.1.Key InsightType --LookupAttribute.1.Value <type>`；
> 时间跨度 ≤ 93 天（服务端错误文本可能仍写 30），起始时间需在 90 天内。

---

## 4. Trail 生命周期管理

### 4.1 创建投递到 OSS 的 Trail

```markdown
创建一条名为 {{trail_name}} 的 Trail，投递到 OSS Bucket {{bucket}}，
前缀 {{key_prefix|audit-logs}}，记录读写事件，并立即启用。
创建前先确认同名 Trail 不存在，创建后校验状态为 Enable。
```

**示例：**

```markdown
创建一条名为 prod-audit-trail 的 Trail，投递到 OSS Bucket my-audit-bucket，
前缀 audit-logs，记录读写事件，并立即启用。
创建前先确认同名 Trail 不存在，创建后校验状态为 Enable。
```

### 4.2 投递到 SLS

```markdown
创建名为 {{trail_name}} 的 Trail，事件投递到 SLS Project ARN
{{sls_project_arn}}，只记录写事件；如果 SLS 授权不足，请明确指出缺哪个授权，
不要静默重试。
```

### 4.3 修改与重新启用

```markdown
把 Trail {{trail_name}} 的投递目标改为 {{new_bucket}}，保持日志前缀不变；
若该 Trail 处于禁用状态，修改后重新启用并确认 IsLogging=true。
```

### 4.4 巡检所有 Trail

```markdown
列出账号下所有 Trail，输出表格：名称、状态、投递目标（OSS/SLS）、最近一次投递时间。
标出未启用、无投递目标、最近 24 小时投递失败的条目。
```

### 4.5 停用 / 删除（需确认）

```markdown
我要停用 Trail {{trail_name}}。请先说明停用的审计影响，等我明确确认后再执行，
执行后复查状态。
```

---

## 5. 投递与历史回补

### 5.1 投递状态诊断

```markdown
Trail {{trail_name}} 最近是否投递正常？请给出最新投递时间、最近的投递错误、
OSS/SLS 目标状态，并说明错误对应哪一步配置。
```

### 5.2 历史事件回补

```markdown
为 Trail {{trail_name}} 创建历史投递任务，把过去 {{days|90}} 天的事件补投到它的
投递目标；创建后列出任务并等待完成，最后报告成功或失败原因。
```

### 5.3 清理历史任务

```markdown
列出所有历史投递任务及其状态，找出失败的 JobId，说明失败原因；
删除任务前先向我确认。
```

---

## 6. 数据事件采集

### 6.1 为 OSS 开启数据事件

```markdown
为 Trail {{trail_name}} 配置数据事件采集：服务 Oss，读写类型 All，
事件包含 GetObject、PutObject、DeleteObject，最多 20 条规则。
配置完成后读回校验。
```

### 6.2 校验现有选择器

```markdown
列出账号下所有数据事件选择器配置，按 Trail 归组，标出服务、读写类型和事件名；
说明哪条 Trail 还没有配置选择器。
```

### 6.3 收紧高危事件

```markdown
把 {{trail_name}} 的数据事件采集从 All 收窄为只采集写操作和删除类事件，
保持其余规则不变，变更前后各输出一次配置差异。
```

> `ListDataEventSelectors` 不支持按 Trail 过滤，需要客户端按 `TrailName` 归组。

---

## 7. 多账号与组织 Trail

### 7.1 组织级 Trail 评估

```markdown
评估当前账号能否创建组织 Trail：检查现有 Trail、账号类型与配额限制，
说明创建后对成员账号的影响，再给出操作步骤（先不执行创建）。
```

### 7.2 成员账号审计汇总

```markdown
汇总本账号可查询到的组织 Trail 状态与投递情况；对成员账号缺失投递的情况，
给出排查清单。
```

---

## 8. 合规与安全基线

### 8.1 审计基线检查

```markdown
对 ActionTrail 做一次合规基线检查：
1）是否存在启用中的 Trail；
2）是否覆盖所有区域；
3）投递目标是否配置了长期保留；
4）是否启用了关键 Insight 类型；
5）最近 7 天是否有 Trail 变更事件。
输出通过/不通过清单和改进建议。
```

### 8.2 权限变更审计

```markdown
巡检最近 {{days|7}} 天的 RAM 权限变更（策略、角色、用户、AK），
按操作者聚合，标出高危变更（授权 AdministratorAccess、创建 AK、修改信任策略）。
```

### 8.3 Root 账号行为

```markdown
查询最近 {{days|30}} 天 Root 账号的操作记录，说明每条的用途；
若存在非预期的 Root 操作，给出收敛建议。
```

### 8.4 审计覆盖缺口

```markdown
基于当前 Trail 配置，指出哪些区域、哪些事件类型（管理事件/数据事件/Insight）
没有被采集，并给出补齐方案与成本影响。
```

---

## 9. 故障排查

### 9.1 事件查不到

```markdown
我在 LookupEvents 里查不到 {{start_time}} ~ {{end_time}} 的 {{service_name}} 事件。
请按顺序排查：时间窗口是否在 90 天保留期内、过滤键是否合法、该区域是否有 Trail
在投递、事件是否属于数据事件、是否被 RAM 权限限制。给出每步的验证命令。
```

### 9.2 投递失败

```markdown
Trail {{trail_name}} 投递失败，报错为 {{error_code}}。
请解释错误含义、判断是 OSS 权限、SLS 授权还是服务角色问题，
给出最小修复动作，不要直接改配置。
```

### 9.3 限流

```markdown
调用 LookupEvents 被限流（Throttling）。请说明该接口的 QPS 限制，
给出退避与降低查询频率的方案，并检查是否可以用更窄的时间窗口替代。
```

### 9.4 CLI 参数报错

```markdown
执行 `{{command}}` 报 `'--X' is not a valid parameter or flag`（exit 2）。
请对照 `aliyun actiontrail <Api> --help` 找出正确的参数名并给出修正后的命令，
不要重复执行原命令。
```

---

## 10. 巡检与报表

### 10.1 日常审计巡检

```markdown
执行 ActionTrail 日常巡检并输出报告：
Trail 状态、最近 24 小时投递结果、事件量趋势、Insight 触发情况、
高危操作 Top 10、异常登录来源。报告用表格，最后给出 3 条优先处置建议。
```

### 10.2 事件量统计

```markdown
统计 {{start_date}} ~ {{end_date}} 每天的事件量和告警量，输出趋势对比，
指出突增日期及其可能原因（结合当日高危事件）。
```

### 10.3 治理评分

```markdown
拉取 ActionTrail 治理指标，解释每项指标的含义与当前得分，
指出拉低总分的项，并给出可执行的改进步骤。
```

### 10.4 定期巡检建议

```markdown
为我设计一个每周执行的 ActionTrail 巡检清单：检查项、判定标准、
对应命令、异常时的处置动作。按优先级排序，控制在 10 项以内。
```

---

## 11. 高级查询（SQL）

### 11.1 用 SQL 做聚合分析

```markdown
用高级查询执行 SQL：统计最近 7 天各服务的写操作次数并排序。
先列出可用场景与模板，再保存查询历史。
```

### 11.2 复杂条件检索

```markdown
用高级查询找出最近 7 天内“同一 IP 在 1 小时内操作超过 100 次”的记录，
输出 IP、次数和涉及的服务。
```

> 高级查询操作：`DescribeScenes` → `DescribeSearchTemplates` →
> `CreateAdvancedQueryTemplate` / `CreateAdvancedQueryHistory` →
> `DescribeAdvancedQueryHistory`；SQL 执行详见
> [`advanced-query-sdk.md`](advanced-query-sdk.md)。

---

## 12. 跨 Skill 协同

### 12.1 资源被删追责

```markdown
{{resource_id}} 被删除了。请通过 ActionTrail 找到删除时间和操作者，
再联动 {{product}} skill 确认资源当前状态和可恢复性。
```

**示例：**

```markdown
i-bp1xxxxxxxx 被删除了。请通过 ActionTrail 找到删除时间和操作者，
再联动 ecs skill 确认资源当前状态和可恢复性。
```

### 12.2 配置变更追溯

```markdown
{{product}} 的 {{resource_id}} 配置被改过。请查 ActionTrail 中该资源的变更事件，
列出改动时间、操作者、改动前后差异；如涉及权限变更，联动 ram skill 复核。
```

### 12.3 安全事件串联

```markdown
安全中心报告了一条告警：{{alert_summary}}。请用 ActionTrail 找到对应时间窗口的
可疑操作，关联源 IP 与 AK，输出攻击链时间线。
```

---

## 13. 成本与容量

### 13.1 投递成本评估

```markdown
评估当前 Trail 的投递成本：OSS 存储、SLS 存储与索引、数据事件量。
给出降低成本的 3 个选项及各自对审计完整性的影响。
```

### 13.2 保留策略

```markdown
设计事件保留策略：默认 90 天在线查询 + OSS 长期归档，
给出生命周期规则建议和合规依据，说明哪些事件必须长期保留。
```

---

## 14. 自愈与自动化

### 14.1 重新启用被停用的 Trail

```markdown
检查所有 Trail，若发现状态为 Disable 且属于预期应开启的 Trail，
列出清单并说明影响；我确认后再逐个启用，并在启用后校验状态。
```

### 14.2 补齐 Insight 覆盖

```markdown
对比已启用的 Insight 类型与推荐基线，列出缺失项；
说明每项的作用与误报风险，我确认后再启用。
```

### 14.3 自动生成处置工单

```markdown
把本次巡检发现的高危项整理成工单草稿：标题、影响范围、证据（事件 ID/时间）、
建议动作、负责人待填。不要直接创建工单。
```

---

## 能力边界（避免无效提示）

| 提示内容 | 实际支持情况 |
|---|---|
| “查 Trail 数量” | `DescribeUserTrailCount` **SDK-only**；CLI 用 `DescribeTrails \| jq '.TrailList \| length'` |
| “看投递成功率指标” | `DescribeTrailDeliveryMetricData` **SDK-only**；CLI 用 `GetTrailStatus` + 事件量统计替代 |
| “按 RegionId 查 Trail” | ActionTrail API 无 `--RegionId` 参数；`--region` 只是全局端点开关 |
| “用 --EventName 过滤事件” | 无此 flag；用 `--LookupAttribute.1.Key EventName` |
| “一次查 90 天 Insight” | `LookupInsightEvents` 文档跨度上限 93 天（起始 90 天），可整段查询；错误文本仍可能提示 30 天 |
| “删除 Trail 不用确认” | 破坏性操作必须显式确认，agent 会拒绝静默执行 |
