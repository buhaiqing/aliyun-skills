<!-- markdownlint-disable MD013 MD022 MD024 MD041 -->

# CLI 用法（CLI Usage）

本 skill 有两条命令面：**确定性引擎**（`scripts/mlps_assess.py`，本地、无网络）与
**只读云调用 wrapper**（`scripts/mlps-harness-wrapper.sh`，只发只读 API）。
写报告前必须先把 bundle 判定/计分算对，再渲染；渲染层不询问模型。

## 0. JSON 路径块（集中在此，正文不再重复）

```text
bundle 根 = .runtime/sessions/<ASSESSMENT_SESSION_ID>/

baseline.json      (或 index.json)  .baseline_version
                                    .verdict_rules.<rule_id>.description
                                    .controls[].control_id / .level / .domain / .family
                                    .controls[].owner / .risk_class / .applicability
                                    .controls[].evidence_spec[].kind / .probe / .predicate
                                    .controls[].evidence_spec[].mapping_strength / .judged_by
                                    .controls[].required_sub_items[]

evidence/index.jsonl   .evidence_id / .type / .control_ids[]
                       .source.service / .source.api / .source.trace_id
                       .collected_at / .payload_ref / .payload_sha256 / .redactions[]
                       .claims[].path / .op / .value / .verdict_hint / .freshness.stale
                       .span_ref.char_start / .char_end / .excerpt_sha256

controls.jsonl     .control_id / .level / .verdict / .coverage / .owner
                   .evidence_ids[] / .gap / .confidence / .judged_by / .judged_at
                   .remediation.action / .owner / .effort
                   .sub_items[].item / .satisfied / .na_justification.reason_code
                   .supersedes

score.json         .official_style_score / .technical_scope_score
                   .score_interval[0..1] / .evidence_coverage_ratio / .unknown_ratio
                   .partial_ratio / .deterministic_share / .high_risk_flags[]
                   .confidence_band / .conclusion
                   .counts.pass / .partial / .fail / .na / .unknown / .effective

matrix.json        .counts.pass / .partial / .fail / .na / .unknown / .effective
assessment.json    .assessment_id / .system_name / .level / .as_of
                   .scope_summary / .scope_method / .redactions[]
                   （+ 声明字段 .declared_level / .object_scope / .accounts[] /
                     .regions[] / .report_format[] / .language / .user_confirmation[]）

critic-input.json  .rubric[] / .evidence_manifest[] / .controls[] / .score / .report_draft
critic-report.json .critic_input_sha256 / .round_index / .rubric[].id/.verdict/.evidence_refs
                   .overall
analysis.json      .gaps[].control_id / .remediation[].control_id
                   .summary.cited_control_ids[]
```

## 1. 确定性引擎（`scripts/mlps_assess.py`）

```bash
# 日期快照固定的离线校验（fixtures / 历史 bundle）
MLPS_NOW_UTC=2026-12-10T02:15:03Z python3 scripts/mlps_assess.py validate --bundle "$BUNDLE"

python3 scripts/mlps_assess.py --help
python3 scripts/mlps_assess.py <judge|score|validate|render|bundle> --help
```

| 命令 | 参数 | 写入 | 退出码 |
|---|---|---|---|
| `judge` | `--bundle <dir>` | `controls.jsonl`（**覆盖写**，按 `control_id` 排序） | 0；bundle 缺 baseline 时抛异常（非 0） |
| `score` | `--bundle <dir>` | `score.json` | 0 |
| `validate` | `--bundle <dir>` | 仅 stderr 打印 `INV-xx <target>: <detail>` | 0 全过 / 1 有违例 |
| `render` | `--bundle <dir> [--format md\|public-md\|csv\|json]` | `report.md`（`md`）或 `report.public.md` + `manifest.public.json`（`public-md`） | 0 |
| `bundle` | `--from-bundle <dir> [--no-render]` | 打印 JSON（`controls`/`official_style_score`/`recomputed`/`violations`）；`recomputed` 且无违例时写 `report.md` | 0 复算一致且无违例 / 1 否则 |

标准顺序：

```bash
SID=${ASSESSMENT_SESSION_ID:-mlps-$(date -u +%Y%m%dT%H%M%SZ)}
BUNDLE=.runtime/sessions/$SID

python3 scripts/mlps_assess.py judge    --bundle "$BUNDLE"   # 判定 → controls.jsonl
python3 scripts/mlps_assess.py score    --bundle "$BUNDLE"   # 计分 → score.json
python3 scripts/mlps_assess.py validate --bundle "$BUNDLE"   # INV-01..16，必须 0
python3 scripts/mlps_assess.py render   --bundle "$BUNDLE"   # → report.md
python3 scripts/mlps_assess.py render   --bundle "$BUNDLE" --format public-md  # → 可外发件
```

离线复核（不碰云、不用凭证）：

```bash
python3 scripts/mlps_assess.py bundle --from-bundle "$BUNDLE"
# {"controls": 50, "official_style_score": 88.0, "recomputed": true, "violations": []}
```

注意事项（都是实现事实，不是建议）：

1. `judge` 是**覆盖写** `controls.jsonl`。需要 append-only 修订历史时，先把上一版另存
   （例如 `controls.<ts>.jsonl`），否则 `INV-12` 的 `supersedes` 线索会一起被覆盖。
2. `validate` 在 `bundle_dir/matrix.json` 存在时还会比对 `counts`；矩阵缺失不报错，
   但报告摘要会回退到 `score.json.counts`（二者必须一致，否则视为展示缺陷）。
3. `render --format csv|json` 目前会被 argparse 接受，但**仍写 `report.md`**——csv/json 导出
   由编排/导出层负责（`matrix.csv`、`matrix.json`）。需要 CSV 时不要指望这个开关。
4. 任何 `INV-*` 违例都阻断渲染：先 `validate` 通过，再 `render`；`bundle` 内部也会重算并校验。
5. `official_style_score` 为 `null` 表示 `N_A=0`（`insufficient_scope`），此时不输出百分比。

## 2. 只读云调用 wrapper

```bash
cd alicloud-mlps-assessment-ops
./scripts/mlps-harness-wrapper.sh [config|sts] <Action> [--Param value ...]
```

| 形态 | 说明 |
|---|---|
| `./scripts/mlps-harness-wrapper.sh DescribeComplianceSummary` | 省略产品名 ⇒ 默认 `config` |
| `./scripts/mlps-harness-wrapper.sh config ListConfigRules --PageSize 10` | 显式产品名 |
| `./scripts/mlps-harness-wrapper.sh sts GetCallerIdentity` | 身份回显（P4），唯一合法路径 |
| `./scripts/mlps-harness-wrapper.sh sas DescribeCheckWarningSummary` | 非属主产品 ⇒ **exit 2**，改走 `alicloud-sas-ops` 的 wrapper |
| `./scripts/mlps-harness-wrapper.sh ecs DescribeInstances` | 同上，exit 2（不静默降级为裸调） |

退出码与门禁：

| 码 | 含义 | 处理 |
|---|---|---|
| 0 | 调用成功（trace 已落 `.runtime/traces/`） | 继续 |
| 1 | 缺参数/无子命令 | 打印用法，补参数 |
| 2 | 策略拒绝：action 不在 `assets/read-only-policy.json` 允许集、产品非属主、策略文件缺失/非法、写操作缺 `MLPS_WRITE_CONFIRMATION` | **不重试**；改走属主 wrapper 或补用户显式确认 |

环境变量：`MLPS_READ_ONLY_POLICY`（覆盖策略路径，仅测试用）、`MLPS_WRITE_CONFIRMATION`
（写操作的用户原话，缺省拒绝；本 skill 的评估流程不应设置它）、`_SKILLOPT_SKIP_WRAPPER_CHECK=1`（测试豁免）。

调用示例（全部只读）：

```bash
./scripts/mlps-harness-wrapper.sh sts GetCallerIdentity
./scripts/mlps-harness-wrapper.sh DescribeComplianceSummary
./scripts/mlps-harness-wrapper.sh DescribeConfigurationRecorder
./scripts/mlps-harness-wrapper.sh GetDiscoveredResourceCounts --ResourceTypes '["ACS::RDS::DBInstance"]'
./scripts/mlps-harness-wrapper.sh ListConfigRules --PageSize 50
```

## 3. 参数与分页约定

| 形态 | 正确 | 错误 |
|---|---|---|
| 单实例 ID | `--InstanceId.1 i-xxx` | `--InstanceId i-xxx` |
| 列表 | `--InstanceIds '["i-xxx","i-yyy"]'` | `--InstanceIds i-xxx,i-yyy` |
| 标签 | `--Tag.1.Key env --Tag.1.Value prod` | `--Tag.Key=env` |
| 分页 | `--PageNumber 1 --PageSize 100` 或 `--NextToken <token>` / `--MaxResults 100` | 只取首页就宣称全量 |

## 4. GCL 门禁命令

```bash
python3 scripts/gcl_validate.py input    "$BUNDLE/critic-input.json"
python3 scripts/gcl_validate.py analysis "$BUNDLE/analysis.json" "$BUNDLE/controls.jsonl"
python3 scripts/gcl_validate.py report   "$BUNDLE/critic-report.json" \
  --critic-input "$BUNDLE/critic-input.json" --history "$BUNDLE/round-hashes.json"
```

成功输出 `GCL_OK`（exit 0）；失败逐行打印 `CRIT-xx`/`AN-xx` 到 stderr（exit 1）。
契约细节见 [prompt-templates.md](prompt-templates.md) 与 [rubric.md](rubric.md)。

## 5. 注册表构建与校验（数据层）

```bash
python3 scripts/build_registry.py      # references/data/patches + rules → index.json
python3 scripts/validate_registry.py   # 必需分项 / judged_by / family 引用
```

`index.json` 的 `baseline_version = sha256(registry + families + patches + evidence-map +
owner-rules + verdict-rules)[:12]` 会写进 `baseline.json`，并出现在报告封面与附录 E。

## 6. 常见失败对照

| 现象 | 先看 |
|---|---|
| `INV-01` / `INV-03` | 该条款是否有证据 ID；是否把 `unknown` 写成 `pass` |
| `INV-07` / `INV-08` | payload 是否落盘、sha256 是否一致、是否含明文 AK |
| `INV-13` / `INV-14` / `INV-15` / `INV-16` | `mapping_strength`、`span_ref`、`required_sub_items` |
| `CRIT-04` / `CRIT-07` | 冻结输入哈希、`round_index`、历轮 body 哈希 |
| wrapper exit 2 | `assets/read-only-policy.json` 是否包含该 action；产品是否属主 |

完整表见 [troubleshooting.md](troubleshooting.md)。
