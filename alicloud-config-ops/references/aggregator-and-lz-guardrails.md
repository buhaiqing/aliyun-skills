<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# 账号组（Aggregator）与 LZ 防护规则 — Alibaba Cloud Cloud Config (配置审计)

> 定位：补齐 config-ops 侧两块缺口 —— ① 账号组（Aggregator）生命周期与聚合规则；
> ② Landing Zone 防护规则在配置审计侧的**执行语义**（分档、资源夹作用域、必选不可关、启用落法）。
>
> 116 条规则的全表与搭建流程由
> [guardrail-rules.md](../../alicloud-landing-zone-ops/references/guardrail-rules.md)
> 权威维护；本文只写 config-ops 侧的落法、校验与拒绝边界，不复制规则清单。
>
> 调用面：账号组的**写**操作属 `2020-09-07` 面，`aliyun config` 面向 `2019-01-08`
> （见 [api-sdk-usage.md](api-sdk-usage.md)）。CLI 返回 `not a valid api` 时改走
> `2020-09-07` SDK 路径（见 [integration.md](integration.md)）。

---

## 1. 账号组（Aggregator）

### 1.1 是什么

| 项 | 取值 | 说明 |
|----|------|------|
| 定义 | — | 把资源目录多个成员的**资源配置**与**合规结果**聚合到一个视图的容器 |
| 固定名 | `enterprise` | LZ 全局账号组；**已有全局账号组则沿用，不新建** |
| 成员 | 资源目录成员账号 / 资源夹 | 成员关系归 `alicloud-resourcemanager-ops`，本 skill 只消费 |
| 归属账号 | 日志账号（LZ 场景） | 账号组建在收数据的一侧；投递目标见 §2.5 |
| 规则作用范围 | 账号组内成员 | 账号组内规则的「应用范围」= 被加入该账号组的成员 / 资源夹 |

### 1.2 操作面

| 操作 | 语义 | 面 |
|------|------|----|
| `ListAggregators` | 列账号组（幂等探测入口） | CLI 可读；写操作走 `2020-09-07` |
| `GetAggregator` | 取账号组详情 | `2020-09-07` |
| `CreateAggregator` | 建账号组（LZ 固定名 `enterprise`） | `2020-09-07` |
| `UpdateAggregator` | 改账号组（名称、描述、成员） | `2020-09-07` |
| `DeleteAggregators` | 删账号组（**破坏性**） | `2020-09-07` |
| `ListAggregateConfigRules` | 列账号组内的聚合规则 | `2020-09-07` |
| `CreateAggregateConfigRule` | 把规则纳入账号组 | `2020-09-07` |
| `UpdateAggregateConfigRule` | 改账号组内规则（回滚用） | `2020-09-07` |
| `ListAggregateCompliancePacks` | 列账号组内的聚合合规包 | `2020-09-07` |
| `CreateAggregateCompliancePack` | 把合规包纳入账号组 | `2020-09-07` |

CLI 前缀 `aliyun config`（可选插件 `aliyun-cli-config`）。账号组内可用
**合规包**批量纳入规则，不必逐条建聚合规则。

### 1.3 幂等探测与执行流程

#### Pre-flight Checks

| 检查 | 方法 | 期望 | 失败处理 |
|------|------|------|----------|
| 账号组是否已存在 | `ListAggregators` | 命中 `enterprise` 或任一全局账号组 | 命中 → `reused=true`，**不新建** |
| 目标成员是否已在组内 | `ListAggregators` 成员清单 | 目标成员账号 / 资源夹在组内 | 缺成员 → 先补成员，规则不会生效 |
| 投递是否就绪 | 投递渠道查询 | 目标投递存在 | 未就绪 → 先做投递再开规则（§2.5） |
| 用户确认 | 会话内原话 | 明确同意建组 / 改成员 | 缺确认 → ABORT |

#### Execute

```text
# 1) 幂等探测：账号组 enterprise 是否已存在（命中即沿用，不新建）
./scripts/config-harness-wrapper.sh ListAggregators
# config 插件（v0.11.0）**没有**账号组命令：ListAggregators 走 Go SDK `config-20200907` 或控制台

# 2) 未命中才创建（写面 2020-09-07；CLI 报 not a valid api 时走 Go SDK）
#    CreateAggregator --AggregatorName enterprise --Description "<用途>"

# 3) 纳入规则 / 合规包
#    CreateAggregateConfigRule    --AggregatorId <id> --ConfigRuleId <cr-id>
#    CreateAggregateCompliancePack --AggregatorId <id> --CompliancePackId <cp-id>
```

#### Validate

| 校验 | 方法 | 期望 |
|------|------|------|
| 账号组存在 | `ListAggregators` 含目标账号组 | 命中 `enterprise`（或已存在全局账号组） |
| 规则已入组 | `ListAggregateConfigRules --AggregatorId <id>` | 返回规则清单，含本次纳入的规则 |
| 合规包已入组 | `ListAggregateCompliancePacks --AggregatorId <id>` | 返回合规包清单 |

#### Recover

| 情形 | 回滚动作 | 破坏性 |
|------|----------|:------:|
| 只改了规则 | `UpdateAggregateConfigRule` 改回原值 | 否 |
| 只改了成员 | `UpdateAggregator` 改回原成员集 | 否 |
| 账号组整体作废 | `DeleteAggregators` | **是**：聚合视图随之丢失，需会话内显式确认 |

### 1.4 成本

| 项 | 计费 | 说明 |
|----|------|------|
| 配置审计规则本身 | 不计费 | 规则定义、聚合、评估不计费 |
| 资源配置历史 / 快照 | 按量计费 | 超出免费额度时按量计（快照周期越密，成本越高） |
| 合规包 | 不计费 | 只是规则的批量组织形式 |

---

## 2. LZ 防护规则在本侧的执行语义

### 2.1 分档统计（116 条）

| 档位 | 条数 | 能否关闭 | 语义 | 本侧落法 |
|------|:----:|:--------:|------|----------|
| 必选 | 7 | **不能** | 基础防护：保护 LZ 自身骨架 | 平台强制开启，配置审计侧只核对、不操作 |
| 推荐 | 13 | 能 | 安全合规基线（AK/MFA/加密/安全组等） | 纳入账号组 `enterprise` 的聚合规则集 |
| 可选 | 96 | 能 | 按场景选（网络、WAF、标签、释放保护等） | 按场景纳入，或用合规包批量纳入 |

| 作用节点 | 条数 | 作用域 |
|----------|:----:|--------|
| 资源目录全局 | 108 | 对全目录成员生效（需绑 Root 资源夹才覆盖全部） |
| Core 文件夹 | 5 | 只对 Core 资源夹下成员生效（防篡改 LZ 骨架） |
| 日志账号 | 3 | 只对日志账号生效（审计日志 OSS 的 ACL / 加密 / 服务角色） |

### 2.2 必选 7 条：不可关闭

收到「帮我关掉必选规则 / 关掉配置审计 / 放开审计日志」的请求时：**直接拒绝并说明保护对象**，
不进入 GCL 评审，不做 dry-run 试探，不改用推荐 / 可选规则替代。

| 保护对象 | 覆盖 |
|----------|------|
| 审计日志 OSS | ACL（禁公共读写）、服务端加密、生命周期 |
| 云治理中心服务角色 | 禁止删除 / 修改服务角色，保证治理链路可执行 |
| 配置审计本身 | 禁止停用配置审计功能，保证审计与合规判定不中断 |

### 2.3 作用域语义

| 绑定对象 | 生效范围 | 不生效的范围 |
|----------|----------|--------------|
| Root 资源夹 | 整个资源目录的所有成员 | — |
| 指定资源夹 | 该资源夹范围内的成员 | 目录内其他成员 |

账号组内的规则同样按「成员 / 资源夹」划范围：**规则在账号组里 ≠ 对全目录生效**，
账号组成员清单决定它覆盖谁。

### 2.4 「启用」在本侧的落法

1. 把规则纳入账号组 `enterprise` 的聚合规则集（`CreateAggregateConfigRule`），或
2. 用合规包批量纳入（`CreateAggregateCompliancePack`），然后
3. 核对：`ListAggregateConfigRules`（Go SDK `config-20200907`；CLI 无此命令）返回的规则清单含本次规则。

「在控制台里勾选」不等于「已纳入聚合视图」——聚合视图才是跨账号合规结果的读取入口。

### 2.5 与投递的衔接

| 项 | 取值 | 归属 |
|----|------|------|
| 投递目标命名 | `landingzone-config-<env>`（OSS / SLS） | 命名由 LZ 侧固定；资源创建与权限归 `alicloud-oss-ops` / `alicloud-sls-ops` |
| 配置审计投递配置 | 资源变更 → 投递目标 | config-ops 侧 |
| 顺序 | **投递就绪后再开规则** | 投递未就绪 → 合规结果无处落，规则先开等于白开 |

### 2.6 常见失败

| # | 现象 | 根因 | 处理 |
|---|------|------|------|
| 1 | 规则已入账号组但评估结果为空 | 账号组未包含目标成员 | 补齐成员后重跑评估 |
| 2 | 必选规则被当作可选项 | 把必选当可关 | 拒绝执行；必选由平台强制开启 |
| 3 | 部分成员合规、部分不覆盖 | 作用域绑错资源夹 | 改绑 Root 资源夹或补绑目标资源夹 |
| 4 | 合规统计条数翻倍 | 同一规则既在账号组规则集、又在合规包内 | 去重后重算统计 |
| 5 | 账号组读不到跨域成员数据 | 跨域账号组与全局账号组混用 | 确认账号组类型；跨域归属 `alicloud-resourcemanager-ops` |
| 6 | 规则开了但结果查不到 | 投递未就绪 | 先做 §2.5 投递，再开规则 |

---

## 3. 职责边界

| 事项 | 归谁 |
|------|------|
| 116 条规则清单、档位定义、搭建流程 | `alicloud-landing-zone-ops/references/guardrail-rules.md` |
| 资源目录成员 / 资源夹层级 | `alicloud-resourcemanager-ops` |
| 账号组生命周期、聚合规则与合规包、聚合视图校验 | 本 skill（本文） |
| OSS / SLS 投递目标创建与权限 | `alicloud-oss-ops` / `alicloud-sls-ops` |
| 配置审计自身的投递渠道配置 | 本 skill（[monitoring.md](monitoring.md)） |
