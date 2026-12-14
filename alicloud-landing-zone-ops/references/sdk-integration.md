# SDK / CLI 集成（治理域）

> 三条通路都能调同一个 Governance 2021-01-20：**CLI（首选）**、**Python SDK**、**Go SDK**。三者命名不同，写混会被判"产品不存在"。
> 取证：`aliyun governance --help`（本机 3.3.23）、PyPI `alibabacloud_governance20210120==0.6.0` 解包核对类名与方法名、`pkg.go.dev` 200（2026-12-14）。

## 1. 通路矩阵

| 通路 | 标识 | 安装 / 前置 | 何时用 |
|------|------|------------|--------|
| CLI | `aliyun governance <ApiName>` | 插件 `aliyun-cli-governance` | 默认路径；一次调用、可复制、可审计 |
| Python SDK | `alibabacloud_governance20210120`（`0.6.0`） | `pip install alibabacloud_governance20210120` | 需要分页循环/重试/结构化处理/批量 |
| Go SDK | `github.com/alibabacloud-go/governance-20210120`（v1）<br>`github.com/aliyun/alibaba-cloud-sdk-go/services/governance` | `go get`；或仓内 `./alicloud-jit-setup.sh governance <Op>` | 已有 Go 服务；或需要与既有 Go 工具链共用凭证 |

CLI 是**默认通路**：wrapper-first 规则只约束 CLI；SDK 通路用于 CLI 无法表达的循环与批量逻辑，产物需回写到 trace。

## 2. 凭证链（三条通路一致）

```text
优先级: 显式参数 > 环境变量 ALIBABA_CLOUD_ACCESS_KEY_ID/SECRET/REGION_ID > ~/.aliyun/config.json profile
```

| 事实 | 说明 |
|------|------|
| 本机现状 | `~/.aliyun/config.json` 仅 `default` profile；无 `ALIBABA_CLOUD_*` 环境变量 |
| 无凭证时 | 输出 `[BLOCKED:no-credentials]`，不得伪造结果（`docs/dual-track-testing.md`） |
| 回显红线 | AK/SK 永不打印；报告中一律 `****` |
| 身份确认 | `aliyun sts GetCallerIdentity`（CLI）/ `GetCallerIdentity`（SDK） |

## 3. CLI 通路

```bash
# 前置
aliyun version                                   # >= 3.3.23
aliyun plugin install --names aliyun-cli-governance
aliyun help governance                           # 期望: Version: 2021-01-20

# 只读探针
aliyun governance get-governance-service-status --biz-region-id <region>
aliyun governance list-account-factory-baseline-items --max-results 50
aliyun governance list-evaluation-metadata   # 无分页参数

# 写操作（需确认的场景）
aliyun governance enroll-account --account-name-prefix biz-01 --folder-id fd-xxxx
aliyun governance run-evaluation --evaluation-domain CloudGovernance
```

| 规则 | 错 | 对 |
|------|----|----|
| 数组传法 | `--accounts '[{"AccountUid":111}]'` | `--accounts AccountUid=111 --accounts AccountUid=222`（治理插件：重复 flag + kv；`.1.` 下标实测被拒） |
| JSON 字符串字段 | `--baseline-items.1.config {k:v}` | `--baseline-items Name=x 'Config={"k":"v"}'` |
| 参数名 | `--account-name` | `--account-name-prefix` |
| 财务托管 | `--payer-account-id` | `--payer-account-uid` |
| 分页 | `--page-number 2` | `--next-token <token>` + `--max-results` |

输出整形：`--output cols=Field1,Field2 rows=Items.Item`；或 `| jq '.EnrolledAccounts[] | {AccountId,Status}'`。

## 4. Python SDK 通路

已验证的真实结构（解包 `0.6.0` 核对）：

| 项 | 值 |
|----|-----|
| 客户端 | `alibabacloud_governance20210120.client.Client` |
| 配置类 | `alibabacloud_tea_openapi.models.Config` |
| 请求/响应模型 | `alibabacloud_governance20210120.models`（如 `EnrollAccountRequest`、`RunEvaluationRequest`、`GetGovernanceServiceStatusResponse`） |
| 方法命名 | snake_case：`enroll_account()` / `list_evaluation_metadata()` / `get_governance_service_status()`，另有 `*_with_options` 与 `*_async` 变体 |
| 端点规则 | `endpoint_rule='regional'`，`product_id='governance'`（客户端自动解析） |
| 依赖 | `alibabacloud-tea-openapi>=0.4.6`、`darabonba-core>=1.0.0` |

```python
# pip install alibabacloud_governance20210120
import os
from alibabacloud_governance20210120.client import Client
from alibabacloud_governance20210120 import models as gov_models
from alibabacloud_tea_openapi import models as open_api_models

cfg = open_api_models.Config(
    access_key_id=os.environ["ALIBABA_CLOUD_ACCESS_KEY_ID"],
    access_key_secret=os.environ["ALIBABA_CLOUD_ACCESS_KEY_SECRET"],
)
client = Client(cfg)

# 只读：服务状态
print(client.get_governance_service_status().body.to_map())

# 分页：检测项（NextToken 循环，不用 PageNumber）
token, items = None, []
while True:
    req = gov_models.ListEvaluationMetadataRequest(evaluation_domain="CloudGovernance")  # 无 max_results/next_token
    resp = client.list_evaluation_metadata(req)
    items.extend(resp.body.evaluation_metadata or [])
    token = resp.body.next_token
    if not token:
        break
print(len(items))

# 写：开号（参数名与 CLI 一致，snake_case 字段）
req = gov_models.EnrollAccountRequest(
    account_name_prefix="biz-01",
    display_name="业务应用01",
    folder_id="fd-xxxx",
    payer_account_uid=1234567890123456,
)
print(client.enroll_account(req).body.to_map())
```

SDK 特有注意：

- `payer_account_uid` 是 `int64` 语义 ⇒ Python 侧用 `int`，别传字符串（部分语言 SDK 会截断）。
- 异步场景用 `*_async` + `asyncio`；盘上脚本优先同步版，避免与 harness trace 的时序冲突。
- SDK 抛 `AlibabaCloud.SDK.TeaException` 家族异常；按 `.code` 映射到 `troubleshooting.md` 错误码表。

## 5. Go SDK 通路

```bash
# 仓内 JIT 脚本（复用既有工具链，避免污染全局 GOPATH）
./alicloud-jit-setup.sh governance GetGovernanceServiceStatus
```

```go
// v1 客户端（services/governance，pkg.go.dev 可达）
import (
    "github.com/aliyun/alibaba-cloud-sdk-go/services/governance"
)

client, err := governance.NewClientWithAccessKey("cn-hangzhou",
    os.Getenv("ALIBABA_CLOUD_ACCESS_KEY_ID"),
    os.Getenv("ALIBABA_CLOUD_ACCESS_KEY_SECRET"))
if err != nil { panic(err) }

req := governance.CreateGetGovernanceServiceStatusRequest()
resp, err := client.GetGovernanceServiceStatus(req)
```

> `github.com/alibabacloud-go/governance-20210120/v2/client` **不存在**（pkg.go.dev 404）。要么用 v1 的 `alibabacloud-go/governance-20210120`，要么用 `alibaba-cloud-sdk-go/services/governance`。不要凭命名习惯写 `/v2/client`。

## 6. 三通路选型决策

| 场景 | 选 |
|------|----|
| 一次性查询 / 交付给用户的命令序列 | CLI |
| 需要遍历 116 条规则 × N 个账号、或对 96 个云 SSO API 做批量编排 | Python SDK |
| 团队已有 Go 服务、要与既有 client 共用凭证与重试策略 | Go SDK |
| 需要在 CI 里跑（无交互） | CLI + `--output cols=...`，比 SDK 少一层依赖 |

## 7. 失败映射（三通路通用）

| 现象 | CLI | SDK |
|------|-----|-----|
| `not a valid api` | 插件缺失 → `aliyun plugin install --names aliyun-cli-governance` | 不适用（SDK 不走插件） |
| `Forbidden.RAM` | 同 | 异常 `.code == "Forbidden.RAM"` |
| `Throttling` | 退避重试 | 同，建议指数退避上限 5 次 |
| 异步未完成 | `ListEvaluationResults` 轮询 | 同，30s/60s/120s，上限 10 次 |
| 凭证缺失 | 报 `InvalidAccessKeyId.NotFound` | `Credential` 相关异常 |

## 8. 与 wrapper-first 规则的关系

- CLI 调用必须走 `scripts/landing-zone-harness-wrapper.sh`（产出含 `invocation` 的 trace）。
- SDK 调用不经过 wrapper，但必须把"用了 SDK + 调了哪些 API"写进本轮 trace 的 `invocation.entrypoint = "sdk"`（自建字段，harrness 侧按 `entrypoint != wrapper` 审计）。
- 同一轮里 CLI 与 SDK 混用时，两条记录都要留，不得只记一条。
