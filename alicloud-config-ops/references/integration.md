<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# Integration — Alibaba Cloud Cloud Config (配置审计)

## Environment Setup

Two execution paths:

| Path | Use for |
|---|---|
| `aliyun` CLI via the product wrapper | All `2019-01-08` operations (inventory, timeline, rules, compliance) |
| JIT Go SDK | `2020-09-07` operations the CLI cannot reach (account groups, compliance packs, remediation) |

Never mix them in one flow without stating which surface produced which value.

## Environment Variables

| Variable | Required | Purpose |
|---|---|---|
| `ALIBABA_CLOUD_ACCESS_KEY_ID` | Yes | AccessKey ID |
| `ALIBABA_CLOUD_ACCESS_KEY_SECRET` | Yes | AccessKey secret — never log |
| `ALIBABA_CLOUD_REGION_ID` | Recommended | `RegionId` request parameter and wrapper self-repair; the **endpoint** is site-level (see below), not derived from it |
| `ALIBABA_CLOUD_SECURITY_TOKEN` | No | STS token when assuming a role |
| `ALIYUN_SKILLS_ROOT` | No | Skills repo root; otherwise derived from git toplevel or the skill directory |
| `ALIBABA_CLOUD_RUNTIME_DIR` | No | Flat runtime override (keeps traces/logs directly under this dir) |
| `SKILLOPT_ENABLED` / `HARNESS_ENABLED` | No | Enable retry/optimization layer (default `false`) |
| `SKILLOPT_RETRIES` / `HARNESS_RETRIES` | No | Retry budget (default `3`) |
| `SKILLOPT_SESSION_ID` / `HARNESS_SESSION_ID` | No | Correlate traces across delegated skills |
| `SKILLOPT_LANGFUSE_ENABLED` | No | Push traces to Langfuse (default `false`) |
| `_SKILLOPT_SKIP_WRAPPER_CHECK` | Test only | `1` bypasses the direct-call guard |

Pre-flight check (fail closed):

```bash
if [ -z "${ALIBABA_CLOUD_ACCESS_KEY_ID:-}" ] || [ -z "${ALIBABA_CLOUD_ACCESS_KEY_SECRET:-}" ]; then
  echo "[ERROR] ALIBABA_CLOUD_ACCESS_KEY_ID/SECRET not set — HALT" >&2
  exit 1
fi
```

## `.env` Loading

The harness core loads **one** file: `${SKILLS_ROOT}/.env` (i.e. the repo root, not the skill
directory), at `skillopt_init` time.

| Rule | Behaviour |
|---|---|
| Format | `KEY=VALUE`, one per line |
| Comments | Lines starting with `#` are skipped |
| Precedence | Variables already present in the shell environment **win**; `.env` only fills unset keys |
| Whitespace | Key and value are trimmed |
| Scope | Exported to the process environment |

Consequence: do not rely on `.env` to override a shell export, and do not put secrets in a
committed `.env` (it is gitignored at repo root; verify before adding).

## Credential Rules

1. **Never print** `ALIBABA_CLOUD_ACCESS_KEY_SECRET`, and mask it as `****` in any log line.
2. **Never pass** credentials as CLI parameters — the CLI reads environment/profile config.
3. **Never** echo `~/.aliyun/config.json`.
4. Trace files record operation `params`, not credentials; still never put a secret in a parameter.
5. Least privilege: RAM actions use the `config:` prefix (`config:ListDiscoveredResources` and
   equivalents). Grant read-only actions for inventory/timeline work; add rule-write actions only
   for confirmed write flows.
6. If a caller lacks `config:*`, the API returns `NoPermission` (HTTP 400) — fix RAM, do not retry.

## Wrapper Chain

The chain below is what `scripts/harness-lib.sh` actually sources (verified
against the script, not inferred from the shared-core docs):

```text
config-skillopt-wrapper.sh        (compat shim, exec → canonical)
        │
        ▼
config-harness-wrapper.sh         (canonical entry; PRODUCT=config)
        │  source
        ▼
harness-lib.sh                    (product layer: labels, repair policy)
        │  source
        ├── alicloud-skillopt-ops/scripts/skillopt-paths.sh
        │       (runtime/log/metric dirs under ${SKILLS_ROOT}/.runtime)
        └── alicloud-skillopt-ops/scripts/skillopt-core-lib.sh
                (legacy shim → sources the canonical core below)
                        │
                        ▼
        alicloud-runtime-harness-ops/scripts/harness-core-lib.sh
                (shared core: tracing, retry, circuit breaker,
                 SKILLOPT_HARNESS_LIB_VERSION)
                        │
                        ▼
        skillopt_wrap → skillopt_run_aliyun → aliyun config <Op> ...
```

| File | Role |
|---|---|
| `scripts/config-harness-wrapper.sh` | Canonical entry point; calls `skillopt_wrap config "$SUBCMD" "$@"` |
| `scripts/config-skillopt-wrapper.sh` | Legacy shim; exits `2` if the canonical wrapper is missing, else `exec`s it |
| `scripts/harness-lib.sh` | Product-local layer: sets `SKILLOPT_LOG_LABEL=CONFIG-SkillOpt`, `SKILLOPT_SKILL_TAG=alicloud-config-ops`, and owns the Config repair policy (read-only actions only; no invented flags) |
| `alicloud-skillopt-ops/scripts/skillopt-core-lib.sh` | Legacy path shim that sources the canonical core; kept because `harness-lib.sh` sources it |
| `alicloud-runtime-harness-ops/scripts/harness-core-lib.sh` | Canonical shared core (version `0.1.0`), including `invocation` trace emission |

Repair policy consequences (Config-specific):

- Only `Describe*` / `List*` / `Get*` actions are auto-repaired; mutating actions
  never retry.
- `Throttling` / `ServiceUnavailable` retry the **same** parameters with
  backoff. No `--Period` or `--Timeout` flag is ever injected — Config has
  neither.
- A rejected time window is **never** silently shrunk (Config retains history
  ~10 years; narrowing would answer a different question).
- `ResourceNotFound` never probes other products; it tells the operator to
  re-list the owning collection (`ListConfigRules` / `DescribeDeliveryChannels`).

Invocation forms:

```bash
cd alicloud-config-ops
./scripts/config-harness-wrapper.sh ListDiscoveredResources --PageNumber 1 --PageSize 100
./scripts/config-harness-wrapper.sh GetResourceConfigurationTimeline \
  --Region cn-hangzhou --ResourceId i-xxx --ResourceType ACS::ECS::Instance --Limit 100
```

A direct `aliyun config ...` call made while the wrapper exists is rejected by
`require_skillopt_wrapper` with **exit 64** and an actionable message. Only tests may bypass it
with `_SKILLOPT_SKIP_WRAPPER_CHECK=1`. Every bypass still emits a trace with
`invocation.entrypoint = "direct"` so it stays auditable.

## Traces and Logs

Runtime root: `${SKILLS_ROOT}/.runtime` (repo-level, gitignored per AGENTS.md §13).

| Artifact | Path |
|---|---|
| Trace | `.runtime/traces/alicloud-config-ops/trace-<trace-id>.json` |
| Log | `.runtime/logs/alicloud-config-ops/config-skillopt-YYYYMMDD.log` |
| Session | `.runtime/sessions/alicloud-config-ops/` |
| Metrics | `.runtime/metrics/alicloud-config-ops/config-skillopt-runtime.json` |

Trace top-level fields: `trace_id`, `session_id`, `skill`, `product`, `action`, `params`, `input`,
`resource_dimensions`, `start_time`, `status`, `spans`, `llm_usage`, plus the mandatory
`invocation` block:

```json
{
  "invocation": {
    "entrypoint": "wrapper",
    "wrapper": "alicloud-config-ops-harness-wrapper.sh",
    "wrapper_version": "0.1.0",
    "raw_command": null
  }
}
```

`invocation.wrapper` is derived as `${SKILLOPT_SKILL_TAG}-harness-wrapper.sh`, and
`SKILLOPT_SKILL_TAG=alicloud-config-ops`, so the emitted value is
`alicloud-config-ops-harness-wrapper.sh` even though the executable on disk is
`scripts/config-harness-wrapper.sh`. Match on both spellings when auditing traces.

`entrypoint` is `"direct"` (`wrapper: null`, `raw_command` populated) only for guarded bypasses. Audit the
store with `scripts/audit-wrapper-coverage.sh <trace_dir>`; any non-`wrapper` entrypoint fails the
audit.

Wrapper diagnostics go to **stderr**; stdout is the CLI payload. Redirect them separately when
capturing:

```bash
./scripts/config-harness-wrapper.sh DescribeComplianceSummary 2>harness.err >compliance.json
```

## Output Capture

| Rule | Detail |
|---|---|
| stdout | `aliyun` JSON response only (`skillopt_wrap` prints `SKILLOPT_LAST_OUTPUT`) |
| stderr | `[Wrapper] ...`, diagnostic logs, warnings |
| Exit code | CLI/API failure code propagated; `64` = direct-call guard; `2` = canonical wrapper missing |
| Large payloads | Project with `jq` before printing; never dump a 100-row page into context |
| JSON-string fields | `Configuration`, `ConfigurationDiff`, `Tags` need `fromjson` |

`SKILLOPT_LAST_OUTPUT` holds the last command output inside the wrapper process. Do not depend on
it across wrapper invocations — it is not exported to the caller.

## JIT Go SDK (2020-09-07)

Only for account groups, compliance packs, remediation, advanced search, delivery v2, or report
templates. Package paths verified from each module's `go.mod`.

### 1. Bootstrap Go if missing

```bash
if ! command -v go >/dev/null 2>&1; then
  OS=$(uname -s | tr '[:upper:]' '[:lower:]'); ARCH=$(uname -m)
  [ "$ARCH" = "x86_64" ] && ARCH="amd64"
  [ "$ARCH" = "aarch64" ] && ARCH="arm64"
  mkdir -p /tmp/go-runtime
  curl -fsSL "https://go.dev/dl/go1.24.0.${OS}-${ARCH}.tar.gz" | tar -xz -C /tmp/go-runtime
  export PATH="/tmp/go-runtime/go/bin:$PATH"
  export GOPROXY="https://goproxy.cn,direct"
fi
```

Full environment reference:
[alicloud-skill-generator/references/execution-environment.md](../../alicloud-skill-generator/references/execution-environment.md).

### 2. Workspace and modules

```bash
mkdir -p /tmp/aliyun-sdk-workspace && cd /tmp/aliyun-sdk-workspace
go mod init config-script
export GOPROXY="https://goproxy.cn,direct"
go get github.com/alibabacloud-go/darabonba-openapi/v2/client
go get github.com/alibabacloud-go/config-20200907/v4/client
go get github.com/alibabacloud-go/config-20190108/v2/client   # only if you need v1 shapes
```

| Version | Module |
|---|---|
| `2020-09-07` | `github.com/alibabacloud-go/config-20200907/v4/client` |
| `2019-01-08` | `github.com/alibabacloud-go/config-20190108/v2/client` |

### 3. Client initialization

```go
package main

import (
    "fmt"
    "os"

    openapi "github.com/alibabacloud-go/darabonba-openapi/v2/client"
    config "github.com/alibabacloud-go/config-20200907/v4/client"
    "github.com/alibabacloud-go/tea/tea"
)

func main() {
    region := os.Getenv("ALIBABA_CLOUD_REGION_ID")
    if region == "" {
        region = "cn-hangzhou"
    }
    cfg := &openapi.Config{
        AccessKeyId:     tea.String(os.Getenv("ALIBABA_CLOUD_ACCESS_KEY_ID")),
        AccessKeySecret: tea.String(os.Getenv("ALIBABA_CLOUD_ACCESS_KEY_SECRET")),
        RegionId:        tea.String(region),
        // Site-level endpoint (中国站 config.cn-shanghai.aliyuncs.com,
        // 国际站 config.ap-southeast-1.aliyuncs.com), not config.<region>.
        Endpoint:        tea.String("config.cn-shanghai.aliyuncs.com"),
    }
    client, err := config.NewClient(cfg)
    if err != nil {
        panic(err)
    }
    resp, err := client.ListAggregators(&config.ListAggregatorsRequest{
        PageNumber: tea.Int32(1),
        PageSize:   tea.Int32(10),
    })
    if err != nil {
        panic(err)
    }
    fmt.Println(tea.ToString(resp.Body))
}
```

Cloud Config's endpoint is **site-level**: 中国站 `config.cn-shanghai.aliyuncs.com`,
国际站 `config.ap-southeast-1.aliyuncs.com`, with VPC variants `config-vpc.<site-region>`
([集成概览](https://help.aliyun.com/zh/document_detail/2402069.html)). `RegionId` still
selects which region's resources you query; it does not select the host.

## Cross-Skill Delegation

| Need | Delegate to | Why |
|---|---|---|
| API-call audit ("who deleted it") | `alicloud-actiontrail-ops` | Config records resource state, not API callers |
| RAM policy / credential rotation | `alicloud-ram-ops` | Fix `NoPermission` at the source |
| Delivery target provisioning (SLS/OSS/MNS) | `alicloud-sls-ops` / `alicloud-oss-ops` | Config only references existing targets |
| Host vulnerabilities / alerts | `alicloud-sas-ops` | Different telemetry layer |
| Resource lifecycle (create/stop/delete) | the product skill (`alicloud-ecs-ops`, …) | Config is read-only about the resource itself |
| Idle-resource cost advice | `alicloud-advisor-ops` | Cost posture, not configuration compliance |
