<!-- Internal pre-assessment report template. Rendered by scripts/mlps_assess.py render.
     Never add a verdict or a number here: every value comes from score.json / matrix.json. -->

# {{system_name}} 等保 {{level}} 级预评估报告(内部版)

本报告为预评估/自评估,不是等保测评报告。

## 0. 身份声明与免责

- 标准:GB/T 22239-2019,第 {{level}} 级安全要求
- 评估边界:{{scope_summary}}
- 证据快照:{{as_of}}
- 控制库版本:{{baseline_version}}
- 生成时间:{{generated_at}}

D1 自动化只读预评估,不构成 GB/T 22239-2019 符合性测评结论;正式报告只能由有资质测评机构出具。

## 1. 执行摘要

一句话结论:{{summary_sentence}}

| 指标 | 值 |
|---|---|
| 适用条款 | {{n_effective}} |
| 已覆盖(有证据) | {{covered}} |
| 官方口径符合率 | {{official_style_score}} |
| 技术范围符合率 | {{technical_scope_score}} |
| 置信度 | {{confidence_band}} |

Top 差距与行动项:{{top_gaps_table}}

## 2. 范围与方法

- 定级对象:{{system_name}}
- 边界:{{scope_detail}}
- 数据源:Config 等保预检包 + 各产品只读 API + 客户提供材料
- 已知限制:{{limitations}}

## 3. 覆盖总览

{{coverage_table_by_domain}}

## 4. 条款级矩阵

见 matrix.csv / matrix.json(内部,含证据 ID)。

## 5. 差距与整改建议

| 条款号 | 判定 | 差距 | 整改建议 | 责任方 | 优先级 |
|---|---|---|---|---|---|
{{gap_rows}}

## 6. 责任划分

{{owner_table}}

## 7. 管理要求清单

{{management_checklist_or_na}}

## 8. 附录

- A 证据清单(manifest.public.json 摘要)
- B 不适用条款清单
- C 未覆盖条款清单
- D 后续步骤
- E 运行元数据
- F 术语表
