# 用户自然语言示例

> 给用户看的用法示例：用户像人一样说话，Agent 负责翻译成命令。
> GCL 引擎内部模板在 `prompt-templates.md`，两者不混用。

## 1. 命中模式对照表

| 示例原话 | 命中模式 | 首步动作 | 期望产出 |
|----------|----------|----------|----------|
| 我们准备上 Landing Zone 了，标准版和带云企业网络那个到底差在哪？ | M1 资格与蓝图 | 读 `GetResourceDirectory` 看 RD 是否已启用，再查治理服务状态 | 蓝图对照表（5 个蓝图 × 13 个搭建项）+ 已具备 / 缺口清单 |
| 我们现在到底能不能搭 LZ？有什么前提条件没满足？ | M1 资格与蓝图 | 查 `aliyun governance get-governance-service-status --biz-region-id <region>` 与 RD 状态 | 资格判定表：RD 状态、治理服务状态、管理账号权限三项结论 |
| 帮我规划一下资源夹和核心账号怎么分比较合理？ | M2 骨架编排 | 读 `aliyun resourcemanager ListFoldersForParent` 看现有资源夹 | Core / Applications 资源夹树 + 财务 / 日志 / 安全 / 共享服务四类核心账号的职责与归属 |
| 刚把 LZ 搭完，怎么确认一下是不是搭对了？ | M2 骨架编排（验收） | 读 `aliyun resourcemanager ListAccounts` 比对成员与角色 | 基线断言结果（pass / fail / skip 三态），不通过项列出缺什么 |
| 按我们公司的账号基线，一次给我开 20 个业务账号 | M3 账号工厂 | 读 `aliyun governance list-account-factory-baseline-items` 看可套用项 | 开号清单（名称 / 资源夹 / 结算方式 / 套用基线），并回报 `ListEnrolledAccounts` 里每个账号的 Status |
| 新开的账号怎么自动带上标签和那些管控项？ | M3 账号工厂（账号基线） | 读 `aliyun governance list-account-factory-baselines` 看已有基线 | 账号基线定义与继承关系说明；没有基线时给出建基线的命令与必填项 |
| 把防护规则全部给我打开吧 | M4 护栏与审计 | 读 `证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators（见 cli-usage §4.6）` 找作用域账号组 | 116 条规则的分档启用清单（必选 7 / 推荐 13 / 可选 96），并声明必选 7 条不可关闭 |
| 审计日志我不想散在各个账号里，全收到日志账号去 | M4 护栏与审计 | 读 `aliyun actiontrail DescribeTrails` 查是否已有 `landingzone-enterprise` | 多账号跟踪 `landingzone-enterprise` + 配置审计账号组 `enterprise` + 投递目的地与保留策略 |
| 现在每个账号都要单独登录太麻烦了，能不能统一一套登录 | M4 护栏与审计（身份） | 读 `aliyun cloudsso ListDirectories` 查目录 | 云 SSO 目录 + 9 个内置访问配置到角色的映射表 + 目录登录超时取值建议 |
| 我们公司现在的治理成熟度能打多少分？ | M5 成熟度检测 | 触发 `aliyun governance run-evaluation` 后按 30s / 60s / 120s 退避轮询 `ListEvaluationResults` | 五支柱分数（安全 / 稳定 / 成本 / 效率 / 性能）+ 不合规资源清单，标明是云治理还是 AI 治理 |
| 给我出一份治理成熟度报告，我要交给审计 | M5 成熟度检测 | 先取 `ListEvaluationMetadata` 与 `ListEvaluationScoreHistory` 确认结果已生成 | 报告下载链接（PDF 或 Excel）+ 报告覆盖的检测套件与时间点 |
| 这个 LZ 上线半年了，帮我看看有没有跑偏 | M5 成熟度检测（漂移巡检） | 跑全量基线断言（`ListAccounts` / `ListAggregators` / `ListEvaluationMetricDetails`） | 漂移项清单（偏离项、当前值、期望值、建议动作）+ pass / fail / skip 统计 |
| 顺便把这台 ECS 的规格改成 8 核 32G | SHOULD NOT → 委托 `alicloud-ecs-ops` | 说明本 skill 只做 LZ 编排，交接给 ECS skill 执行 | 委托结论 + 需要转交的参数（实例 ID、目标规格）；不在本 skill 内执行 |
| 把上个月各账号的账单明细导出来做个分摊表 | SHOULD NOT → 委托 `alicloud-billing-ops` | 说明账单与成本分摊不属 LZ 编排范围 | 委托结论 + 转交线索（时间范围、账号范围）；不在本 skill 内执行 |

## 2. 同一诉求的多种说法

| 用户可能说 | 归一化到 | 区别 |
|------------|----------|------|
| 「多账号架构怎么规划」 | M1 → M2 | 先出蓝图对照，再出资源夹与核心账号规划 |
| 「合规护栏」 / 「配置审计规则」 / 「116 条规则」 | M4 | 同一个护栏主题的不同叫法 |
| 「统一登录」 / 「云 SSO」 / 「访问配置」 | M4（身份） | 身份侧，统一按 9 个内置访问配置映射 |
| 「合规报告」 / 「治理评分」 / 「成熟度」 | M5 | 先问清 `{{user.eval_kind}}` 是云治理还是 AI 治理 |
| 「账号基线」 / 「开号模板」 / 「guest account vending」 | M3 | 账号工厂侧 |

## 3. 写法要点

| 要点 | 做法 |
|------|------|
| 示例写成人话 | 表格里的「示例原话」是用户会说的原话，不是命令 |
| 模式可识别 | 同一意图的不同说法归到同一模式，靠首步动作区分阶段 |
| 期望产出可核对 | 每条都指向一个可判定的产出（表格 / 清单 / 链接 / 三态统计） |
| 边界写清 | SHOULD NOT 行明确委托目标 skill，不在本 skill 内执行 |
| 破坏性请求 | 用户要求关必选规则或删基线时，先按 Safety 拒绝并说明原因，不进入命令序列 |
