<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# MLPS Control Model — 要求集、域、family、责任方

本文件说明「条款如何被建模成可判定控制项」。运行时数据只有一个来源：
`references/data/index.json`（由 `clause-registry.yml` + `families.yml` + `patches/*.yml` + `rules/*.yml` 构建）。
`SKILL.md` 与报告**不复制条款正文**，只引用 `canonical_ref`。

## 1. 要求集与级别

| 要求集 | 标准位置 | 覆盖 | 本 skill 支持 |
|---|---|---|---|
| `L2-GENERAL` | 第 7.1 章 安全通用要求 | 二级技术 + 管理 | 完整 |
| `L2-CLOUD` | 第 7.2 章 云计算安全扩展 | 二级云扩展 | 完整 |
| `L3-GENERAL` | 第 8.1 章 安全通用要求 | 三级技术 + 管理 | 完整 |
| `L3-CLOUD` | 第 8.2 章 云计算安全扩展 | 三级云扩展 | 完整 |
| reserved | 移动互联 / 物联网 / 工控 / 大数据 | — | **未纳入**，报告显式声明 |

| 级别 | 支持度 | 理由 / 行为 |
|---|---|---|
| 2 | 完整 | 有官方等保二级预检合规包 |
| 3 | 完整 | 有官方等保三级预检合规包 |
| 4 | **拒绝并说明**，不静默降级 | 官方无误导预检包、registry 未建模第 9 章；给"参考映射"会制造虚假置信度 |
| 1 / 5 | 拒绝 | 一级几乎无技术深度；五级不在标准正文 |

级别是**客户书面申报值**（`{{user.level}}`）。缺失 → HALT；输入 4 → HALT 并说明，同时记录扩展点
（补 registry + 无官方包时只跑 manual/platform 证据）。**任何情况下都不得把 4 级按 3 级跑。**

## 2. 三层标识

```text
clause_id     = "8.1.7.2"                       # 子条款
item_id       = "8.1.7.2.b"                     # 条目；单句条款时 item_id == clause_id
canonical_ref = "GB/T 22239-2019:8.1.7.2.b"     # 报告与 trace 唯一引用串
```

| # | 不变量 | 落地 |
|---|---|---|
| I1 | 写入报告的 `canonical_ref` 必须存在于 registry | 缺失 → `REGISTRY_MISS` 中止，不渲染报告 |
| I2 | 禁止算术推导 ID（"L3 = L2 + 1"） | 代码中不得出现 `int(part) + 1` |
| I3 | 禁止自造条目字母 | 字母只取标准中实际出现的 `a)`–`f)` |
| I4 | 条款文本、标题、域归属只来自 registry | `SKILL.md` / 文档不粘贴条款全文 |

**为什么必须查表**：同一控制点在不同级别编号不同。数据备份恢复 = 一级 `6.1.4.7`、二级 `7.1.4.8`、
三级 `8.1.4.9`（三级前插了 `8.1.4.8` 数据保密性）。`validate_registry.py` 用
`^GB/T 22239-2019:(\d+\.)+\d+(\.[a-z])?$` 校验形如 `GB/T 22239-2019:8.1.4.9.a` 的 ID；单句条款没有字母分项，`item_id == clause_id`，ID 为 `GB/T 22239-2019:7.1.7.2`（禁止自造字母）。

## 3. L2 → L3 差量存储

```text
clause-registry.yml     L2 基线正文（一条一个 item）
families.yml            跨级语义家族（一行一条），提供 default_domain / title / default_applicability / default_risk_class
patches/L3-general.yml  三级通用要求差量
patches/L3-cloud.yml    三级云扩展差量
rules/*.yml             owner-rules / evidence-map / verdict-rules
index.json              build 产物，运行时只读；含 baseline_version 与全部控制项
```

差量只有四类，新增条款时必须归入其中一类：

| 类型 | 例子 |
|---|---|
| 条目新增 | `7.1.7.2` → `8.1.7.2 b` 专职安全管理员、不可兼任 |
| 子条款追加 | `8.1.5.3` / `8.1.5.4` 在三级追加集中管控条目 |
| 插入致下游重编号 | `7.1.4.8` ↔ `8.1.4.9` 数据备份恢复 |
| 标题合并扩展 | "恶意代码防范" → "恶意代码和垃圾邮件防范" |

`baseline_version = sha256(registry + families + patches + evidence-map + owner-rules + verdict-rules)` 前 12 位，
写入 `baseline.json` 并出现在报告附录 E。`compilation-decisions.yml` **不**计入该指纹。

构建与校验（改动 registry 后必须两步都跑）：

```bash
python3 scripts/build_registry.py --data-dir references/data --out references/data/index.json
python3 scripts/validate_registry.py references/data/index.json
```

## 4. 域注册表

云扩展第二位数字不稳定（`7.2.5` = 建设管理，而 `8.2.5` = 安全管理中心、`8.2.6` = 建设管理），
因此域**按名称为键**，`domain` 只允许下列 11 个固定 id：

| domain | 名称 | 类别 | 证据主路径 |
|---|---|---|---|
| `PHY` | 物理和环境安全 | 技术 | manual + 平台举证 |
| `NET` | 网络和通信安全 | 技术 | automated + semi |
| `BND` | 边界防护 | 技术（密度最高） | automated |
| `CMP` | 计算环境安全 | 技术 | automated + semi + manual |
| `CTR` | 安全管理中心 | 技术 | semi |
| `POL` | 安全管理制度 | 管理 | manual_doc |
| `ORG` | 安全管理机构 | 管理 | manual_doc / interview |
| `PER` | 安全管理人员 | 管理 | manual_doc / interview |
| `BLD` | 安全建设管理 | 管理 | manual_doc |
| `OPS` | 安全运维管理 | 管理 | manual_doc / 日志导出 |
| `CLOUD` | 云扩展维度标记 | 扩展 | manual + platform_attested |

计分把 `BND/NET/CMP/CTR/CLOUD` 视为技术子口径（见 [coverage-scoring.md](coverage-scoring.md)）；
`PHY` 走平台材料，不进入技术子口径。Config 合规包对云扩展 **0 条规则**，`CLOUD` 域只能靠文档/平台材料。

## 5. Family 表

`family` 是**跨级语义家族**：同一控制点在不同级别共享一个 family，差量补丁只描述变化。
构建时 `default_*` 字段只在控制项未显式声明时填充；**显式字段永远优先**。

| family | default_domain | 标题 | 示例 canonical_ref | 判定规则（`verdict-rules.yml`） |
|---|---|---|---|---|
| `boundary-protection` | `BND` | 边界防护 | `GB/T 22239-2019:8.1.3.2.a` | `rule:BND.boundary-communication` |
| `security-organization` | `ORG` | 安全管理机构 | `GB/T 22239-2019:8.1.7.1.b` | `rule:ORG.committee-charter` |
| `audit` | `CTR` | 安全审计 | `GB/T 22239-2019:8.1.4.3.b`（SPEC §7.2 判定样例） | `rule:CTR.audit-retention` |

规则：新增 family 必须**同时**在 `families.yml` 与 `rules/verdict-rules.yml` 登记；
`judged_by` 只允许引用 `verdict-rules.yml` 中已登记的 `rule:<id>`，否则 registry 校验失败。

## 6. 控制项字段（index.json）

| 字段 | 必填 | 取值 | 说明 |
|---|---|---|---|
| `control_id` | 是 | `GB/T 22239-2019:<clause>.<item>`；单句条款为 `GB/T 22239-2019:<clause>` | 最细可判定单位 |
| `level` | 是 | `2` / `3`（整数） | 来自要求集，不由客户输入推导 |
| `domain` | 是 | 上表 11 个 id | 查表，不按编号位置猜 |
| `family` | 是 | 非空字符串 | 见 §5 |
| `summary` | 是 | ≤60 字 | 摘要，不是条款全文 |
| `owner` | 是 | `customer` / `alibaba-cloud` / `shared` | 见 §8 |
| `risk_class` | 是 | `high` / `medium` / `low` / `none` | 高风险项参与结论否决 |
| `risk_basis` | 是 | 附录 G 或高风险判例号 | 高风险必须有依据，禁止"感觉重要" |
| `applicability` | 是 | `{status, condition}` | `status` 枚举 `applicable` / `conditional`（NA 记录在判定侧另记 `not_applicable`） |
| `evidence_spec` | 是 | `[{kind, probe, predicate, mapping_strength, judged_by}]` | 由 `evidence-map.yml` join 进来 |
| `required_sub_items` | 条件必填 | `["a","b"]` | 使用 `sub_items.all_satisfied` 谓词时**强制**；分项分母 |
| `extractor_version` | 是 | 如 `manual@2019-clause-v1` | 生成该条目的抽取器版本，供标准版本 lineage |
| `shared_split` | `owner=shared` 时必填 | `{customer_action, provider_action, customer_evidence, provider_evidence}` | 缺项 → `unresolved_shared` |

## 7. 不适用（NA）规则

四种合法理由，**代码里没有第五种**：

| `reason_code` | 含义 | `evidence_ref` | 典型场景 |
|---|---|---|---|
| `scope_excluded` | 不在客户申报边界内 | **必填** | 自建 IDC 不在本次云边界 |
| `component_absent` | 资源/技术形态不存在 | 选填 | 未使用无线网络、无大数据组件 |
| `delegated_to_provider` | 平台承担且客户无配置面 | **必填** | 公共云物理环境 |
| `level_not_required` | 该等级不要求 | 选填 | registry 机器判定（如三级新增项在二级） |

`na_justification` 强制字段：`reason_code`、`text`（≥10 字）、`evidence_ref`（按上表必填规则）、
`asserted_by`、`asserted_at`、`approved_by`、`approved_at`；`owner=alibaba-cloud` 时还要
`platform_attestation=attested` + `platform_evidence_ref`。缺任一项 → INV-02 阻断。

```json
{
  "verdict": "na",
  "coverage": "na",
  "na_justification": {
    "reason_code": "scope_excluded",
    "text": "该子系统部署在客户自建 IDC，不在本次云边界内。",
    "evidence_ref": "scope.json",
    "asserted_by": "customer:security-lead",
    "asserted_at": "2026-12-10T03:00:00Z",
    "approved_by": "customer:cso",
    "approved_at": "2026-12-10T03:05:00Z"
  }
}
```

禁止清单：

- 把"取不到证据"写成 NA —— 那是 `unknown` + gap。
- `shared` 条款直接 NA；`unresolved_shared` 计风险项，**不计已覆盖**。
- 静默缩小分母；"部分不适用"；未批准就 NA。
- 某域 NA 率 >30% 时报告置顶 `[WARN]`，但该比例**只**统计 `scope_excluded | component_absent | level_not_required`；
  `delegated_to_provider` 且 `platform_attestation=attested` 的条款单列展示，不触发告警。

## 8. 责任方模型

三值 `customer` / `alibaba-cloud` / `shared`；`shared` 必须填 `shared_split`（双方动作 + 双方证据引用），
否则记 `unresolved_shared`：计风险项、不计已覆盖。

`rules/owner-rules.yml` 只在控制项**未**显式声明 `owner` 时填空，先命中先定：

| 规则 | 匹配 | owner | 依据 |
|---|---|---|---|
| `OR-01` | `domain=PHY` | `alibaba-cloud` | 公共云物理环境由平台承担，凭平台 attestation 举证 |
| `OR-02` | `domain=CLOUD` | `shared` | 平台出能力、客户负责启用与配置 |
| `OR-03` | 条款主语含"云服务客户" | `customer` | 条款主语为客户 |
| `OR-04` | 条款主语含"云服务商" | `alibaba-cloud` | 条款主语为平台 |
| `OR-05` | 其余（默认） | `shared` | 默认共担，交付时必须拆双方动作与双方证据 |

判不准时的兜底是 `unresolved_shared`（风险项），**禁止猜**。判定结果 `owner` 必须与基线一致（INV-11）。

## 9. 平台侧条款（platform attestation）

`owner=alibaba-cloud` 时 verdict 只允许两种，且都必须留痕：

| verdict | 条件 | 含义 |
|---|---|---|
| `na` | `reason_code=delegated_to_provider` ∧ `platform_attestation=attested` ∧ `platform_evidence_ref` 非空 | 平台确有材料，客户无配置面 |
| `unknown` | `gap="平台侧材料缺失"` | 这是 **gap**，不是 NA；保留"平台是否真有材料"的信息 |

```json
{
  "owner": "alibaba-cloud",
  "platform_attestation": "attested",
  "platform_evidence_ref": {
    "source_url": "https://www.alibabacloud.com/help/zh/...",
    "title": "阿里云等保合规说明",
    "valid_until": "2027-03-31",
    "retrieved_at": "2026-12-10T02:40:00Z"
  }
}
```

`platform_attestation` 枚举：`attested`（材料已取得且未过期）/ `unverified`（声明存在但未取得）/ `null`（不适用）。
`Q4 responsibility_scope` 不含平台侧时，平台条款不进分母讨论范围，但报告仍须声明该排除。

## 10. 判定结果的追加式写入

`controls.jsonl` append-only：同一 `control_id` 的新行必须带 `supersedes` 指向同 control 的更早记录
（INV-12），禁止原地改历史行。重新判定只能"追加 + supersede"，渲染器取最新有效行。
