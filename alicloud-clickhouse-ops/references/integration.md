# Integration — Alibaba Cloud ApsaraDB for ClickHouse

## Environment Setup

Two execution paths; edition decides which one runs.

| Path | Use for |
|---|---|
| `aliyun clickhouse` via `scripts/clickhouse-harness-wrapper.sh` | Every Enterprise Edition (`2023-05-22`) operation |
| JIT Go SDK `clickhouse-20191111` | Classic Edition (`2019-11-11`) operations — the CLI plugin does not expose them |

Never mix the two in one flow without stating which surface produced which value.
Path selection is mandatory before any other pre-flight ([SKILL.md](../SKILL.md) §Path Selection Quick Check).

## Environment Variables

| Variable | Required | Read by | Purpose |
|---|---|---|---|
| `ALIBABA_CLOUD_ACCESS_KEY_ID` | Yes | `aliyun` CLI | AccessKey ID |
| `ALIBABA_CLOUD_ACCESS_KEY_SECRET` | Yes | `aliyun` CLI | Secret — never log, mask as `****` |
| `ALIBABA_CLOUD_REGION_ID` | Recommended | `harness-lib.sh` repair | `--RegionId` completion when a call omits it |
| `ALIYUN_SKILLS_ROOT` | No | `harness-lib.sh` | Skills repo root; otherwise git toplevel, else parent of the skill dir |
| `SKILLOPT_SHARED_ROOT` | No | `harness-lib.sh` | Override for the shared library dir (default `${ALIYUN_SKILLS_ROOT}/alicloud-skillopt-ops`) |
| `ALIBABA_CLOUD_RUNTIME_DIR` | No | `harness-paths.sh` | Flat runtime override: traces/logs/metrics directly under this dir |
| `ALIBABA_CLOUD_LOG_DIR` | No | `harness-lib.sh` | Overrides only the log directory |
| `SKILLOPT_ENABLED` / `HARNESS_ENABLED` | No | `skillopt_init` | Enable retry/repair layer (default `false`) |
| `SKILLOPT_RETRIES` / `HARNESS_RETRIES` | No | `skillopt_init` | Retry budget (default `3`); `SKILLOPT_BACKOFF` default `1 2 4` |
| `SKILLOPT_CB_ENABLED` / `HARNESS_CB_ENABLED` | No | `skillopt_init` | Circuit breaker (default `false`, threshold `5`, cooldown `60`) |
| `SKILLOPT_SESSION_ID` / `HARNESS_SESSION_ID` | No | `skillopt_init` | Correlate traces across delegated skills |
| `SKILLOPT_LANGFUSE_ENABLED` | No | `harness-lib.sh` | Mirror traces to Langfuse (default `false`) |
| `SKILLOPT_LOG_FORMAT` | No | `harness-lib.sh` | `text` (default) or `json` |
| `_SKILLOPT_SKIP_WRAPPER_CHECK` | Test only | shared core | `1` bypasses the direct-call guard |

Pre-flight check (fail closed):

```bash
if [ -z "${ALIBABA_CLOUD_ACCESS_KEY_ID:-}" ] || [ -z "${ALIBABA_CLOUD_ACCESS_KEY_SECRET:-}" ]; then
  echo "[ERROR] ALIBABA_CLOUD_ACCESS_KEY_ID/SECRET not set — HALT" >&2
  exit 1
fi
```

## `.env` Loading

`skillopt_init` loads exactly one file: `${ALIYUN_SKILLS_ROOT}/.env` (repo root, not the skill dir).
Format is `KEY=VALUE`, one per line; `#` comments and blank lines are skipped; key and value are
trimmed; already-exported variables win, so `.env` only fills unset keys; loaded values are exported.
Never put a secret in a committed `.env`; the repo-root file is gitignored — verify before adding.

## Credential Rules

1. Never print `ALIBABA_CLOUD_ACCESS_KEY_SECRET`; mask it as `****` in every log and trace line.
2. Passwords (`{{user.account_password}}`, `ResetAccountPassword --Password`) are never logged or traced — mask them like the secret.
3. Never pass credentials as CLI parameters; the CLI reads environment/profile config.
4. Trace files record operation `params`, not credentials — still never put a secret in a parameter.
5. Least privilege: audit roles get `clickhouse:Describe*`; `clickhouse:*` only for operators — the repair HINT for `Forbidden`/`NoPermission` names `clickhouse:*`, so do not copy it onto a read-only principal.
6. `Forbidden.RAM` (403) is a RAM problem: fix the policy, do not retry.

## Wrapper Chain

Verified against the scripts, not inferred from shared docs:

```text
clickhouse-skillopt-wrapper.sh   (legacy delegate; exit 2 if canonical missing)
  └─ clickhouse-harness-wrapper.sh   (canonical entry; PRODUCT=clickhouse)
       └─ harness-lib.sh              (product layer: labels, repair policy)
            ├─ alicloud-skillopt-ops/scripts/skillopt-paths.sh
            │    (legacy shim → harness-paths.sh: .runtime trace/log/metric dirs)
            ├─ alicloud-skillopt-ops/scripts/skillopt-core-lib.sh
            │    (legacy shim → harness-core-lib.sh: tracing, retry, circuit
            │     breaker, wrapper guard, SKILLOPT_HARNESS_LIB_VERSION 0.1.0)
            └─ skillopt_wrap → skillopt_run_aliyun → aliyun clickhouse <Op> ...
```

| File | Role |
|---|---|
| `scripts/clickhouse-harness-wrapper.sh` | Canonical entry; calls `skillopt_wrap clickhouse "$SUBCMD" "$@"`. First argument may be `clickhouse`/`clickhouse2` to set the product explicitly |
| `scripts/clickhouse-skillopt-wrapper.sh` | Legacy shim; exits `2` if the canonical wrapper is missing, else `exec`s it |
| `scripts/harness-lib.sh` | Product layer: `SKILLOPT_LOG_LABEL=ClickHouse-SkillOpt`, `SKILLOPT_SKILL_TAG=alicloud-clickhouse-ops`, `SKILLOPT_RETRIES=3`, `SKILLOPT_BACKOFF=(1 2 4)`, circuit breaker off (`threshold=5`, `cooldown=60`), and the ClickHouse repair policy |
| `alicloud-skillopt-ops/scripts/skillopt-{paths,core-lib}.sh` | Legacy shims kept because `harness-lib.sh` sources them |
| `alicloud-runtime-harness-ops/scripts/harness-core-lib.sh` | Canonical core, including `invocation` trace emission |

Fallback: if neither `harness-lib.sh` nor `skillopt-lib.sh` exists, the canonical wrapper warns on stderr and calls `aliyun clickhouse <Op>` directly, stripping `--skillopt-*` / `--harness-*` flags. There is no tracing on that path.

Repair policy consequences (ClickHouse-specific):

- Only `Describe*` / `List*` / `Get*` / `Query*` / `ExecuteQuery` / `Search*` / `Check*` actions are auto-repaired; every mutating action (`Create*`, `Modify*`, `Delete*`, `Restart*`, `Start*`, `Stop*`, `Kill*`, `Upgrade*`) runs once and is returned as-is.
- `Throttling` retries after the backoff steps, adding `--Period 300` only when the call has none.
- `InvalidParameter*` / `MissingParameter*`: a missing region is completed from `ALIBABA_CLOUD_REGION_ID` (probe `ecs DescribeRegions`, else `cn-hangzhou`); a retention error rewrites `--StartTime` to 14 days ago, preserving epoch-seconds, epoch-milliseconds or ISO form.
- `ResourceNotFound`: a `cc-` ID is probed with `DescribeDBInstances` and the call retried once if it exists.
- `Forbidden` / `NoPermission` (RAM hint, no retry); `ConnectionTimeout` (adds `--Timeout 30`, one retry); `QuotaExceeded` (notify only — the quota is a ticket, not a retry).
- `optimize`: `error_rate > 5` raises the retry budget (cap 6); `query_count > 1000` adds `--Period 300`.

Invocation forms:

```bash
cd alicloud-clickhouse-ops
./scripts/clickhouse-harness-wrapper.sh DescribeDBInstances --RegionId cn-hangzhou
./scripts/clickhouse-harness-wrapper.sh DescribeDBInstanceAttribute \
  --RegionId cn-hangzhou --DBInstanceId cc-bp1xxxxxxxxxx --output json
```

A direct `aliyun clickhouse ...` call made while the wrapper exists is refused by
`require_skillopt_wrapper` with **exit 64** and an actionable message; the refusal emits a trace with
`invocation.entrypoint = "direct"`. Only tests may bypass it with `_SKILLOPT_SKIP_WRAPPER_CHECK=1`.

## Traces and Logs

Runtime root: `${ALIYUN_SKILLS_ROOT}/.runtime` (repo-level, gitignored per AGENTS.md §13).

| Artifact | Path |
|---|---|
| Trace | `.runtime/traces/alicloud-clickhouse-ops/trace-<session>-<epoch>-<rand>.json` |
| Log | `.runtime/logs/alicloud-clickhouse-ops/clickhouse-skillopt-YYYYMMDD.log` |
| Session | `.runtime/sessions/alicloud-clickhouse-ops/` |
| Runtime metrics | `.runtime/metrics/alicloud-clickhouse-ops/clickhouse-skillopt-runtime.json` |

Trace top-level fields: `trace_id`, `session_id`, `user_id`, `skill`, `coding_agent`, `product`,
`action`, `params`, `input`, `resource_dimensions`, `missing_dimensions`, `warning`, `suggestion`,
`start_time`, `status`, `spans`, `llm_generations`, `llm_usage`, plus the mandatory `invocation` block:

```json
{
  "invocation": {
    "entrypoint": "wrapper",
    "wrapper": "alicloud-clickhouse-ops-harness-wrapper.sh",
    "wrapper_version": "0.1.0",
    "raw_command": null
  }
}
```

`invocation.wrapper` is derived as `${SKILLOPT_SKILL_TAG}-harness-wrapper.sh`, so it reads
`alicloud-clickhouse-ops-harness-wrapper.sh` even though the file on disk is
`scripts/clickhouse-harness-wrapper.sh`. Match both spellings when auditing.

## Output Capture

| Rule | Detail |
|---|---|
| stdout | `aliyun` payload only (`skillopt_wrap` prints `SKILLOPT_LAST_OUTPUT`) |
| stderr | `[Wrapper] ...` banner, diagnostic logs, repair messages |
| Exit code | `0` success; `1` usage error (no subcommand); `2` canonical wrapper missing; `64` direct-call guard; otherwise the CLI/API code |
| Large payloads | Project with `jq` before printing; never dump a full page into context |
| Flag handling | `--skillopt-*` / `--harness-*` are consumed by `skillopt_init` before `aliyun` sees the argv; only the no-library fallback has to strip them manually |

Redirect diagnostics separately when capturing:

```bash
./scripts/clickhouse-harness-wrapper.sh DescribeDBInstances --RegionId cn-hangzhou \
  2>harness.err >instances.json
```

## JIT Go SDK (Classic Edition)

Only for Classic Edition instance lifecycle, accounts, whitelist, backup, slow-log and
config calls that the CLI plugin does not expose ([api-sdk-usage.md](api-sdk-usage.md)).

```bash
# Go 1.21+ minimum; 1.24+ for a JIT toolchain
go version
mkdir -p /tmp/aliyun-sdk-workspace && cd /tmp/aliyun-sdk-workspace
go mod init ch-sdk-script
go get github.com/alibabacloud-go/darabonba-openapi/v2/client
go get github.com/alibabacloud-go/tea
go get github.com/alibabacloud-go/clickhouse-20191111/v3/client
```

Client init uses `Endpoint: clickhouse.aliyuncs.com` with
`ALIBABA_CLOUD_ACCESS_KEY_ID` / `ALIBABA_CLOUD_ACCESS_KEY_SECRET` / `ALIBABA_CLOUD_REGION_ID`.
SDK calls are **not** wrapped by the harness — there is no trace for them, so record the request
and response separately. Environment reference:
[execution-environment.md](../../alicloud-skill-generator/references/execution-environment.md).

## Cross-Skill Delegation

| Need | Delegate to | Why |
|---|---|---|
| GCL gate for a write operation | `alicloud-gcl-runner-ops` | Adversarial review before `Create*` / `Modify*` / `Delete*` |
| CMS alarm rules for ClickHouse metrics | `alicloud-cms-ops` | Alarm configuration is CMS-owned (`Namespace acs_clickhouse`) |
| VPC / VSwitch creation | `alicloud-vpc-ops` | `VpcNotFound` / `VswitchNotFound` are upstream failures |
| Cost analysis, monthly bill | `alicloud-billing-ops` | Billing is out of scope here |
| Log ingestion pipeline into ClickHouse | `alicloud-sls-ops` | SLS ships logs; ClickHouse only stores them |
