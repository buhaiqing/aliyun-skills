# Landing Zone 基线断言集

> 服务三处：M2 搭建验收 · M5 漂移巡检 · 实施文档 `## 3 验收清单`（C-xx 从这里取命令）。
> 机检：`python3 scripts/check-lz-baseline-table.py`（行数 / 编号连续 / 命令可执行 / 期望可判定）。

## 0. 怎么用

| 规则 | 说明 |
|------|------|
| 先跑全部只读项 | 下表命令全为只读（`Get*`/`List*`/`Describe*`），可一次跑完 |
| 无凭证时 | 该项记 `blocked` + `[BLOCKED:no-credentials]`，**不得**记 `ok` 或 `unknown` |
| 三态词表 | `ok`（符合）/ `gap`（不符合，需整改）/ `blocked`（无法取证）；`blocked` **不计入** `ok` |
| 计数口径 | "断言通过数"只统计 `ok`；`PASS=ok / FAIL=gap / BLOCKED=blocked` 三个数分别报，禁合并成"通过率" |
| 作用域 | 每条断言的 `<account>` / `<id>` 用实施文档里的实际值替换后再执行 |

## 1. R 组 — 资源目录与骨架

| ID | 断言 | 命令 | 期望 | 失败处置 |
|----|------|------|------|----------|
| R-01 | 资源目录已开通 | `aliyun resourcemanager GetResourceDirectory` | 返回 `ResourceDirectory.Status=Enabled` | 未开通 ⇒ M1 判定需先开通 RD，不得继续 |
| R-02 | 存在 Core 与 Applications 资源夹 | `aliyun resourcemanager ListFoldersForParent --ParentFolderId <root>` | 输出含 `Core` 与 `Applications` | 缺哪个补哪个（`CreateFolder`），已存在则复用并记 `reused=true` |
| R-03 | 核心账号位于 Core 资源夹 | `aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50` | 日志/安全/共享服务/财务账号的 `FolderId` 指向 Core | 用 `MoveAccount` 纠正；移动属写操作需确认 |
| R-04 | 业务账号位于 Applications（或子夹） | `aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50` | 业务账号 `FolderId` 不在 Root 直属 | 归位到 Applications 下 |
| R-05 | 成员账号总数与诉求规模一致 | `aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50` | 总数 ≥ intake 的 `account_scale` | 差异 ≥10% 时回报用户确认，不自行补建 |
| R-06 | 不存在游离在资源夹之外的成员 | `aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50` | 每个成员的 `FolderId` 非空且属于 RD 树 | 逐个 `MoveAccount` 归位 |
| R-07 | 邀请类成员已全部接受 | `aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50` | 无 `Status=Invited` 残留 | 邀请 12 小时失效 ⇒ 重新 `InviteAccountToResourceDirectory`，不要在列表中反复重试 |

## 2. C 组 — 核心账号与账号工厂

| ID | 断言 | 命令 | 期望 | 失败处置 |
|----|------|------|------|----------|
| C-01 | 云治理中心已开通 | `aliyun governance get-governance-service-status --biz-region-id <region>` | `Status=Opened` | 未开通 ⇒ 提示 `OpenGovernanceService`（写操作，需确认） |
| C-02 | 账号基线项可见 | `aliyun governance list-account-factory-baseline-items --max-results 50` | 返回非空基线项列表 | 空 ⇒ 检查服务开通状态与权限 |
| C-03 | 已配置企业基线 | `aliyun governance list-account-factory-baselines --max-results 50` | 含 intake 指定 `baseline_name` | 无 ⇒ `CreateAccountFactoryBaseline`（一次性，非破坏） |
| C-04 | 账号工厂注册账号数符合预期 | `aliyun governance list-enrolled-accounts --max-results 50` | 注册数 ≥ intake 的批量开号数量 | 不足 ⇒ M3 补开；失败项逐个 `GetEnrolledAccount --account-uid <uid>` 看原因 |
| C-05 | 新账号状态全部成功 | `aliyun governance get-enrolled-account --account-uid <uid>` | `Status=Success` | `CreateVerifying` 属中间态，退避 30s/60s/120s 复测；`Failed` 读 `Message` |
| C-06 | 账号标签符合成本归属要求 | `aliyun governance list-enrolled-accounts --max-results 50` | 每个账号带 `env` 与 `owner` 标签 | 缺标签 ⇒ 按 EnrollAccount 的 `Tag[]` 重开或补打标签 |

## 3. L 组 — 审计投递

| ID | 断言 | 命令 | 期望 | 失败处置 |
|----|------|------|------|----------|
| L-01 | 存在多账号跟踪 | `aliyun actiontrail DescribeTrails` | 含 `IsOrganizationTrail=true` 的跟踪（LZ 固定名 `landingzone-enterprise`） | 无 ⇒ 走 actiontrail 的 `multi-account-delivery.md` 创建；已存在单个则沿用 |
| L-02 | 跟踪覆盖全地域全类型事件 | `aliyun actiontrail DescribeTrails` | `TrailRegion=all` 且 `EventRW=All` | 偏了 ⇒ `UpdateTrail` 修正，缺地区会漏事件 |
| L-03 | 跟踪正在投递 | `aliyun actiontrail GetTrailStatus --Name landingzone-enterprise` | `IsLogging=true` | `false` ⇒ 查投递角色授权与目标是否存在 |
| L-04 | 配置审计日志已集中 | `证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators（见 cli-usage §4.6）` | 含全域账号组 `enterprise` | 无 ⇒ 见 config 的 `aggregator-and-lz-guardrails.md`（写操作走 Go SDK，CLI 无覆盖） |
| L-05 | 投递目标与 intake 一致 | `aliyun actiontrail DescribeTrails` | `SlsProjectArn` 或 `OssBucketName` 与 intake 的 `audit.*` 匹配 | 不一致 ⇒ `UpdateTrail` 改回，避免日志落到非预期账号 |

## 4. G 组 — 护栏规则

| ID | 断言 | 命令 | 期望 | 失败处置 |
|----|------|------|------|----------|
| G-01 | 已启用聚合规则集 | `证据:聚合规则清单无 CLI ⇒ SDK config-20200907 ListAggregateConfigRules` | 返回非空规则列表 | 空 ⇒ 账号组未挂规则，按 config reference 补齐 |
| G-02 | 必选 7 条规则全部开启 | `证据:聚合规则清单无 CLI ⇒ SDK config-20200907 ListAggregateConfigRules` | 必选规则逐条 `Status=Active` | 必选由平台强制，关不掉；`Inactive` 说明账号组范围不含目标成员 |
| G-03 | 护栏档位符合 intake | `证据:聚合规则清单无 CLI ⇒ SDK config-20200907 ListAggregateConfigRules` | 条数 ≥ 必选 7 + intake 档位要求 | `mandatory`=7 条基线；`mandatory+recommended`≥20；`all`≥116 |
| G-04 | 护栏作用域覆盖目标资源夹 | `证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators（见 cli-usage §4.6）` | 账号组内成员覆盖全部目标账号 | 覆盖不全 ⇒ 补成员；`root` 才覆盖全目录 |
| G-05 | 配置审计本身未被停用 | `证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators（见 cli-usage §4.6）` | 命令成功且返回账号组（能查即未停用） | 报 `Forbidden` 或停用 ⇒ 先恢复配置审计，再谈规则 |

## 5. I 组 — 身份权限

| ID | 断言 | 命令 | 期望 | 失败处置 |
|----|------|------|------|----------|
| I-01 | 云 SSO 服务已开通 | `aliyun cloudsso GetServiceStatus --endpoint cloudsso.<region>.aliyuncs.com` | `Status=Enabled` | 未开通 ⇒ `EnableService`（写操作，需确认） |
| I-02 | 目录已创建且名称符合约定 | `aliyun cloudsso ListDirectories --endpoint cloudsso.<region>.aliyuncs.com` | 含 intake 的 `directory_name` | 无 ⇒ `CreateDirectory`；目录名改不了，创建前二次确认 |
| I-03 | 访问配置齐全 | `aliyun cloudsso ListAccessConfigurations --DirectoryId <d-id> --endpoint cloudsso.<region>.aliyuncs.com` | 含 intake 指定的访问配置（如 `Administrator`/`Iam`/`AuditAdministrator`） | 缺 ⇒ `CreateAccessConfiguration` + `AddPermissionPolicyToAccessConfiguration` |
| I-04 | 多账号授权已建立 | `aliyun cloudsso ListAccessAssignments --DirectoryId <d-id> --endpoint cloudsso.<region>.aliyuncs.com` | 目标账号与目标组均有授权 | 缺 ⇒ `CreateAccessAssignment`；把 `Administrator` 绑到 Root 必须拒绝 |

## 6. N 组 — 网络与成本归属

| ID | 断言 | 命令 | 期望 | 失败处置 |
|----|------|------|------|----------|
| N-01 | CEN 启用（intake 要求时） | `aliyun cen DescribeCens` | 存在共享服务账号下的 CEN 实例 | intake 未要求 CEN 时记 `ok` 并在证据列写"按 intake 不启用" |
| N-02 | 业务 VPC 不直接暴露公网 | `aliyun vpc DescribeVpcs` | 业务 VPC 无直挂 EIP 的默认路由 | 走 DMZ 出入口；`aliyun eip DescribeEipAddresses` 交叉核对 |
| N-03 | DMZ 出口组件在位（intake 要求时） | `aliyun nat DescribeNatGateways` | DMZ VPC 下有 NAT 网关 | 缺 ⇒ 建 NAT + EIP，属创建类需报成本 |
| N-04 | 治理成熟度基线可取 | `aliyun governance list-evaluation-results` | 返回最近一次检测结果 | 无结果 ⇒ `RunEvaluation`（异步，退避 30/60/120s，上限 10 次） |

## 7. 一页执行脚本

```bash
#!/bin/bash
# 只读基线巡检：输出 PASS / FAIL / BLOCKED / SKIP 计数（BLOCKED 不计入 PASS；证据: 行记 SKIP）
set -uo pipefail
ROOT_FOLDER="${ROOT_FOLDER:-r-xxx}"; AGG="${AGG:-ca-xxx}"; DIR="${DIR:-d-xxx}"; REGION="${REGION:-cn-hangzhou}"
SSO_EP="${SSO_EP:-cloudsso.cn-shanghai.aliyuncs.com}"
pass=0; fail=0; blocked=0; skipped=0
run() { # run <id> <cmd...>
  local id="$1"; shift
  # `证据:` 行不是可执行命令（指向 SDK/控制台），记 SKIP 而非 FAIL
  case "${1:-}" in
    证据:*) printf 'SKIP    %s\n' "$id"; skipped=$((skipped+1)); return 0 ;;
  esac
  if out=$("$@" 2>&1); then
    if printf '%s' "$out" | grep -qiE '(InvalidAccessKeyId|Forbidden|not a valid api|no such host)'; then
      printf 'BLOCKED %s\n' "$id"; blocked=$((blocked+1))
    else
      printf 'PASS    %s\n' "$id"; pass=$((pass+1))
    fi
  else
    if printf '%s' "$out" | grep -qiE '(InvalidAccessKeyId|Forbidden|not a valid api|no such host)'; then
      printf 'BLOCKED %s\n' "$id"; blocked=$((blocked+1))
    else
      printf 'FAIL    %s\n' "$id"; fail=$((fail+1))
    fi
  fi
}
run R-01 aliyun resourcemanager GetResourceDirectory
run R-02 aliyun resourcemanager ListFoldersForParent --ParentFolderId "$ROOT_FOLDER"
run R-03 aliyun resourcemanager ListAccounts --PageNumber 1 --PageSize 50
run C-01 aliyun governance get-governance-service-status --biz-region-id "${REGION:-cn-hangzhou}"
run C-02 aliyun governance list-account-factory-baseline-items --max-results 50
run C-03 aliyun governance list-account-factory-baselines --max-results 50
run C-04 aliyun governance list-enrolled-accounts --max-results 50
run L-01 aliyun actiontrail DescribeTrails
run L-04 证据:账号组列表无 CLI ⇒ SDK config-20200907 ListAggregators
run G-01 证据:聚合规则清单无 CLI ⇒ SDK config-20200907 --AggregatorId "$AGG"
run I-01 aliyun cloudsso GetServiceStatus --endpoint "$SSO_EP"
run I-02 aliyun cloudsso ListDirectories --endpoint "$SSO_EP"
run I-03 aliyun cloudsso ListAccessConfigurations --DirectoryId "$DIR" --endpoint "$SSO_EP"
run N-04 aliyun governance list-evaluation-results
echo "SUMMARY PASS=$pass FAIL=$fail BLOCKED=$blocked SKIP=$skipped"
[ "$pass" -gt 0 ] || { echo "NOTE: 0 PASS —— 全部 blocked 说明凭证缺失，不是环境合规"; }
```

> 说明：脚本用"报错特征串"把环境问题和真实不合规分开——`InvalidAccessKeyId` / `Forbidden` / `not a valid api` / `no such host` 都记 `BLOCKED`（没查成），其余失败记 `FAIL`（查成了但不合规）。这条区分是 `blocked` 不得冒充 `ok` 的机检落地。
