# 账号工厂（Account Factory）— 持续生产合规账号

> 定位：Landing Zone 建成**之后**，继续开新账号的唯一 API 途径。新建账号自动继承账号基线（Baseline），避免"每个新账号重新手工配置一遍"。
> 产品域：`aliyun governance`（版本 `2021-01-20`）。执行统一经 `./scripts/landing-zone-harness-wrapper.sh`（wrapper-first 强制），下列命令是该 wrapper 内的 `aliyun` 子命令形态。

## 1. 账号工厂 vs 资源目录（RD）—— 职责边界

| 需求 | 用哪边 | 理由 |
|------|--------|------|
| 建资源夹、邀请成员、移除成员 | `aliyun resourcemanager *` | RD 是目录本体 |
| 开新账号 + 套基线 + 查基线项 | `aliyun governance *` | 账号工厂是 LZ 建成后唯一 API 入口 |
| 纳管已存在的账号 | `aliyun governance enroll-account --account-uid ...` | 账号工厂提供"注册 + 套基线"一条龙 |
| 账号工厂内部已调 RD 建成员 | — | **不要**先 RD 建号再纳管，除非账号已存在（历史资产 / 账单需要保留） |

## 2. 账号基线（Baseline）

### 2.1 基线对象结构

| 字段 | 类型 | 说明 |
|------|------|------|
| `BaselineName` | string | 基线名称 |
| `Description` | string | 描述 |
| `BaselineItems[]` | array | 基线项数组 |
| `BaselineItems[].Name` | string | 基线项名（取值来自 `ListAccountFactoryBaselineItems`） |
| `BaselineItems[].Version` | string | 基线项版本 |
| `BaselineItems[].Config` | string | **JSON 字符串**（不是对象），CLI 里需转义 |
| `BaselineItems[].Skip` | bool | 是否跳过该项 |

```json
{
  "BaselineName": "corp-baseline",
  "Description": "企业统一基线",
  "BaselineItems": [
    {
      "Name": "<item-name>",
      "Version": "v1",
      "Config": "{\"key\":\"value\"}",
      "Skip": false
    }
  ]
}
```

### 2.2 基线 API 一览

| API | 类型 | 作用 | 破坏性 |
|-----|------|------|:------:|
| `ListAccountFactoryBaselineItems` | read | 列出**支持**的基线项（`Name` / `Version` 取值来源） | — |
| `ListAccountFactoryBaselines` | read | 基线列表（取 `BaselineId`） | — |
| `GetAccountFactoryBaseline` | read | 单个基线详情 | — |
| `CreateAccountFactoryBaseline` | readAndWrite | 创建基线（可逆） | — |
| `UpdateAccountFactoryBaseline` | readAndWrite | 更新基线（可逆） | — |
| `DeleteAccountFactoryBaseline` | readAndWrite | 删除基线 | **是** |

> `DeleteAccountFactoryBaseline` 是破坏性操作：删除后绑定该 `BaselineId` 的既有账号不回溯改写，但后续无法再用它开号。**必须会话内显式确认**，并在删除前用 `GetAccountFactoryBaseline` 导出内容备份。

### 2.3 `Config` 是 JSON 字符串（易错点）

CLI 里 `Config` 需带引号转义：

```bash
aliyun governance create-account-factory-baseline --biz-region-id <region> \
  --baseline-name corp-baseline \
  --description "企业统一基线" \
  --baseline-items 'Name=<item-name>' 'Version=v1' 'Config={"key":"value"}'
```

`Config` 是 JSON 字符串，作为**同一子项内的独立 `k=v` 参数**传：`--baseline-items 'Name=a' 'Version=v1' 'Config={...}'`。
每个 `--baseline-items` 出现一次就开始一个新子项；`.1.` 下标写法会被拒（`unknown flag`）。

## 3. `EnrollAccount` — 开号 / 纳管

### 3.1 参数表（参数名精确，拼错会被拒）

| 参数 | 类型 | 必填 | 说明 |
|------|------|:----:|------|
| `AccountNamePrefix` | string | Y | 账号名前缀；RD 内唯一；**创建后不可改**（注意不是 `AccountName`） |
| `DisplayName` | string | — | 成员显示名；**可改** |
| `FolderId` | string | Y | 归属资源夹 ID（`fd-xxx`） |
| `PayerAccountUid` | integer | — | 财务托管账号 UID（**不是 `PayerAccountId`**） |
| `AccountUid` | integer | — | 纳管已有账号时填 |
| `BaselineId` | string | — | 使用的账号基线 ID |
| `BaselineItems[]` | array | — | `{Name, Version, Config(JSON string), Skip}` |
| `ResellAccountType` | string | — | 分销类型，**仅国际站分销管理账号**使用 |
| `Tag[]` | array | — | `{Key, Value}` |

### 3.2 结算三态（创建账号时必选其一）

| 方式 | 含义 | 支持 | 不支持 |
|------|------|------|--------|
| 默认财务托管账号 | 授权财务主账号管理资金 / 账单 / 发票 | 合同优惠继承、账单统一管理、合并发票、代付、资源共享、后付费统一阶梯付费 | 子账号自行付款、用代金券、预算管控 |
| 自主结算 | 成员账号各自结算 | 账单独立、自行付款、独立开票、用代金券 | 合同优惠继承、预算管控、代付、资源共享、阶梯付费 |
| 其他账号 | 委托其他成员统一结算 / 分账 / 预算管控 | 同"财务托管" | 同"财务托管" |

> 三态是**互斥**选择，不是叠加开关。选"默认财务托管账号"时 `PayerAccountUid` 指向财务主账号；选"自主结算"时不传 `PayerAccountUid`。

### 3.3 RAM 默认域名

| 项 | 规则 |
|----|------|
| 格式 | `<AccountAlias>.onaliyun.com` |
| 默认值 | 未设置别名时为 `<AccountID>.onaliyun.com` |
| 用途 | 可作为 RAM 用户的登录标识，以及 SSO 的唯一标识 |

别名一旦定下即为对外标识，改名会牵动登录地址与 SSO 绑定，开号阶段就要定稿。

### 3.4 云 SSO 权限绑定（开号时一并完成）

创建账号时可同时绑定**用户**或**用户组**的访问配置（AccessConfiguration），使新账号成员落地即有云 SSO 权限映射。访问配置清单与绑定方式见 `references/identities-sso.md`。

### 3.5 新建 vs 纳管

| 场景 | 参数组合 |
|------|----------|
| 新建账号 | `AccountNamePrefix` + `FolderId` + 结算方式（`PayerAccountUid` 或自主结算）+ 可选 `BaselineId` / `BaselineItems[]` / `Tag[]` |
| 纳管已有账号 | `AccountUid` + `FolderId`（+ 可选 `BaselineId` / `BaselineItems[]`） |

## 4. `BatchEnrollAccounts` — 批量套基线

| 参数 | 类型 | 说明 |
|------|------|------|
| `Accounts[]` | array | `[{AccountUid}]` |
| `BaselineId` | string | 套用的基线 ID |
| `BaselineItems[]` | array | 同 `EnrollAccount` |

> `Accounts` 数量 **> 5** 属批量写操作：Pre-flight 必须加一行显式确认（用户在当前会话明确说「同意执行」），确认内容记入 trace 的 `user_confirmation` 字段。

## 5. 结果查询（异步）

| API | 用途 |
|-----|------|
| `ListEnrolledAccounts` | 账号工厂注册账号列表（也是幂等探测入口） |
| `GetEnrolledAccount` | 单个注册账号详情，入参 `AccountUid` |

判定完成：`Status=Success`。开号是异步流程，**不要**在 `EnrollAccount` 返回后立即断言成功，需退避轮询 `GetEnrolledAccount` 直到终态。

## 6. 幂等规则（每次写前必做）

1. 先 `ListEnrolledAccounts` 查是否存在**同名 / 同 `DisplayName`** 的账号。
2. 已存在 → **跳过**，记录 `reused=true`，不重复 `EnrollAccount`。
3. 不存在 → 才执行创建。
4. 基线同理：先 `ListAccountFactoryBaselines` 查 `BaselineName` 是否已存在，存在则改用 `UpdateAccountFactoryBaseline` 而非 `CreateAccountFactoryBaseline`。

## 7. 错误码

| 错误码 | 含义 | 处置 | 详情 |
|--------|------|------|------|
| `AccountNameConflict` | 账号名前缀已被占用 | 换前缀，或改走纳管模式（`--AccountUid`） | 详见 troubleshooting.md §2、§10 |
| `BaselineNotFound` | `BaselineId` / 基线项不存在 | `ListAccountFactoryBaselines` + `ListAccountFactoryBaselineItems` 取有效值 | 详见 troubleshooting.md §2 |
| `InvalidParameter` | 参数名或格式错 | 常见：写成 `AccountName`（应 `AccountNamePrefix`）、`PayerAccountId`（应 `PayerAccountUid`）；用 `aliyun governance <Api> --help` 对齐 | 详见 troubleshooting.md §2 |
| `Throttling` | 限流 | 退避重试，不要紧循环 | 详见 troubleshooting.md §2 |
| `Forbidden.RAM` | 当前身份无治理操作权限 | 检查 RAM 策略（`ramCodes: governance`，操作级授权） | 详见 troubleshooting.md §2、§5 |

## 8. 最小可执行序列

```bash
aliyun governance list-enrolled-accounts --max-results 50                                  # 幂等探测：同名/同 DisplayName 是否已存在
aliyun governance list-account-factory-baseline-items --max-results 50                     # 支持的基线项
aliyun governance list-account-factory-baselines                                         # 取 BaselineId
aliyun governance enroll-account --account-name-prefix biz-app-01 --display-name "业务应用01" --folder-id fd-xxx --payer-account-uid 1234567890123456 --baseline-id bf-xxx
aliyun governance get-enrolled-account --account-uid 1234567890123456                    # 轮询至 Status=Success
```

## 9. 委托边界

| 动作 | 执行方 |
|------|--------|
| 账号工厂 / 基线 API | 本 skill（`alicloud-landing-zone-ops`） |
| 资源夹、成员纳管的底层 RD 操作 | `alicloud-resourcemanager-ops` |
| 云 SSO 目录与访问配置绑定 | `alicloud-ram-ops/references/cloudsso-multi-account.md`（云 SSO 已并入 ram-ops）；LZ 时序见 `identities-sso.md` |
| RAM 用户 / 策略 / 登录标识 | `alicloud-ram-ops` |
