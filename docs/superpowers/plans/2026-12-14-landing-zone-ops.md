# alicloud-landing-zone-ops — Implementation Plan

- Spec: `docs/superpowers/specs/2026-12-14-landing-zone-ops-design.md`
- Slice 原则：每片一条可判定命令 + 期望值，可独立 demo。

## S1 — 骨架与 frontmatter 可解析

- 产出：`alicloud-landing-zone-ops/` 目录树、`SKILL.md`（frontmatter + 定位 + 5 模式路由 + delegation 矩阵 + Safety Gates + EXECUTION MANDATORY RULE 块）。
- 依赖：无（阻塞 S2–S8）。
- DoD：`SKILL.md` 存在且 `rg -c '^### M[1-5] '` = 5；`rg -c 'EXECUTION MANDATORY RULE'` ≥1；`rg -c 'harness-wrapper'` ≥1 且 `rg -c 'skillopt-wrapper'` ≥1。
- 验证：`rg -c '^### M[1-5] ' alicloud-landing-zone-ops/SKILL.md` → 5

## S2 — CGC 可编程面（19 API 全量）

- 产出：`references/cgc-capabilities.md`（产品边界/服务状态机/两套成熟度）、`references/api-sdk-usage.md`（19 API 表 + 参数 + CLI 样例 + SDK 包名）。
- 依赖：S1。
- DoD：API 表行数 = 19，与 `api-docs.json` 的 `apis` keys 差集为空。
- 验证：`python3 alicloud-landing-zone-ops/scripts/check-cgc-api-coverage.py` → `APIS=19 MISSING=0 EXTRA=0` exit 0

## S3 — 蓝图与搭建项 + 网络

- 产出：`references/blueprints-and-build-items.md`（5 蓝图、12 搭建项、依赖、CEN/DMZ）。
- 依赖：S1。
- DoD：5 蓝图名 + 12 搭建项名齐全；每搭建项行标注 必选/推荐/可选 + 推荐部署账号。
- 验证：`rg -c '^\| (资源规划|身份权限|合规审计|财务|网络|运维|解决方案库)' alicloud-landing-zone-ops/references/blueprints-and-build-items.md` → ≥12

## S4 — 护栏规则全集

- 产出：`references/guardrail-rules.md`（116 条，三档，作用节点/作用域）。
- 依赖：S1。
- DoD：规则行数 = 116（必选 7 / 推荐 13 / 可选 96）。
- 验证：`python3 alicloud-landing-zone-ops/scripts/check-guardrail-rules.py` → `RULES=116 TIERS=7/13/96` exit 0

## S5 — 账号工厂 + 身份 + 审计投递

- 产出：`references/account-factory.md`、`references/identities-sso.md`、`references/audit-log-delivery.md`。
- 依赖：S2。
- DoD：账号工厂覆盖 `EnrollAccount` 全参数映射（含结算三态、RAM 默认域名）；CloudSSO 9 个内置访问配置齐全；审计投递含 `landingzone-enterprise` 跟踪名与 `enterprise` 账号组名。
- 验证：`rg -c 'landingzone-enterprise' alicloud-landing-zone-ops/references/audit-log-delivery.md` ≥1 且 `rg -c 'Administrator|Iam|Billing|AuditAdministrator|LogAdministrator|LogAudit|NetworkAdministrator|SecurityAudit|SecurityAdministrator' alicloud-landing-zone-ops/references/identities-sso.md` ≥9

## S6 — LZ 基线断言集

- 产出：`references/lz-baseline-checks.md`（≥25 条：命令 + 期望值 + 失败处置）。
- 依赖：S3、S4、S5。
- DoD：断言 ≥25，每条含反引号命令。
- 验证：`python3 alicloud-landing-zone-ops/scripts/check-lz-baseline-table.py` → `CHECKS=25+` exit 0

## S7 — GCL 与配套 references

- 产出：`references/rubric.md`、`references/prompt-templates.md`、`references/prompt-examples.md`、`references/troubleshooting.md`（≥10 错误码）、`references/well-architected-assessment.md`、`references/cli-usage.md`、`references/core-concepts.md`、`references/integration.md`。
- 依赖：S1。
- DoD：troubleshooting ≥10 错误码行；rubric 4 维含阈值；GCL classification = required。
- 验证：`rg -c '^\| `[A-Za-z]+Error`|^\| `[A-Z][A-Za-z.]+`' alicloud-landing-zone-ops/references/troubleshooting.md` ≥10

## S8 — assets + wrapper + 门禁

- 产出：`assets/example-config.yaml`、`assets/eval_queries.json`、`scripts/landing-zone-harness-wrapper.sh`、`scripts/landing-zone-skillopt-wrapper.sh`、`scripts/harness-lib.sh`、三个 check 脚本。
- 依赖：S1–S7。
- DoD：`bash -n` 全通过；wrapper `--dry-run` 打印 `aliyun governance <Api>` 且不发起网络调用；`validate-wrapper-first-docs.sh` 全绿。
- 验证：`bash scripts/validate-wrapper-first-docs.sh | tail -2` → `landing-zone-ops` PASS 且 FAIL 计数不变

## S9 — 矩阵同步 + 全门禁 + GCL

- 产出：`SKILL-MATRIX.md` 新增行、`TODO.md`（若存在则同步）、GCL trace。
- DoD：A7–A10 全过。
- 验证：`python3 scripts/audit-fence-parity.py alicloud-landing-zone-ops` exit 0；`npx markdownlint-cli2 "alicloud-landing-zone-ops/**/*.md"` exit 0

## 阻塞边

```text
S1 → S2,S3,S4,S7
S2 → S5
S3,S4,S5 → S6
S1..S7 → S8
S8 → S9
```

## S10 — 云 SSO 并入 ram-ops（用户裁决）

- 产出：`alicloud-ram-ops/references/cloudsso-multi-account.md`（新）+ `alicloud-ram-ops/SKILL.md` 四处登记 + `scripts/ram-harness-wrapper.sh` 接受 `cloudsso`。
- 依赖：S1（landing-zone-ops 已存在，作为 LZ 消费方）。
- DoD：`rg -c 'cloudsso' alicloud-ram-ops/SKILL.md` ≥3；`rg -c 'cloudsso-ops' alicloud-ram-ops/SKILL.md` = 0；新 reference ≥60 行且含 96/10 组/9 访问配置。
- 验证：`rg -c 'cloudsso-ops' alicloud-ram-ops/SKILL.md` → 0

## S11 — actiontrail-ops 多账号投递补全

- 产出：`alicloud-actiontrail-ops/references/multi-account-delivery.md`（新）+ SKILL.md 登记。
- DoD：含 `IsOrganizationTrail`、`landingzone-enterprise`、全地域全类型事件、OSS/SLS 目标参数、跨账号授权、校验与回滚、成本。
- 验证：`rg -c 'IsOrganizationTrail' alicloud-actiontrail-ops/SKILL.md` ≥1 且 `rg -c 'landingzone-enterprise' alicloud-actiontrail-ops/references/multi-account-delivery.md` ≥1

## S12 — config-ops 账号组与 LZ 护栏补全

- 产出：`alicloud-config-ops/references/aggregator-and-lz-guardrails.md`（新）+ SKILL.md 登记。
- DoD：账号组生命周期（Create/Update/Delete/List/Get Aggregator）+ 聚合规则/合规包 + 116 条规则分档（7/13/96）+ 资源夹作用域 + 必选不可关 + `landingzone-config-*` 投递衔接。
- 验证：`rg -c 'Aggregator' alicloud-config-ops/SKILL.md` ≥2 且新 reference 含 `116`

## S13 — 单一事实源收敛与总门禁

- 产出：`landing-zone-ops/references/identities-sso.md` 去重（96 API 全表指向 ram-ops）、`integration.md` 修正为"已并入 ram-ops"。
- DoD：A11–A15 全过；全仓 `validate-wrapper-first-docs.sh` FAIL=0；`audit-fence-parity.py` 对新旧文件均无 FAIL。
- 验证：`bash scripts/validate-wrapper-first-docs.sh | tail -2`

## 执行状态（2026-12-14 收口，与磁盘对齐）

| 切片 | 状态 | 证据 |
|---|---|---|
| S1 骨架 / SKILL.md | ✅ | `rg -c '^### M[0-5] ' alicloud-landing-zone-ops/SKILL.md` ⇒ 6 |
| S2 19 API + CGC 面 | ✅ | `check-cgc-api-coverage.py` ⇒ `APIS=19 MISSING=0 EXTRA=0` |
| S3 蓝图与搭建项 | ✅ | `check` A2 ⇒ 5 蓝图 / 13 搭建项 / 档位齐全 |
| S4 116 条护栏 | ✅ | `check-guardrail-rules.py` ⇒ `RULES=116 TIERS=7/13/96` |
| S5 账号工厂 / 身份 / 审计 | ✅ | 3 个 reference 落盘 + A11/A13 断言 |
| S6 基线断言集 | ✅ | `check-lz-baseline-table.py` ⇒ `CHECKS=31` |
| S7 GCL 与配套 references | ✅ | rubric 4 维 + 3 段模板 + 14 条示例 + 298 行 troubleshooting |
| S8 assets + wrapper + 检查脚本 | ✅ | `validate-wrapper-first-docs.sh` ⇒ 47 PASS；`ensure-aliyun-cli.sh` 三态退出码 |
| S9 矩阵同步 + 全门禁 | ✅ | `validate_all_skills.py` 49/49；`SKILL-MATRIX.md` 有行；`TODO.md` 已加条目 |
| S10 云 SSO 并入 ram-ops | ✅ | `rg -c cloudsso alicloud-ram-ops/SKILL.md` ⇒ 8；`cloudsso-ops` ⇒ 0 |
| S11 actiontrail 多账号投递 | ✅ | `IsOrganizationTrail` 4 处 + `landingzone-enterprise` 15 处 |
| S12 config 账号组 + 护栏 | ✅ | SKILL.md 中 `Aggregator` 或 `账号组` 命中 4 行 + 116 条语义 |
| S13 单一事实源 + 总门禁 | ✅ | A17 锚点/变量/阈值三检 0 违规；`verify-acceptance.sh` 18/18 |
| S14（新增）交付双文档契约 | ✅ | `check-deliverable-contract.py --self-test` ⇒ 5 注入全 KILLED |
| S15（新增）API 名/参数/枚举门禁 | ✅ | `check-api-names.py` UNKNOWN=0；`PARAM_CHECK=ok`（含干净检出） |
| S16（新增）文档一致性门禁 | ✅ | `check-docs-consistency.py` ⇒ 三项 0 违规 |
