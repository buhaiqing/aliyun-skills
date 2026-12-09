<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# Well-Architected Assessment — Cloud Config (配置审计)

## How to Use This Assessment

Cloud Config is a **governance service**, not a workload: there is no compute
to place in multiple zones and no instance type to size. The five pillars still
apply, but the knobs are different — **audit scope, rule inventory, delivery
targets, and retention** replace instance family and capacity.

All evidence commands below are **read-only** and run through the wrapper.
Score each check `PASS` / `GAP` / `UNKNOWN`; `UNKNOWN` means the evidence could
not be collected and must not be reported as a pass.

```bash
cd alicloud-config-ops
./scripts/config-harness-wrapper.sh DescribeConfigurationRecorder
./scripts/config-harness-wrapper.sh DescribeDeliveryChannels
./scripts/config-harness-wrapper.sh GetSupportedResourceTypes
```

---

## §2.1 安全 (Security)

### Checks

| # | Check | Evidence (read-only) | Pass criterion |
|---|-------|----------------------|----------------|
| S1 | Auditors use a read-only policy | RAM policy attached to the audit role; compare against the read-only action list in [troubleshooting.md](troubleshooting.md#ram-permission-reference) | No write `config:` action on the audit principal |
| S2 | Every write is confirmed and gated | GCL trace + explicit user confirmation in the session | `StartConfigurationRecorder`, `StopConfigRules`, `DeleteConfigRules` never run without confirmation |
| S3 | Credentials are never printed | Wrapper trace / logs; `test -n` checks only | Secret appears as `****` everywhere |
| S4 | Service-linked role is intact and minimal | `DescribeConfigurationRecorder` succeeds; RAM role `AliyunServiceRoleForConfig` exists | No `CloudConfigServiceRoleNotExisted`; role not over-permissioned beyond product need |
| S5 | Delivery targets are trusted | `DescribeDeliveryChannels` → `DeliveryChannelTargetArn`, `DeliveryChannelAssumeRoleArn` | Targets are owned/approved buckets, projects, topics; role is `aliyunserviceroleforconfig` |
| S6 | No cross-account delivery outside the RD | Channel target account vs RD membership | `DeliveryChannelAccountNotSupport` never occurs; members cannot self-configure delivery |
| S7 | Monitoring scope is deliberate | Recorder `ResourceTypes` | All-type scope is a conscious decision, or a reviewed custom list |
| S8 | Multi-account duties are separated | Caller identity vs RD management account | Member accounts never receive `RDMemberNoPermission` for admin flows |
| S9 | Delivered data is protected at rest | SLS logstore / OSS bucket encryption and access policy (delegate `alicloud-sls-ops` / `alicloud-oss-ops`) | Encryption on; bucket private; least-privilege readers |
| S10 | Audit read path leaves a trace | `.runtime/traces/` entries with `invocation.entrypoint="wrapper"` | 100% wrapper entrypoint; `direct` entries triaged |

### Evidence

```bash
# Who can do what: list write actions in the audit policy (RAM skill owns the query).
# Config side: prove reads work without write permissions.
./scripts/config-harness-wrapper.sh ListConfigRules --PageSize 1
./scripts/config-harness-wrapper.sh DescribeComplianceSummary

# Delivery trust boundary.
./scripts/config-harness-wrapper.sh DescribeDeliveryChannels \
  | jq -r '.DeliveryChannels[] | "\(.DeliveryChannelType) -> \(.DeliveryChannelTargetArn) via \(.DeliveryChannelAssumeRoleArn)"'
```

### Anti-patterns

- `config:*` on a human auditor identity.
- Sharing one principal for read and destructive operations.
- Delivery to a bucket owned by a team outside the log-archive account.
- Storing AccessKeys in the skill directory or in trace payloads.

---

## §2.2 稳定 (Reliability)

### Checks

| # | Check | Evidence (read-only) | Pass criterion |
|---|-------|----------------------|----------------|
| R1 | Service enabled in every account | `DescribeConfigurationRecorder` per account | `ConfigurationRecorderStatus=REGISTERED` |
| R2 | Scope covers the intended resource types | Recorder `ResourceTypes` vs `GetSupportedResourceTypes` | Every governed type is in scope |
| R3 | Scope changes are treated as changes | Change record / GCL trace | Widening scope is confirmed; team knows history starts when a type enters scope (no retroactive reconstruction — inference from the recording model) |
| R4 | 10-minute window is respected in claims | Incident notes / reports | No per-mutation forensics claimed from Config alone |
| R5 | History retained centrally | `max(captureTime)` in SLS, or OSS object dates | Delivered data covers the required retention beyond product default (10 years) |
| R6 | Delivery has no silent drop | Channel `OversizedDataOSSTargetArn` (2020-09-07) and SLS 1 MB rule | Oversized target set when large configs matter |
| R7 | Snapshot cadence is known | SLS `ConfigurationSnapshot` freshness; `DeliverySnapshotTime` | Expected 2×/day (default 00:00/12:00 UTC+8) |
| R8 | All regions are visible | `GetDiscoveredResourceCounts --GroupByKey Region` | No region unexpectedly absent |
| R9 | Writes are idempotent | `ClientToken` in write calls | Token set; ambiguous outcomes re-read before retry |
| R10 | Rules are not silently disabled | `ListConfigRules --ConfigRuleState INACTIVE` | Every inactive rule has an owner and a reason |
| R11 | Shutdown risk is understood | Runbook | Team knows closing the service + deleting the SLR permanently clears data, rules, and results |

### Evidence

```bash
# R1
./scripts/config-harness-wrapper.sh DescribeConfigurationRecorder \
  | jq -r '.ConfigurationRecorder.ConfigurationRecorderStatus'

# R2/R3
./scripts/config-harness-wrapper.sh DescribeConfigurationRecorder \
  | jq -r '.ConfigurationRecorder.ResourceTypes[]?' | sort

# R8
./scripts/config-harness-wrapper.sh GetDiscoveredResourceCounts \
  --GroupByKey Region \
  | jq -r '.GroupedResourceCounts.GroupedResourceCountList[] | "\(.GroupName)\t\(.ResourceCount)"'

# R10
./scripts/config-harness-wrapper.sh ListConfigRules \
  --ConfigRuleState INACTIVE --PageSize 100 \
  | jq -r '.ConfigRules.ConfigRuleList[] | "\(.ConfigRuleId)\t\(.ConfigRuleName)"'
```

### Failure-oriented design

| Risk | Control |
|------|---------|
| Recorder accidentally disabled | Alert when `ConfigurationRecorderStatus != REGISTERED` |
| Delivery target deleted | Alarm on stale `captureTime`; channel `Status` check |
| Rule fleet disabled during an incident | Change approval + GCL + per-ID validation after batch operations |
| Oversized documents silently dropped | Set `OversizedDataOSSTargetArn` or accept and document the gap |
| Ambiguous write retried twice | `ClientToken` + state read before retry |

---

## §2.3 性能 (Performance)

Cloud Config has no throughput knob; performance means **bounded API usage and
bounded context**.

| # | Check | Evidence | Pass criterion |
|---|-------|----------|----------------|
| P1 | Pages are maximal | Request params | `PageSize=100` |
| P2 | Pagination is sequential | Wrapper trace timing | No parallel page storms |
| P3 | Timelines use `NextToken` correctly | Request params | Token reused only within one resource/window |
| P4 | Large JSON is projected before context | `jq` in command pipeline | No full `configuration` blob injected into the transcript |
| P5 | Evaluation polling is bounded | Poll loop | 5s interval, ≤ 300s, then report "in progress" |
| P6 | Reads are not repeated | Task plan / trace | Each page fetched once per run |
| P7 | SLS analysis is indexed and narrow | SLS query + index config | Index exists; time-bounded queries; no `SELECT *` |
| P8 | Delivery latency is accounted for | Incident timeline | Async delivery not treated as real-time |

### Evidence

```bash
# P1/P4: project only the fields needed.
./scripts/config-harness-wrapper.sh ListDiscoveredResources \
  --PageNumber 1 --PageSize 100 --Regions "{{user.region_id}}" \
  | jq -r '.DiscoveredResourceProfiles.DiscoveredResourceProfileList[]
           | [.ResourceType, .ResourceId, .Region] | @tsv'

# P5: bounded poll.
for i in $(seq 1 60); do
  state=$(./scripts/config-harness-wrapper.sh DescribeConfigRule \
    --ConfigRuleId "{{user.config_rule_id}}" | jq -r '.ConfigRule.ConfigRuleState')
  [ "$state" = "ACTIVE" ] && break
  sleep 5
done
```

> Container note: the 2019-01-08 `ListDiscoveredResources` response wraps the
> list in `DiscoveredResourceProfiles.DiscoveredResourceProfileList`. Confirm
> the container on your first live call instead of assuming a different name.

---

## §2.4 成本 (Cost)

### Billing model (verified)

| Item | Charge |
|------|--------|
| Cloud Config itself | **Free** during public beta for valid accounts (real-name verified, no arrears) |
| Delivery to SLS / OSS / MNS | Charged by the destination service |
| Custom rules based on Function Compute | Charged by Function Compute |
| Managed rules that read CloudMonitor metrics | May consume CloudMonitor data/quota — check the individual rule doc |

### Checks

| # | Check | Evidence | Pass criterion |
|---|-------|----------|----------------|
| C1 | Delivery volume is intentional | Channel content toggles; snapshot cadence | Only required contents are shipped |
| C2 | Storage class matches access pattern | OSS bucket storage class | Standard for hot, IA/Archive for long-term cold copies |
| C3 | SLS retention/indexing is tuned | SLS logstore config | Retention set; indexes only on queried fields |
| C4 | No duplicate channels | Channel count and ARNs | ≤ 5, no two channels to the same target |
| C5 | Rule fleet is right-sized | `ListConfigRules` totals by state/risk | ≤ 200; no orphan/never-used rules |
| C6 | Expensive rule types are reviewed | Rule `Source` / `ManagedRule` | FC-based and CMS-dependent rules have owners and justification |
| C7 | Oversized-file path does not double-store | `OversizedDataOSSTargetArn` | Intentional, with lifecycle policy on the OSS target |

### Evidence

```bash
./scripts/config-harness-wrapper.sh ListConfigRules --PageSize 100 \
  | jq -r '[.ConfigRules.ConfigRuleList[] | .RiskLevel] | group_by(.) | map({risk: .[0], count: length})'

./scripts/config-harness-wrapper.sh DescribeDeliveryChannels \
  | jq -r '.DeliveryChannels | length'
```

### Waste patterns

| Pattern | Detection | Action |
|---------|-----------|--------|
| Snapshotting every resource type into hot SLS | Recorder scope is all types; snapshot content on | Narrow scope or move long-term copies to OSS cold storage |
| Duplicate channels to the same logstore | Same `DeliveryChannelTargetArn` twice | Remove one (write; confirm) |
| Rules created then forgotten | `INACTIVE` or never-evaluated rules | Owner review, then delete with confirmation |
| Custom FC rules for what a managed rule covers | `Source` inspection | Replace with managed rule |
| Indexing the whole configuration blob in SLS | SLS index config | Index only queried fields |

### Right-sizing (governance equivalent)

| Workload concept | Cloud Config equivalent | Guidance |
|------------------|-------------------------|----------|
| Instance family / size | Monitoring scope (resource types) | Smallest scope that satisfies the audit requirement |
| Fleet capacity | Rule count | ≤ 200; retire unused rules |
| Replicas | Delivery channels | One channel per distinct destination; ≤ 5 |
| Storage tier | SLS retention / OSS storage class | Hot for 30–90 days, cold for audit retention |
| Autoscaling | Not applicable | Config is serverless from the customer's perspective |

---

## §2.5 运营 (Operations)

| # | Check | Evidence | Pass criterion |
|---|-------|----------|----------------|
| O1 | Ownership is explicit | RACI / on-call roster | Named owner for recorder, rules, delivery, and account groups |
| O2 | Non-compliance is routed | EventBridge / CMS system-event alarm / SLS alert | High-risk non-compliance reaches on-call within SLA |
| O3 | Delivery health is monitored | Derived signals in [monitoring.md](monitoring.md#derived-health-signals) | Stale-data alarm exists and is tested |
| O4 | Change management covers scope and rules | GCL trace + confirmations | No unapproved scope or rule-state change |
| O5 | Audit evidence is reproducible | `DescribeComplianceSummary` + SLS queries | A reviewer can re-run the same query for the same window |
| O6 | Boundaries are documented | Delegation table | "Who changed it" goes to ActionTrail; permissions to RAM; posture to SAS |
| O7 | Runbooks exist | This skill's references | Recorder-not-REGISTERED and delivery-unreachable runbooks are current |
| O8 | Periodic review cadence | Calendar / tickets | Weekly non-compliance review; monthly scope/rule review; quarterly retention review |

### Evidence

```bash
# O5: reproducible posture snapshot.
./scripts/config-harness-wrapper.sh DescribeComplianceSummary \
  | jq '.ComplianceSummary | {
      rules: .ComplianceSummaryByConfigRule,
      resources: .ComplianceSummaryByResource
    }'

# O2/O3: confirm the event path is enabled (2020-09-07 SDK).
# ListIntegratedService() -> Status for ServiceCode=eventbridge / cms
```

### Operating rhythm

| Cadence | Activity | Output |
|---------|----------|--------|
| Daily | Check delivery freshness and recorder state | Incident if stale / not REGISTERED |
| Weekly | Review new non-compliant high-risk resources | Tickets or remediation decisions |
| Monthly | Review scope, inactive rules, channel count | Change requests |
| Quarterly | Retention, storage class, integration toggles | Cost and governance report |

---

## Cross-Cutting Guidance

### Multi-AZ

Cloud Config itself is a regional managed service — there is **no AZ placement,
AZ failover, or AZ-specific SLA knob** for the customer. AZ-level evidence comes
from the **delivered data**, not from the resource profile (the profile exposes
`Region` only, no AZ field). The SLS change-history payload documents an
`availabilityZone` field; use it when you must prove workload AZ spread, and
delegate workload resilience to the owning product skill (ECS, RDS, SLB).

### Batch guidance

| Operation class | Limit | Practice |
|-----------------|-------|----------|
| Inventory page | `PageSize` 1–100 | Always 100 unless the user asked for a sample |
| Timeline page | `Limit` 1–100 | Use `NextToken`, stop at the requested window |
| Rule ID batch (`StopConfigRules`, `ActiveConfigRules`, `DeleteConfigRules`) | ≤ 20 IDs | Split and report per-ID results |
| Rules per account | 200 | Review before adding |
| Delivery tasks | 5 per account / 5 per account group | Consolidate |
| Account-group members | 200 | Plan membership before creation |
| Rule evaluation | One at a time | Poll; never parallelize writes |

### Assessment Summary Template

| Pillar | Status | Top gap | Next action | Owner |
|--------|--------|---------|-------------|-------|
| 安全 (Security) | PASS / GAP / UNKNOWN | | | |
| 稳定 (Reliability) | | | | |
| 性能 (Performance) | | | | |
| 成本 (Cost) | | | | |
| 运营 (Operations) | | | | |

Scoring rules:

- Any `GAP` on S1–S3 (read-only auditor, confirmation gate, credential
  masking) fails the security pillar regardless of other checks.
- `UNKNOWN` never counts as `PASS`; list the missing evidence explicitly.
- Every `GAP` needs an owner and a date before the assessment is closed.

## Related

- [core-concepts.md](core-concepts.md) — product model, quotas, retention.
- [monitoring.md](monitoring.md) — delivery and event observability.
- [troubleshooting.md](troubleshooting.md) — error codes and HALT/retry.
- [prompt-examples.md](prompt-examples.md) — read-only assessment prompts.
