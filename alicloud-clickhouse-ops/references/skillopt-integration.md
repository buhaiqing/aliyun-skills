# Runtime Harness Integration for alicloud-clickhouse-ops

This skill uses the **shared overlay pattern**: `scripts/harness-lib.sh` (canonical; legacy
`skillopt-lib.sh` fallback) layers ClickHouse repair policy on top of the shared core in
[`alicloud-runtime-harness-ops`](../../alicloud-runtime-harness-ops/SKILL.md).

What the harness wrapper adds on every `aliyun clickhouse` call:

- Wrapper-first enforcement (`require_skillopt_wrapper`, exit `64` on a direct call)
- Local trace under `.runtime/traces/alicloud-clickhouse-ops/`, optional Langfuse mirror
- Retry with backoff and the product repair policy below
- Optional parameter optimization driven by the runtime error rate
- Optional circuit breaker (off by default)

The layer is **opt-in**: `SKILLOPT_ENABLED` defaults to `false`. With it unset the wrapper still
traces and still enforces the wrapper rule, but performs a single execution with no repair.

## Self-Repair Capabilities

Applied only to `Describe*` / `List*` / `Get*` / `Query*` / `ExecuteQuery` / `Search*` / `Check*`
actions. Mutating actions are never retried or rewritten.

1. **Throttling** (`Throttling` / `Throttling.User`) — retries after the backoff steps
   (`SKILLOPT_BACKOFF`, default `1 2 4`), adding `--Period 300` when the call has none.
2. **Invalid parameters** (`InvalidParameter*`, `MissingParameter*`) — completes a missing
   `--RegionId` from `ALIBABA_CLOUD_REGION_ID`, and rewrites `--StartTime` to 14 days ago on a
   retention/time-range error.
3. **Resource not found** (`ResourceNotFound`) — probes a `cc-` instance ID with
   `DescribeDBInstances` and retries once if the instance exists.
4. **Permission errors** (`Forbidden` / `NoPermission`) — logs the `clickhouse:*` RAM hint; no retry.
5. **Connection failures** (`ConnectionTimeout` / `ConnectTimeout`) — adds `--Timeout 30` when
   absent and retries once.
6. **Quota exceeded** (`QuotaExceeded`) — notify only; the instance quota is raised by ticket.

Retry budget comes from `SKILLOPT_RETRIES` (default `3`) and is raised to at most `6` when the
recorded `error_rate` exceeds `5`. The circuit breaker (`SKILLOPT_CB_ENABLED`, threshold `5`,
cooldown `60s`) is disabled by default.

## Usage

### Canonical wrapper

```bash
cd alicloud-clickhouse-ops
./scripts/clickhouse-harness-wrapper.sh DescribeDBInstances --RegionId cn-hangzhou
```

Enable the repair layer explicitly:

```bash
./scripts/clickhouse-harness-wrapper.sh DescribeDBInstanceAttribute \
  --RegionId cn-hangzhou --DBInstanceId cc-bp1xxxxxxxxxx \
  --skillopt-enable --skillopt-retries 3
```

### Legacy wrapper

```bash
./scripts/clickhouse-skillopt-wrapper.sh DescribeDBInstances --RegionId cn-hangzhou
```

It only `exec`s the canonical wrapper; use it for compatibility, not for new flows.

### Flags accepted in the argument list

| Flag | Effect |
|---|---|
| `--skillopt-enable` / `--harness-enable` | Enable repair and optimization for this call |
| `--skillopt-disable` / `--harness-disable` | Disable them for this call |
| `--skillopt-retries N` | Retry budget |
| `--skillopt-backoff "1 2 4"` | Backoff steps in seconds |
| `--skillopt-log-file PATH` | Override the diagnostic log path |
| `--skillopt-session-id ID` | Correlate this trace with a parent session |
| `--skillopt-langfuse-enable` / `--skillopt-langfuse-disable` | Toggle the Langfuse mirror |
| `--skillopt-cb-enable` / `--skillopt-cb-disable` / `--skillopt-cb-threshold N` / `--skillopt-cb-cooldown N` | Circuit-breaker controls |

Flags are consumed by `skillopt_init`, so they never reach `aliyun`. The legacy
`--harness-*` spellings are accepted as aliases.

## Langfuse Tracing

Local tracing is always on: one JSON trace per wrapper invocation under
`.runtime/traces/alicloud-clickhouse-ops/`. When `SKILLOPT_LANGFUSE_ENABLED=true`, the same trace is
mirrored to Langfuse over HTTP.

### Configuration

| Variable | Description |
|---|---|
| `SKILLOPT_LANGFUSE_ENABLED` | Enable the mirror (`true` / `false`) |
| `LANGFUSE_HOST` | Langfuse server URL |
| `LANGFUSE_PUBLIC_KEY` | Langfuse public key |
| `LANGFUSE_SECRET_KEY` | Langfuse secret key |

`skillopt_init` validates the credentials at startup and fails the call (`return 1`) if any of the
three is missing; `SKILLOPT_LANGFUSE_SKIP_VALIDATE=1` skips the probe.

### What Gets Traced

- **Session**: one per agent conversation, from `SKILLOPT_SESSION_ID`, an IDE session variable, or a workdir/date fallback
- **Trace**: one per wrapper invocation (`skill` + `product` + `action`), with the `invocation` block
- **Spans**: optimization, execution (`<product>.<action>`), and repair spans
- **Metadata**: `resource_dimensions`, `missing_dimensions`, `warning`, `suggestion`, error codes, `llm_usage`

### Verification

```bash
cd alicloud-clickhouse-ops
source ../.env
export ALIBABA_CLOUD_ACCESS_KEY_ID ALIBABA_CLOUD_ACCESS_KEY_SECRET ALIBABA_CLOUD_REGION_ID
export SKILLOPT_LANGFUSE_ENABLED=true LANGFUSE_HOST LANGFUSE_PUBLIC_KEY LANGFUSE_SECRET_KEY
./scripts/clickhouse-harness-wrapper.sh DescribeDBInstances --RegionId cn-hangzhou

# Local trace must exist and carry invocation.entrypoint = "wrapper"
ls -lt ../.runtime/traces/alicloud-clickhouse-ops/ | head -3
jq '.invocation' ../.runtime/traces/alicloud-clickhouse-ops/trace-*.json | tail -8
```

## Reference

- [scripts/clickhouse-harness-wrapper.sh](../scripts/clickhouse-harness-wrapper.sh) — canonical entry point
- [scripts/clickhouse-skillopt-wrapper.sh](../scripts/clickhouse-skillopt-wrapper.sh) — legacy delegate
- [scripts/harness-lib.sh](../scripts/harness-lib.sh) — ClickHouse repair policy and labels
- [integration.md](integration.md) — environment, wrapper chain, traces, output capture
- [Runtime Harness integration guide](../../docs/harness-integration-guide.md)
- [Runtime Harness glossary](../../docs/runtime-harness-glossary.md)
- See also [Microsoft SkillOpt](https://github.com/microsoft/SkillOpt) — offline skill-document training, orthogonal to Runtime Harness
