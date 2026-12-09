<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# Evidence Mapping — 证据记录、TTL、映射强度与溯源

证据层是唯一允许出现"外部事实"的地方。判定层只做一件事：拿 `evidence_spec` 在 `claims` 上复算。
本文件的常量与 `scripts/mlps_assess.py`（`TTL_HOURS`、`MACHINE_EVIDENCE_TYPES`、
`cap_verdict`、`_span_problem`）逐项对齐；改一处必须同步另一处。

## 1. 存储与索引

```text
.runtime/sessions/<ASSESSMENT_SESSION_ID>/evidence/
├── EV-0001.json            # 证据记录（本文件 §2 的 schema）
├── EV-0001.payload.json    # 原始响应（已脱敏）
├── EV-0001.params.json     # 请求参数（单独落盘，供复现）
├── DOC-0003.src.txt        # 文档类证据的抽取全文（span_ref 的 source）
└── index.jsonl             # append-only 索引；判定器优先读它
```

`index.jsonl` 一行一条证据记录；缺失时判定器回退扫描 `EV-*.json`。
`payload_ref` 必须位于 assessment 目录内且 sha256 一致（INV-07）；证据的 `control_ids`
必须全部命中基线（INV-06，孤儿证据即失败）。

## 2. 证据 schema

```json
{
  "evidence_id": "EV-0001",
  "type": "api_response",
  "control_ids": ["GB/T 22239-2019:8.1.4.9.a"],
  "source": {
    "account_id": "1234567890123456",
    "region": "cn-hangzhou",
    "service": "config",
    "api": "DescribeComplianceSummary",
    "params_ref": "evidence/EV-0001.params.json",
    "trace_id": "skillopt-20261210-101500-abc123"
  },
  "collected_at": "2026-12-10T02:15:03Z",
  "payload_ref": "evidence/EV-0001.payload.json",
  "payload_sha256": "9f2c0d5b1e7a4c3f8d6b2a1c0e9f8d7c6b5a4f3e2d1c0b9a8f7e6d5c4b3a2f10",
  "redactions": ["/Items/0/ConnectionString"],
  "verdict_hint": "support_pass",
  "collected_by": "agent:mlps",
  "method": "cli",
  "mapping_strength": "partial",
  "freshness": {"as_of": "2026-12-10T02:15:03Z", "ttl_hours": 168, "stale": false},
  "claims": [
    {"path": "$.ComplianceSummary.CompliantCount", "op": "eq", "value": "12"}
  ]
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `evidence_id` | 是 | `EV-xxxx`（文档源可用 `DOC-xxxx`，但证据记录仍是 `EV-xxxx`） |
| `type` | 是 | `api_response` / `config_rule` / `scan_report` / `document` / `interview` / `screenshot` / `log_sample` |
| `control_ids` | 是 | 该证据支撑的 `canonical_ref` 列表；⊆ 基线（INV-06） |
| `source` | 是 | `account_id`、`region`、`service`、`api`、`params_ref`、`trace_id`；`trace_id` 用于对齐 wrapper trace |
| `collected_at` | 是 | UTC，`...Z`；TTL 与时序判断的唯一基准 |
| `payload_ref` / `payload_sha256` | 是（文档类可省） | 原始响应与哈希；路径必须在 bundle 内 |
| `redactions` | 命中时必填 | 被脱敏的 JSON Pointer 列表；命中未登记 = INV-08 |
| `verdict_hint` | 否 | **只是提示，不参与判定**；判定只看 `claims` |
| `method` | 是 | `cli` / `doc` / `interview` / `manual` |
| `mapping_strength` | 是（`config_rule` 尤其） | `full` / `partial`；见 §4 |
| `freshness` | 是 | `as_of` / `ttl_hours` / `stale`；采集时计算 |
| `claims` | 是（文档类至少 1 条可复算断言） | 机器可复算的断言；纯自然语言结论不算证据（INV-09） |
| `sub_items` | 条件 | `{"a": true, "b": null}`；`null` = 未验证，非布尔 = 非法 |
| `summary_only` | 否 | `true` 的记录不得作为 `pass` 依据（INV-09） |
| `semantic_equivalence_justified` / `approved_by` | 条件 | 仅用于把 `config_rule` 的 partial 映射提升到 `pass`（§4） |
| `extractor_version` / `span_ref` | 文档类必填 | 见 §6 |

## 3. TTL（与 `mlps_assess.TTL_HOURS` 完全一致）

| `type` | `ttl_hours` | 等效 | 过期后的行为 |
|---|---|---|---|
| `api_response` | 168 | 7 天 | 只能作 interpretive；不得支撑 `deterministic` |
| `config_rule` | 24 | 1 天 | 同上（Config 评估有 10 分钟采集窗口，见 D3） |
| `scan_report` | 168 | 7 天 | 同上 |
| `screenshot` | 168 | 7 天 | 同上；且单靠截图最高 `partial` |
| `log_sample` | 168 | 7 天 | 同上 |
| `interview` | 2160 | 90 天 | 同上；且单靠访谈最高 `partial` |
| `document` | 4320 | 180 天 | 同上；`pass` 必须有合法 `span_ref`（INV-14） |

规则：

- `freshness.stale = (now - collected_at) > ttl_hours`；采集时即写死，重算不覆盖。
- **过期证据不得支撑任何判定**：凡用于 `pass/partial/fail` 的证据，`collected_at` 必须可解析、不在未来（容差 5 分钟）、未超过类型 TTL，否则触发 INV-05；`deterministic` 另要求机器证据类型与 `judged_by=rule:*`。降级为 `interpretive` 不能豁免新鲜度。确定性 CLI 校验加日期快照时用 `MLPS_NOW_UTC=<iso8601>` 固定时钟。
- TTL 是设计参数，需 pilot 校准（SPEC §15）；调整必须同一 commit 改代码与本节。

## 4. 映射强度（mapping_strength）与判定封顶

`evidence_spec.mapping_strength` 描述"这个 probe 能证明条款到什么程度"：

| 值 | 含义 | 判定封顶 |
|---|---|---|
| `full` | probe 直接证明条款要求 | 上限 `pass` |
| `partial` | 只证明其中一个成分 | 上限 `partial` |

判定器计算顺序（`cap_verdict`）：

```text
1. raw = pass | partial | fail      # evidence_spec 全部 predicate 对 claims 复算
2. cap = pass(mapping_strength=full)  或  partial(其他一切，含缺失)
3. verdict = min(raw, cap)          # VERDICT_RANK: unknown < fail < partial < pass
4. 弱点证据封顶：证据类型全部 ⊆ {screenshot, interview} ⇒ 再取 min(…, partial)
5. semantic lift：仅当某条命中证据同时有
     semantic_equivalence_justified = true  ∧  approved_by 非空
   ⇒ 该条 spec 的映射上限抬到 pass（**抬不动第 4 步的弱点证据封顶**）
```

控制项级强度取**命中 spec 中最强者**（存在 `full` 即为 `full`），再与 `raw` 取 min。
`config_rule` 缺省按 `partial` 处理——这是 INV-13 要守的防线：

> `evidence.type=config_rule` 且 **registry spec** 的 `mapping_strength≠full` ⇒ `verdict ≤ partial`；要判 `pass` 必须由人工审批的 `semantic_equivalence_justified=true` + `approved_by` 抬升。collector 在证据记录里自报 `full` 不改变上限（spec 为准）。
> 想升为 `pass` 必须同时给 `semantic_equivalence_justified=true` + `approved_by`。

## 5. Config 规则"合规" ≠ 条款"符合"

`COMPLIANT` 只是规则自己的结论，**不是** verdict。四个理由：

| # | 理由 | 后果 |
|---|---|---|
| 1 | 规则只检查部分属性（如只查端口是否开放，不查 ACL 语义） | `mapping_strength=partial` → 最高 `partial` |
| 2 | 规则合规不代表防篡改/留存/审批等管理要素满足 | 判定按 spec 逐条复算，缺一即 `partial`/`unknown` |
| 3 | Config 有采集窗口，且规则可被改写 | 只作 `config_rule` 证据，TTL 24h；不宣称"实时" |
| 4 | 两包都不含物理环境与云扩展 | `PHY`/`CLOUD` 只能走平台材料 |

报告中 `判定` 列只写 `pass=符合 / partial=部分符合 / fail=不符合 / na=不适用 / unknown=未验证`，
禁止把 `COMPLIANT` 直接抄进该列。

## 6. 文档类证据的逐字 span 溯源（INV-14）

`type ∈ {document, interview, screenshot}` 要作为 `pass` 依据，**必须**带 `span_ref`：

```json
{
  "extractor_version": "ocr@v2",
  "span_ref": {
    "source_id": "DOC-0003",
    "source_ref": "evidence/DOC-0003.src.txt",
    "source_sha256": "1b2c...f0",
    "char_start": 1042,
    "char_end": 1187,
    "excerpt": "审计记录留存不少于六个月……",
    "excerpt_sha256": "7d1e...a9"
  }
}
```

校验规则（`_span_problem`，任一不满足即 INV-14 违例）：

| # | 规则 |
|---|---|
| 1 | `source_id`、`source_ref`、`source_sha256`、`excerpt`、`excerpt_sha256` 均非空 |
| 2 | `char_start < char_end`，且两者都是整数、`0 ≤ char_start` |
| 3 | `source_ref` 解析后仍在 assessment 目录内（禁止 `../` 逃逸） |
| 4 | source 文件存在，`sha256(source) == source_sha256` |
| 5 | `char_end ≤ len(source)`，且 `source[char_start:char_end]` **逐字等于** `excerpt` |
| 6 | `sha256(excerpt.encode("utf-8")) == excerpt_sha256` |

行为约定：

- **定位不到 span 的 claim 直接丢弃**，不修补、不回填；该证据不能支撑 `pass`（最高 `partial` 或 `unknown`）。
- `extractor_version` 记录产生该证据文本的抽取器版本（如 `ocr@v2`、`pdfplumber@0.11`），
  与 registry 条目的同名字段同名同义，用于标准版本/抽取管线的 lineage 对齐。
- 云 API 证据不需要 `span_ref`：其等价物是 `payload_ref + payload_sha256 + claims`。

## 7. claims 与 predicate 的可复算约定

`evidence-map.yml` 的每条映射产出 `evidence_spec`，build 时 join 进 `baseline.json`：

```yaml
mappings:
  GB/T 22239-2019:8.1.3.2.a:
    - kind: config_rule
      probe: config:mlps-boundary-acl
      predicate: "$.complianceType == 'COMPLIANT'"
      mapping_strength: partial
      judged_by: rule:BND.boundary-communication
```

谓词语法（`_PREDICATE_RE`）：

```text
<predicate> ::= "$<json.path>" <op> <literal>
<op>        ::= == | != | >= | <= | > | <
<literal>   ::= 数字 / '字符串' / "字符串" / true / false / null / JSON
特殊形式     ::= sub_items.all_satisfied        # 分项全真才算真
```

复算规则：

| 条件 | 结果 |
|---|---|
| 没有任何证据 `type == kind` | 该 spec 未命中；全部未命中 → `EV_MISMATCH`（§8） |
| 命中但无同 `path` 的 claim，或 claim 的 `op != eq` | 该 spec 无法复算 → 判定 `unknown`（gap 写明需人工裁决） |
| 同一 path 的 claim 结论互相矛盾 | 证据冲突 → `unknown`（gap=`证据冲突`） |
| 值为 `null` 的 `sub_items` 分项存在 | `unknown`，绝不按 truthiness 落 `partial`/`fail` |
| 非布尔 `sub_items` 分项 | `unknown`（类型非法，不强制转换） |
| 控制项声明 `required_sub_items`，但证据未报告某个分项 | `unknown`（INV-15：分项分母来自 registry，不随证据增减） |

## 8. EV_MISMATCH（证据挂错条款）

独立失败码，不是 INV：证据类型或来源 probe 不在该条款 `evidence_spec` 允许集合内。

| 触发 | 例 |
|---|---|
| `type` 没有任何 spec 声明 | 用 `document` 证据去支撑一条只接受 `config_rule` 的条款 |
| `source.api` / `probe` 与 spec 不符 | 用 `DescribeCheckWarningSummary` 的结果去填一条要求 `ListConfigRules` 的 spec |

处理：该条降 `unknown`，gap 写 `证据类型与条款 evidence_spec 不匹配（EV_MISMATCH）`。
**修法永远是把证据挂到正确条款 / 用正确 kind 重新取证**，禁止为了"让它过"而放宽 spec 或改证据 `type`。
故障排查见 `troubleshooting.md` 的 `EV_MISMATCH` 行。

## 9. 脱敏（收集即脱敏）

- 采集后立刻按 JSON Pointer 脱敏，并把每个 Pointer 写进 `redactions`；payload 只存脱敏版。
- 扫描模式覆盖 `LTAI…`、`AKIA…`、`sk-…`、`access_key_secret=…`；payload 明文命中且未登记 → INV-08。
- `ALIBABA_CLOUD_ACCESS_KEY_SECRET` 在日志/报告一律显示 `****`；`redaction-map.json` 内部留存，
  **禁止外发**（见 [assessment-workflow.md](assessment-workflow.md) 的分享分级）。

## 10. 采集后自检

```bash
# 证据可以被判定器读取且不违反任何不变量（报告渲染前必须 exit 0）
python3 scripts/mlps_assess.py validate --bundle .runtime/sessions/{{env.ASSESSMENT_SESSION_ID}}
```

要点：先 `judge` 再 `validate`（校验的是 `controls.jsonl` 与证据的交叉一致性）；
`validate` 失败时**不得**继续渲染，按 INV 码逐项修复后重跑，不允许手改 `score.json`。
