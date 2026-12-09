# Runtime Harness Integration for alicloud-actiontrail-ops

This skill uses the **shared overlay pattern**: `scripts/harness-lib.sh` (canonical;
legacy `skillopt-lib.sh` symlink) sources
[`alicloud-runtime-harness-ops`](../../alicloud-runtime-harness-ops/SKILL.md).

## Self-Repair Capabilities

Repair is applied **only to read-only operations** (`skillopt_is_readonly_action`
→ `Describe*`/`List*`/`Get*`/`Query*`/`Search*`/`Check*` **and** ActionTrail's
`Lookup*`). Mutating operations (`CreateTrail`, `StartLogging`, `StopLogging`,
`UpdateTrail`, `DeleteTrail`, `EnableInsight`, `PutDataEventSelector`, …) are never
silently retried.

| # | Error family | Action |
|---|--------------|--------|
| 1 | `Throttling` / `Throttling.User` | Exponential backoff (`SKILLOPT_BACKOFF`), then retry unchanged |
| 2 | `AnalysisTimeRangeExceeded` (7d), `InvalidParameterDateOutOfRange` (30d), `InvalidParameterStartTimeOutOfDate` (90d), `InvalidTimeRangeException`, `InvalidParameterStartTime`, `InvalidParameterEndTime`, `LookupEventsParameterError` | Re-anchors `--StartTime` to `--EndTime` − window (never to "now"), keeping the requested end of range |
| 3 | `InvalidParameterValue` / `InvalidParameterCombination` / `InvalidQueryParameter` / `InvalidLookupAttributesException` | Re-serializes `--EventSelectors` / `--InsightSelectors` JSON |
| 4 | `TrailNotFoundException` (ActionTrail's only not-found code) | Probes `DescribeTrails --NameList <trail>`; retries once only if the trail is visible |
| 5 | `Forbidden` / `NoPermission` | Prints the required ActionTrail RAM policy hint |
| 6 | `NeedServiceLinkedRole` / `Need*RamAuthorize` / `Insufficient*PolicyException` | Prints the delivery-permission hint (console enable / service-role grant) |
| 7 | `ConnectionTimeout` / `ConnectTimeout` / `InternalError` / `ServiceUnavailable` | Retries once, unchanged |
| 8 | `MaximumNumberOfTrailsExceededException` / `MaximumNumberOfDeliveryHistoryJobsExceededException` / `MaximumNumberOfOrganizationTrailExceeded` | Reports the quota; no retry |

> **Repair never injects flags.** `--Period`, `--Timeout`, and `--RegionId` are not
> ActionTrail CLI parameters (`aliyun` 3.3.23 rejects the first two with exit 2), so
> every retry reuses the original parameter list or edits existing values only.
>
> **Error-code extraction** is a product overlay: the shared core matches
> `Error code: X`, while the CLI prints `ErrorCode: X` — without the overlay repair
> would never fire. CLI-side `'--X' is not a valid parameter or flag` (exit 2) has no
> error code and is never repaired; it means the command disagrees with
> `aliyun actiontrail <Api> --help`.

## Usage

### Wrapper Script (canonical)

```bash
cd alicloud-actiontrail-ops
./scripts/actiontrail-harness-wrapper.sh DescribeTrails
./scripts/actiontrail-harness-wrapper.sh LookupEvents \
  --LookupAttribute.1.Key ServiceName --LookupAttribute.1.Value Ecs --MaxResults 10
```

`--skillopt-*` / `--harness-*` flags are consumed by the wrapper and **never** passed
to the native CLI (the native CLI rejects them: `'--skillopt-enable' is not a valid
parameter or flag`). With the wrapper loaded, enabling is via env
(`SKILLOPT_ENABLED=true`) — the wrapper strips the flags regardless.

### Direct Command

Only when the wrapper is missing:

```bash
aliyun actiontrail DescribeTrails
```

## Langfuse Tracing

When `SKILLOPT_LANGFUSE_ENABLED=true`, all wrapper executions are automatically traced to Langfuse.

### Configuration

| Variable | Description | Example |
|----------|-------------|---------|
| `SKILLOPT_LANGFUSE_ENABLED` | Enable/disable Langfuse tracing | `true` |
| `LANGFUSE_HOST` | Langfuse server URL | `https://hai-langfuse-int.hd123.com` |
| `LANGFUSE_PUBLIC_KEY` | Langfuse public key | `pk-lf-...` |
| `LANGFUSE_SECRET_KEY` | Langfuse secret key | `sk-lf-...` |

### What Gets Traced

- **Session**: One session per agent conversation (auto-generated or explicit via `--harness-session-id`)
- **Trace**: One trace per wrapper invocation (skill name + product + action)
- **Spans**: Optimization, execution, and repair spans within each trace
- **Metadata**: Resource dimensions, execution path, error codes

### Verification

```bash
# Run wrapper with Langfuse enabled
source .env
export ALIBABA_CLOUD_ACCESS_KEY_ID ALIBABA_CLOUD_ACCESS_KEY_SECRET ALIBABA_CLOUD_REGION_ID
export SKILLOPT_LANGFUSE_ENABLED=true LANGFUSE_HOST LANGFUSE_PUBLIC_KEY LANGFUSE_SECRET_KEY
./scripts/actiontrail-harness-wrapper.sh DescribeTrails

# Check local trace
ls -lt .runtime/traces/alicloud-actiontrail-ops/ | head -3

# Verify in Langfuse UI
# Navigate to https://hai-langfuse-int.hd123.com → Sessions → skill:alicloud-actiontrail-ops
```

## Reference

- [Runtime Harness integration guide](../../docs/harness-integration-guide.md)
- [Runtime Harness glossary](../../docs/runtime-harness-glossary.md)
- See also [Microsoft SkillOpt](https://github.com/microsoft/SkillOpt) — offline skill-document training, orthogonal to Runtime Harness