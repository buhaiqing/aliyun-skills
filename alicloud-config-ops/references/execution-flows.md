# Execution Flows — Alibaba Cloud Cloud Config (配置审计)

Every flow is **Pre-flight → Execute → Validate → Recover**. Never skip
validation. All commands run through the canonical wrapper
(`./scripts/config-harness-wrapper.sh <ApiName> ...`) per `SKILL.md`
§Runtime Rules.

Parameter authority: `aliyun config <Op> --help`. JSON paths:
`SKILL.md` §Centralized JSON Paths. Error taxonomy:
[troubleshooting.md](troubleshooting.md).

Side-effect flows (Operations 4–7) are gated by `SKILL.md`
§Safety Gate (MANDATORY); this file never substitutes for user consent.

---

## Operation 0: Enable the Recorder / Inspect Scope (Side Effect)

`StartConfigurationRecorder` takes **only** `--EnterpriseEdition`. It enables
the recorder with the **default all-resource-type scope**; it does **not**
accept a resource-type list. Changing to a custom scope is the **deprecated**
`PutConfigurationRecorder --ResourceTypes ...` (prefer 2020-09-07
`UpdateConfigurationRecorder` via the JIT SDK). Do not tell the user that
`StartConfigurationRecorder` sets a custom scope.

#### Pre-flight Checks

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Current state | `DescribeConfigurationRecorder` | `ConfigurationRecorderStatus` known | HALT; report the raw status |
| Already registered | same call | `REGISTERED` → nothing to do | Stop; enablement is idempotent but pointless |
| Impact disclosure | Agent | "Enabling starts collection from now; earlier changes are not backfilled; default scope is all supported resource types" stated | Do not proceed |
| Custom scope needed | User intent | If yes → deprecated `PutConfigurationRecorder` (prefer SDK) with a separate confirmation | HALT; do not silently substitute |
| Confirmation | User | Explicit "yes" in this session | ABORT |
| GCL | Rubric | Pass (Safety > 0) | ABORT |

#### CLI Execution

```bash
# Requires explicit user confirmation BEFORE this call.
./scripts/config-harness-wrapper.sh StartConfigurationRecorder
```

#### Validation

```bash
for i in $(seq 1 24); do
  state=$(./scripts/config-harness-wrapper.sh DescribeConfigurationRecorder \
    | jq -r '.ConfigurationRecorder.ConfigurationRecorderStatus')
  [ "$state" = "REGISTERED" ] && break
  sleep 5
done
```

- `REGISTRABLE` before the call means "never enabled"; after the call expect
  `REGISTERED` (bounded 120s poll).
- An accepted call that still reports `REGISTRABLE` is **not** success.
- `BUILDING` / `REBUILDING` means in progress: wait, do not issue writes.

#### Failure Recovery

| Error | Action |
|-------|--------|
| `CloudConfigServiceRoleNotExisted` / `CreateSLRFail` | HALT; create `AliyunServiceRoleForConfig` (console or RAM), then retry once |
| `ProcessIsRunning` | Wait for the in-flight recorder operation; do not parallelize |
| `NoPermission` | HALT; grant `config:StartConfigurationRecorder` |
| `ServiceUnavailable` | Retry after backoff, then HALT with `RequestId` |

---

## Operation 1: Paginated Resource Inventory

#### Pre-flight Checks

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Wrapper | `test -x ./scripts/config-harness-wrapper.sh` | Exit 0 | HALT; restore wrapper |
| Credentials | `test -n "$ALIBABA_CLOUD_ACCESS_KEY_ID"` and secret set | Non-empty | HALT; user configures env |
| Recorder enabled | `DescribeConfigurationRecorder` | `$.ConfigurationRecorder` is present and `REGISTERED` | If `REGISTRABLE`, run Operation 0 with confirmation |
| Resource type | `GetSupportedResourceTypes` | Requested type is present | Correct the spelling; do not guess |
| Page size | User input | 1–100 (default 100) | Clamp and notify |
| Region scope | User input | Explicit region list | Ask once; do not silently use "all" |

#### CLI Execution

```bash
page=1
fetched=0
total=0
while :; do
  page_json=$(./scripts/config-harness-wrapper.sh ListDiscoveredResources \
    --PageNumber "$page" \
    --PageSize 100 \
    --ResourceTypes "ACS::ECS::Instance" \
    --Regions "cn-hangzhou,cn-shanghai")
  echo "$page_json" | jq -c \
    '.DiscoveredResourceProfiles.DiscoveredResourceProfileList[] | {ResourceId, ResourceType, Region, ResourceStatus, ResourceDeleted}'
  count=$(echo "$page_json" | jq '.DiscoveredResourceProfiles.DiscoveredResourceProfileList | length')
  total=$(echo "$page_json" | jq '.DiscoveredResourceProfiles.TotalCount')
  fetched=$((fetched + count))
  [ "$count" -eq 0 ] && break
  [ "$fetched" -ge "$total" ] && break
  page=$((page + 1))
done
echo "fetched=$fetched total=$total" >&2
```

To include deleted resources, repeat with `--ResourceDeleted 0`; the default
(1) returns retained resources only.

#### Validation

- `TotalCount` is stable across pages; accumulated count reaches it.
- Stop on an empty page even if `fetched < total`; report the shortfall.
- Every row has `ResourceId`, `ResourceType`, `Region`; `ResourceDeleted` is
  `0` or `1`.
- The region list in the output is a subset of the requested regions.
- Do not claim "no resources" until at least one page returned successfully.

#### Failure Recovery

| Error | Action |
|-------|--------|
| `NoPermission` | HALT; grant `config:ListDiscoveredResources` and `config:GetSupportedResourceTypes` |
| `Invalid.ResourceTypes.Value` | HALT; verify the resource-type spelling and `PageSize` ≤ 100 |
| `Throttling` | Backoff 1s / 2s / 4s; reduce parallelism, not page size |
| `ServiceUnavailable` | Retry up to 3 times, then HALT with `RequestId` |
| Empty recorder | Do not silently start recording; run Operation 0 with confirmation |

---

## Operation 2: Resource Detail + Configuration Timeline

#### Pre-flight Checks

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Resource identity | From Operation 1 or user | `ResourceId` + `ResourceType` (+ `Region`) | Ask once; do not guess |
| Time window | User input converted to epoch ms | `StartTime < EndTime`; default last 30 days | HALT; fix conversion |
| Page size | User input | `Limit` 1–100 | Clamp |
| Region | User input | Required for timeline | Ask once |

#### CLI Execution

```bash
# Current (or last known) configuration detail.
./scripts/config-harness-wrapper.sh DescribeDiscoveredResource \
  --ResourceId i-bp1example \
  --ResourceType ACS::ECS::Instance \
  --Region cn-hangzhou

# Timeline, following NextToken until exhausted.
START_MS=$(( $(date -u +%s) * 1000 - 2592000000 ))
END_MS=$(( $(date -u +%s) * 1000 ))
token=""
while :; do
  if [ -z "$token" ]; then
    resp=$(./scripts/config-harness-wrapper.sh GetResourceConfigurationTimeline \
      --Region cn-hangzhou \
      --ResourceId i-bp1example \
      --ResourceType ACS::ECS::Instance \
      --StartTime "$START_MS" \
      --EndTime "$END_MS" \
      --Limit 100)
  else
    resp=$(./scripts/config-harness-wrapper.sh GetResourceConfigurationTimeline \
      --Region cn-hangzhou \
      --ResourceId i-bp1example \
      --ResourceType ACS::ECS::Instance \
      --StartTime "$START_MS" \
      --EndTime "$END_MS" \
      --Limit 100 \
      --NextToken "$token")
  fi
  echo "$resp" | jq -c \
    '.ResourceConfigurationTimeline.ConfigurationList[] | {CaptureTime, ConfigurationDiff, ResourceEventType}'
  token=$(echo "$resp" | jq -r '.ResourceConfigurationTimeline.NextToken // empty')
  [ -z "$token" ] && break
done
```

`GetResourceComplianceTimeline` has the same parameter shape (its list is
`ComplianceList[]`), so the same loop applies with the operation and container
swapped.

#### Validation

- `CaptureTime` is non-decreasing; entries fall inside the requested window.
- `NextToken` changes on every page and eventually becomes empty.
- A deleted resource (`ResourceDeleted=0`) may still return historical
  timeline entries; do not treat that as a live resource.
- An empty `Configuration` is not proof of "no change" — check `ConfigurationDiff`.
- The 10-minute recording window means rapid change/revert cycles may be absent;
  state this limitation when the user expects every mutation.

#### Failure Recovery

| Error | Action |
|-------|--------|
| `NoPermission` | HALT; grant `config:DescribeDiscoveredResource` / `config:GetResourceConfigurationTimeline` |
| `Invalid.region.Value` | HALT; confirm `--Region`, and that `StartTime`/`EndTime` are epoch milliseconds |
| `ServiceUnavailable` | Retry with backoff; preserve `NextToken` only for the same resource/window |
| Repeated `NextToken` | HALT; report possible pagination loop with `RequestId` |

---

## Operation 3: Rule List/Detail + Compliance Summary

#### Pre-flight Checks

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Rule ID (optional) | User input or `ListConfigRules` | `cr-...` | Ask once |
| Compliance filter (optional) | User input | Accepted `ComplianceType` value | Verify enum with `--help` |
| Page size | User input | 1–100 | Clamp |
| API version | Product context | Compliance-pack **listing** is 2020-09-07 SDK only | Do not call a non-existent CLI op |

#### CLI Execution

```bash
# Rule inventory (optionally filter by state, risk, or compliance pack).
./scripts/config-harness-wrapper.sh ListConfigRules \
  --PageSize 100 \
  --ConfigRuleState ACTIVE

# Rule detail.
./scripts/config-harness-wrapper.sh DescribeConfigRule \
  --ConfigRuleId cr-xxxxxxxx

# Compliance counts for the account, and for one resource.
./scripts/config-harness-wrapper.sh DescribeCompliance \
  --ComplianceType NON_COMPLIANT

./scripts/config-harness-wrapper.sh DescribeCompliance \
  --ResourceType ACS::ECS::Instance \
  --ResourceId i-bp1example \
  --ComplianceType NON_COMPLIANT

./scripts/config-harness-wrapper.sh DescribeComplianceSummary

# Evaluation results (paginated).
./scripts/config-harness-wrapper.sh DescribeEvaluationResults \
  --ConfigRuleId cr-xxxxxxxx \
  --ComplianceType NON_COMPLIANT \
  --PageNumber 1 \
  --PageSize 100
```

> **Compliance packs:** `ListCompliancePacks` and `CreateCompliancePack` are
> **2020-09-07 SDK/OpenAPI only** — there is no `aliyun config` command for
> them. The CLI accepts `--CompliancePackId` on `ListConfigRules` and
> `StartConfigRuleEvaluation` when the ID is already known.
>
> `DescribeCompliance --ConfigRuleId` without `--ResourceType` + `--ResourceId`
> is ignored by the API; always pair the rule dimension with the resource
> dimension.

#### Validation

- `ConfigRuleState` is one of `ACTIVE`, `EVALUATING`, `INACTIVE`.
- Rule IDs are unique; `TotalCount` matches the accumulated rows.
- `Compliances[]` buckets add up to at most `TotalCount`; an empty
  `Compliances` array means "no result", not "compliant".
- An `EVALUATING` rule means results are in flight; do not report a final
  verdict until it returns to `ACTIVE`.

#### Failure Recovery

| Error | Action |
|-------|--------|
| `ConfigRuleNotExists` | Refresh `ListConfigRules`; HALT if the ID is still absent |
| `NoPermission` | HALT; grant `config:ListConfigRules`, `config:DescribeConfigRule`, `config:DescribeCompliance*` |
| `Invalid.ConfigRuleId.Value` | HALT; re-check the rule ID, the `ComplianceType` enum, and page bounds |
| `Throttling` | Backoff; do not fan out rule-detail calls in parallel |

---

## Operation 4: One-Shot Rule Evaluation (Side Effect)

#### Pre-flight Checks

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Target | User input | Exactly one of `--ConfigRuleId` or `--CompliancePackId` | HALT; the API requires one, not both |
| Rule state | `DescribeConfigRule` | `ACTIVE` (not already `EVALUATING`) | Wait or HALT; never start a duplicate evaluation |
| Impact disclosure | Agent | Rule name, scope, risk, and "this writes evaluation results" stated | Do not proceed |
| Confirmation | User | Explicit "yes" in this session | ABORT |
| GCL | Rubric | Pass (Safety > 0) | ABORT |

#### CLI Execution

```bash
# Requires explicit user confirmation BEFORE this call.
./scripts/config-harness-wrapper.sh StartConfigRuleEvaluation \
  --ConfigRuleId cr-xxxxxxxx
```

#### Validation

```bash
# Bounded poll: 5s interval, 300s maximum.
for i in $(seq 1 60); do
  state=$(./scripts/config-harness-wrapper.sh DescribeConfigRule \
    --ConfigRuleId cr-xxxxxxxx | jq -r '.ConfigRule.ConfigRuleState')
  [ "$state" = "ACTIVE" ] && break
  sleep 5
done
```

- If the rule was already `ACTIVE` before the call, do not treat that as
  completion; confirm fresh results via `DescribeEvaluationResults` or the
  evaluation timestamp.
- Report "evaluation in progress" rather than "compliant/non-compliant" when
  no new result is observable.
- A write call that returns `ProcessIsRunning` is **not** a success.

#### Failure Recovery

| Error | Action |
|-------|--------|
| `ConfigRuleNotExists` | Rule ID not found; re-list before retrying |
| `ProcessIsRunning` | Wait for the current evaluation; do not retry in parallel |
| `ConfigRuleStatusNotActive` | Rule is not active; enable it via Operation 5 with confirmation, then retry |
| `ConfigRuleStatusNotInActive` | Wrong lifecycle state for this operation; HALT and re-read the rule |
| `NoPermission` | HALT; grant `config:StartConfigRuleEvaluation` |
| `ServiceUnavailable` | Retry once after backoff; if still failing, report in-progress |

---

## Operation 5: Enable / Disable Rules (Side Effect)

#### Pre-flight Checks

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Rule IDs | User input | ≤ 20 IDs, comma-separated | Split into batches; never invent IDs |
| Current states | `DescribeConfigRule` per ID | Known before change | HALT if any ID is unknown |
| Impact disclosure | Agent | Monitoring gap (stop) or resumed evaluation (enable) stated | Do not proceed |
| Confirmation | User | Explicit "yes" for the exact ID list | ABORT |
| GCL | Rubric | Pass (Safety > 0) | ABORT |

#### CLI Execution

```bash
# Disable rules. Requires confirmation.
./scripts/config-harness-wrapper.sh StopConfigRules \
  --ConfigRuleIds "cr-xxxx,cr-yyyy"

# Enable rules. Requires confirmation.
# NOTE: ActiveConfigRules is deprecated in 2019-01-08; enablement moved to the
# 2020-09-07 API (SDK). Use the CLI form only when the SDK path is unavailable,
# and record that reason.
./scripts/config-harness-wrapper.sh ActiveConfigRules \
  --ConfigRuleIds "cr-xxxx,cr-yyyy"
```

#### Validation

- Re-read each ID with `DescribeConfigRule`; stop → `INACTIVE`, enable →
  `ACTIVE`.
- Batch calls may partially succeed; report per-ID state, never a single
  "done".
- The request accepts at most 20 IDs (`Invalid.ConfigRuleIds.SizeExceed`).

#### Failure Recovery

| Error | Action |
|-------|--------|
| `ConfigRuleStatusNotActive` | The stop target is not active; re-read state and report no-op |
| `ConfigRuleStatusNotInActive` | The enable target is not inactive; re-read state and report no-op |
| `Invalid.ConfigRuleIds.SizeExceed` | Split into batches of ≤ 20 |
| `NoPermission` | HALT; grant `config:StopConfigRules` / `config:ActiveConfigRules` |
| Partial batch failure | Re-list every ID; report changed / unchanged / missing explicitly |

---

## Operation 6: Delete Rules (Destructive)

#### Pre-flight Checks

| Check | Method | Expected | On Failure |
|-------|--------|----------|------------|
| Rule IDs | User input + `DescribeConfigRule` | Exact, existing IDs; ≤ 20 | HALT; never infer IDs |
| Rule state | `DescribeConfigRule` | Prefer `INACTIVE`; active rules are high risk | Stop first (Operation 5) or require explicit risk acceptance |
| Compliance-pack membership | `ListConfigRules --CompliancePackId <id>` (known pack) or 2020-09-07 `GetCompliancePack` (SDK) | Rule is not required by a pack | HALT; removing a pack-managed rule is a governance change |
| History impact | Agent | "Evaluation history is deleted with the rule" stated | Do not proceed |
| First confirmation | User | Enumerated IDs/names acknowledged | ABORT |
| Second confirmation | User | User types `DELETE <rule-id>` for each batch | ABORT |
| GCL | Rubric | Pass; `Safety = 0` → ABORT | ABORT |

#### CLI Execution

```bash
# DESTRUCTIVE — double confirmation and GCL are mandatory before this line.
./scripts/config-harness-wrapper.sh DeleteConfigRules \
  --ConfigRuleIds "cr-xxxx,cr-yyyy"
```

#### Validation

- `DescribeConfigRule` for each ID returns `ConfigRuleNotExists`.
- `ListConfigRules` no longer contains any deleted ID.
- A batch may partially succeed; report each ID as deleted or still present.
- Never report completion from the delete response alone.

#### Failure Recovery

| Error | Action |
|-------|--------|
| `ConfigRuleNotExists` | Already absent; report idempotent success for that ID |
| `ConfigRuleCanNotDelete` | HALT; rule state or compliance-pack membership blocks deletion — do not force it |
| `Invalid.ConfigRuleIds.SizeExceed` | Split into batches of ≤ 20 |
| `NoPermission` | HALT; grant `config:DeleteConfigRules` |
| Partial batch | Re-list all IDs and report the exact remaining set; do not retry blindly |
| `ServiceUnavailable` | Re-list before retrying; the previous attempt may have applied |

---

## Operating Rules

- **Read-only first.** Inventory, detail, timeline, and compliance reads carry
  no risk; exhaust them before proposing any write.
- **State the audit window.** "All time" is not a valid default; timelines
  default to 30 days and must be widened explicitly.
- **Treat monitoring scope as a change.** `StartConfigurationRecorder` is not a
  read; changes are not backfilled, so widening scope today does not explain
  last month.
- **Respect the 10-minute window.** Do not promise per-mutation forensics from
  Cloud Config; pair with ActionTrail when the question is "who changed this".
- **Paginate sequentially.** `PageSize=100`, one page at a time; parallel page
  storms trigger `Throttling`.
- **Use `NextToken` only within one resource/window.** Never reuse a token
  across resources or time ranges.
- **Keep rule batches ≤ 20.** This is an API limit, not a preference.
