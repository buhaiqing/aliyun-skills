---
name: alicloud-mlps-assessment-ops-prompt-examples
description: >-
  面向用户的等保 2.0 预评估自然语言提示词示例（可直接复制）：三级预检、
  二级差距分析、证据包、管理清单、格式转换、离线重算，以及不该触发本 skill 的负例。
license: MIT
metadata:
  skill: alicloud-mlps-assessment-ops
  standard: GB/T 22239-2019
  last_updated: "2026-12-10"
  parent: ../SKILL.md
---

# 提示词示例（Prompt Examples）

用法：整段复制给 Agent。Agent 会先回显「对象 / 级别 / 边界 / 基准日 / 格式 / 语言」再执行；
未给的信息会被一次性问全（Q1–Q12），不会边跑边发现缺参数。

## 1. 三级定级对象预评估（完整流程）

```text
帮我做一次等保三级预评估。定级对象：客户门户系统（已定级备案为第三级，备案号我稍后给），
运行在阿里云账号 1234567890123456 的 cn-hangzhou 和 cn-shanghai，只评估生产环境（标签 env=prod），
不含自建 IDC。评估基准日 2026-12-10。要内部差距分析用的报告，中文，先出 Markdown。
只读操作，不要开启配置审计记录器，也不要改任何配置。
```

期望首轮响应：回显确认 + 前置检查 P1–P13 结果（CLI 版本、wrapper、凭证、`sts GetCallerIdentity`
身份回显待你确认、Config/SAS/ActionTrail 可用性），然后才进入采集。

## 2. 二级差距分析（只要差距与整改，不要全量报告）

```text
我们系统定级二级，帮我做差距分析就行，不用出完整报告。账号 1234567890123456，
只跑 cn-hangzhou，重点是安全区域边界和计算环境这两块。把不符合 / 部分符合 / 未验证的条款
按风险从高到低列出来，每条给我整改动作、责任方（我们 / 阿里云 / 共担）和验证方式。
```

期望行为：仍生成完整 `controls.jsonl` 与 `score.json`（分数不可缺省），正文可只给 §5 差距清单；
`unknown` 必须单列并说明缺哪类证据，不得并入「不符合」或「已满足」。

## 3. 证据包（复用已有测评/整改记录，不提升置信度）

```text
我手上有一份 2025 年的等保测评报告和几份整改记录（PDF 和 Excel），想复用成证据包，
先不重新采集云上配置。定级对象：财务共享中心（三级），账号 1234567890123456，区域 cn-beijing。
请把这些材料登记成证据，能支撑的条款标出来，撑不住的保持未验证，别替我猜。
```

期望行为：文档类证据必须带 `span_ref`（逐字摘录 + 起止偏移 + `excerpt_sha256`），否则该证据只能到
`partial`（`INV-14`）；复用只提升覆盖，不提升置信度（来源未核验），摘要里必须写明这一点。

## 4. 管理要求清单（材料初审意见）

```text
按等保三级的管理要求帮我出一份材料清单，我们自己看看缺什么。材料我大部分没有，
只有安全管理制度、机房出入管理规定和安全管理员任命书（PDF）。
输出 xlsx，如果转换工具没有就先给 csv，不要因为格式问题卡住。
```

期望行为：只产出「材料初审意见」，判定只用 已提供-充分 / 已提供-不充分 / 未提供 / 不适用 / 未评估；
技术侧满足不得推断管理侧满足；用户说「以后再提供」⇒ `未评估`（不计差距）；
缺 xlsx 转换器 ⇒ DEGRADED（先落 csv/xlsx 之外的 md/csv），不 HALT。

## 5. 报告格式转换（内部件 → 外发件）

```text
上一步的 report.md 转成 docx 和 pdf 给我，我要发给客户。注意把账号、实例 ID 这些去掉，
只发能外发的版本。如果 pdf 中文字体缺失就告诉我怎么装。
```

期望行为：只能从 `report.public.md` 派生外发件（`report.md` 不得直接转换）；转换前先跑脱敏校验
（AK / 实例 ID / 16 位账号命中 = 0）；`conversions.json` 记录 `source_sha256` + 工具版本；
缺 xelatex/CJK 字体 ⇒ DEGRADED + 安装指令。

## 6. 离线复核（不碰云，重算判定与分数）

```text
不要重新采数据，用 .runtime/sessions/mlps-portal-L3-20261210-ab12cd34 这个 bundle
把判定和分数重算一遍，看现在的 score.json 还能不能复现，顺手把 INV 校验跑一下。
```

期望行为：跑 `mlps_assess.py bundle --from-bundle <dir>`；输出 `controls`/`official_style_score`/
`recomputed`/`violations`；`recomputed=false` 或 `violations` 非空 ⇒ 报告不得渲染，回滚到上一份。

## 7. 负例（**不应**触发本 skill）

| 提法 | 为什么不该触发 | 应该去哪 |
|---|---|---|
| 「帮我把等保三级合规包开通 / 把 Config 规则改成合规」 | 写操作，本 skill 只读且不代客整改 | `alicloud-config-ops`（并需显式确认） |
| 「给我出一份官方等保测评报告，能过监管检查」 | 本 skill 只能出预评估，无权出具测评报告（`R12`） | 有资质测评机构；本 skill 只解释差异 |
| 「CMS 上这个 CPU 告警怎么处理」 | 监控告警，非合规评估 | `alicloud-cms-ops` |
| 「WAF 这个规则为什么拦了我的请求」 | WAF 策略排障 | `alicloud-waf-ops` |
| 「Redis 连接超时怎么排查」 | 故障排查 | `alicloud-redis-ops` |
| 「帮我生成一个新的 ops skill」 | 元技能 | `alicloud-skill-generator` |
| 「这个月账单为什么涨了」 | 计费 | `alicloud-billing-ops` |
| 「帮我把资产基线扫一遍并自动修复」 | 基线修复是写操作 | `alicloud-sas-ops`（修复需确认） |

拒答模板（保持有用）：

```text
这属于<产品/写操作/官方测评>范围，本 skill 只做等保只读预评估，不能执行。
我可以：(1) 用只读证据说明当前差距；(2) 给出整改动作与验证方式，由你在 <产品 skill> 执行。
需要我先按等保<级别>出差距清单吗？
```

## 8. 委派规则（Delegation Rules）

| 需要的东西 | 归属 | 调用方式 |
|---|---|---|
| Config 规则 / 合规统计 / 资源清单 | `alicloud-config-ops` | `alicloud-config-ops/scripts/config-harness-wrapper.sh <Action>` |
| SAS 基线 / 漏洞 / 资产 | `alicloud-sas-ops` | 对方 `*-harness-wrapper.sh` |
| ActionTrail 跟踪 / 事件 | `alicloud-actiontrail-ops` | 对方 `*-harness-wrapper.sh` |
| 多账号枚举 | `alicloud-resourcemanager-ops` | 对方 `*-harness-wrapper.sh` |
| 身份 / ARN 回显 | 本 skill wrapper（`sts`） | `./scripts/mlps-harness-wrapper.sh sts GetCallerIdentity` |
| 资源侧配置修复 | 对应产品 skill | 不在本 skill 范围（写操作） |

规则：

1. 本 skill wrapper 只拥有 `config` 与 `sts`；其他产品一律走对方 wrapper，本 wrapper 对非属主产品以
   exit 2 拒绝（不静默降级为裸调）。
2. 跨产品调用必须共享 `HARNESS_SESSION_ID`，证据落同一个 `evidence/` 目录，`source.service` 记录真实产品。
3. 委派不是免责：对方产品不可用 ⇒ 该证据面标 DEGRADED，相关条款 `unknown`，不得写成 `不适用`。
4. 不代客授权、不代客开启 Config 记录器、不代客执行整改。

## 9. 每个提示词映射到哪一步

| 示例 | 入口 | 关键产物 |
|---|---|---|
| §1 三级预评估 | 全流程（intake → 采集 → 判定 → 计分 → GCL → 渲染） | `assessment.json`、`controls.jsonl`、`score.json`、`report.md` |
| §2 二级差距 | 同上，正文裁剪到 §5 | `matrix.csv` + 差距清单 |
| §3 证据包 | 采集阶段替换为文档登记 | `evidence/EV-*.json`（含 `span_ref`） |
| §4 管理清单 | Q8 分支 | `management-checklist.csv/.md` |
| §5 格式转换 | 渲染后 P13 分支 | `report.public.md` → `docx/pdf` + `conversions.json` |
| §6 离线复核 | `mlps_assess.py bundle --from-bundle` | `recomputed` / `violations` |
