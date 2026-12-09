# Well-Architected Assessment — ApsaraDB for ClickHouse

## How to Use This Assessment

ClickHouse is a managed OLAP cluster (DBInstance) with two editions whose control surfaces differ:
Enterprise Edition (`2023-05-22`, CLI) and Classic Edition (`2019-11-11`, SDK). Edition is decided
**before** any evidence is collected — a check that uses an Enterprise-only operation against a
Classic instance answers nothing ([core-concepts.md](core-concepts.md), [cli-usage.md](cli-usage.md)).

Run every evidence command through the wrapper, which is read-only safe and traced:

```bash
cd alicloud-clickhouse-ops
./scripts/clickhouse-harness-wrapper.sh DescribeDBInstances --RegionId "{{env.ALIBABA_CLOUD_REGION_ID}}"
./scripts/clickhouse-harness-wrapper.sh DescribeDBInstanceAttribute \
  --RegionId "{{env.ALIBABA_CLOUD_REGION_ID}}" --DBInstanceId "{{user.db_instance_id}}"
```

Score each check `PASS` / `GAP` / `UNKNOWN`; `UNKNOWN` means evidence could not be collected and
must never be reported as a pass. Pillar mapping to [SKILL.md](../SKILL.md): its §2/§3/§4/§5/§6
security, stability, cost, efficiency and performance sections correspond to §2.1/§2.2/§2.4/§2.5/§2.3
here (efficiency is folded into 运营).

---

## §2.1 安全 (Security)

| # | Check | Evidence (read-only) | Pass criterion | Action on GAP |
|---|-------|----------------------|----------------|---------------|
| S1 | Whitelist is scoped, never open | `DescribeSecurityIPList` | No `0.0.0.0/0` in production; CIDR entries only | `ModifySecurityIPList --ModifyMode 1` after approval |
| S2 | Whitelist edits are append-first | GCL trace params | `--ModifyMode 1` used; `0` only for a justified full reset | Re-run append; never overwrite to "fix" a lockout |
| S3 | Account authority is least privilege | `DescribeAccounts` | `Super` only for operators that need DDL/admin | `ModifyAccountAuthority` to narrow `DmlAuthSetting` |
| S4 | Account passwords never surface | Trace/log scan | No password value; rendered as `****` | Rotate the password; scrub the artifact |
| S5 | Credentials never printed | Wrapper log | `ALIBABA_CLOUD_ACCESS_KEY_SECRET` absent; `****` everywhere | Rotate the AK pair |
| S6 | RAM is scoped by role | `Forbidden.RAM` probe with a read-only principal | Audit role reads; write actions denied by design | Narrow to `clickhouse:Describe*` for auditors |
| S7 | CLI/plugin provenance | `aliyun version`, `aliyun plugin list` | `>= 3.3.23`; `aliyun-cli-clickhouse` present | Install the plugin; upgrade the CLI |
| S8 | Every control call is traced | `.runtime/traces/alicloud-clickhouse-ops/` | 100% `invocation.entrypoint = "wrapper"`; `direct` entries triaged | Route the caller back through the wrapper |

Critical: any `GAP` on S1, S2 or S4 fails the security pillar regardless of the rest.

---

## §2.2 稳定 (Stability)

| # | Check | Evidence (read-only) | Pass criterion | Action on GAP |
|---|-------|----------------------|----------------|---------------|
| R1 | Production clusters span zones | `DescribeDBInstanceAttribute` (Enterprise) | `MultiZone` set, `--MultiZone` used at creation | Recreate/migrate with multi-AZ; Classic has no equivalent |
| R2 | Node count is legal | `DescribeDBInstanceAttribute` → `NodeCount` | 2–16 fixed, 4–32 serverless | `ModifyDBInstanceClass` to a valid range |
| R3 | A backup policy exists | `DescribeBackupPolicy` | Policy present with a retention period | `CreateBackupPolicy` / `ModifyBackupPolicy` |
| R4 | Recent backups succeeded | `DescribeBackups` for the last day | At least one `BackupStatus = Success` | Investigate `BackupInProgress` before retrying |
| R5 | Edition matches the intended operation | `DescribeDBInstanceAttribute`; error probe | No `OperationDenied.NotSupportInEdition` | Switch to the edition-appropriate path |
| R6 | No pending task before a write | Status poll before the call | Status stable (`Running`); no `OperationDenied.PendingTask` | Wait and re-poll; never stack writes |
| R7 | Delete is backup-gated | `DescribeBackups` immediately before `DeleteDBInstance` | Verified backup exists and user confirmed | HALT — do not delete |
| R8 | Serverless bounds are explicit | `DescribeDBInstanceAttribute` (serverless) | `NodeScaleMin` / `NodeScaleMax` both set | `ModifyDBInstanceClass` to pin the ceiling |

Expected convergence windows ([SKILL.md](../SKILL.md) state-transition table): create 30s interval /
1800s max; restart, start, stop 10s / 300s; delete 10s / 600s. A poll that exceeds the max wait is a
`GAP`, not a reason to retry the write.

---

## §2.3 性能 (Performance)

| # | Check | Evidence (read-only) | Pass criterion | Action on GAP |
|---|-------|----------------------|----------------|---------------|
| P1 | CPU headroom | CMS `cpu_usage` | `< 80%` sustained 10min | Scale nodes or optimize queries |
| P2 | Memory headroom | CMS `memory_usage` | `< 85%` sustained 10min | Scale up; find memory-heavy queries |
| P3 | Disk headroom | CMS `disk_usage` | `< 80%` sustained 10min | Clean data or raise `--StorageQuota` |
| P4 | I/O saturation | CMS `io_util` | `< 80%` | Spread load across Computing Groups (Enterprise) |
| P5 | Connection pressure | CMS `connection_usage` | `< 80%` sustained 5min | Pool/close application connections |
| P6 | Query failures | CMS `failed_query_count` | `0` per minute | Triage errors; alarm at `> 0` for 60s |
| P7 | Slow queries are understood | `DescribeSlowLogTrend`, `DescribeSlowLogRecords` | Trend at baseline; no unexplained slope | Set `--QueryDurationMs`, review the top records |
| P8 | Runaway queries have an exit | `DescribeProcessList` → `KillProcess` | Long queries identified before killing | Kill only after confirming the process ID |

Evidence:

```bash
aliyun cms DescribeMetricList --Namespace acs_clickhouse --MetricName cpu_usage \
  --Dimensions '{"instanceId":"{{user.db_instance_id}}"}' \
  --StartTime "$(date -u -d '1 hour ago' +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -v-1H +%Y-%m-%dT%H:%M:%SZ 2>/dev/null)" \
  --EndTime "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
./scripts/clickhouse-harness-wrapper.sh DescribeSlowLogTrend \
  --DBInstanceId "{{user.db_instance_id}}" --QueryDurationMs 1000
./scripts/clickhouse-harness-wrapper.sh DescribeProcessList \
  --DBInstanceId "{{user.db_instance_id}}" --RegionId "{{env.ALIBABA_CLOUD_REGION_ID}}"
```

Thresholds and metric semantics are authoritative in [monitoring.md](monitoring.md); the alarm set is
owned by `alicloud-cms-ops`.

---

## §2.4 成本 (Cost)

| # | Check | Evidence (read-only) | Pass criterion | Action on GAP |
|---|-------|----------------------|----------------|---------------|
| C1 | Idle clusters are stopped | `DescribeDBInstances --DBInstanceStatus Stopped` vs usage | Non-prod idle clusters stopped | `StopDBInstance` (pauses compute billing; storage still bills) |
| C2 | Serverless ceiling is deliberate | `NodeScaleMax` | Explicit value tied to budget | `ModifyDBInstanceClass` to lower it |
| C3 | Backups are right-sized | `DescribeBackupPolicy` → retention | Retention matches the recovery objective | `ModifyBackupPolicy`; drop unused policies via `DeleteBackupPolicy` |
| C4 | Instance quota is respected | `DescribeDBInstances` count per region | `< 10` per region | Request a quota increase instead of spreading duplicates |
| C5 | Account/database quotas are not hoarded | `DescribeAccounts`; `DescribeDBInstanceDataSources` | `< 100` accounts, `< 256` databases | Delete unused accounts/databases with confirmation |
| C6 | Storage is not over-provisioned | `DescribeDBInstanceAttribute` storage; max 32000 GB per node | Provisioned ≈ measured `data_usage` plus growth | `ModifyDBInstanceClass` with a reviewed `--StorageQuota` |
| C7 | Billing analysis is routed | Bill / cost report | Monthly review exists | Delegate to `alicloud-billing-ops` / `alicloud-advisor-ops` |

Waste pattern: a stopped cluster is cheap but not free — storage keeps billing. `DeleteDBInstance`
is irreversible and the only true cost exit; it requires a verified backup and explicit confirmation.

---

## §2.5 运营 (Operations)

| # | Check | Evidence (read-only) | Pass criterion | Action on GAP |
|---|-------|----------------------|----------------|---------------|
| O1 | Every write passes GCL | GCL trace (`max_iter=2`) | No `Create*` / `Modify*` / `Delete*` without a rubric pass | Route through `alicloud-gcl-runner-ops` |
| O2 | Alarms exist for the five signals | `aliyun cms DescribeMetricMetaList --Namespace acs_clickhouse`; CMS rule list | CPU, memory, disk, connections, failed queries alarmed | Delegate rule creation to `alicloud-cms-ops` |
| O3 | Config drift is attributable | `DescribeDBInstanceConfigChangeLog` | Every `ModifyDBInstanceConfig` traceable to a change | Reconcile with `DescribeDBInstanceConfig` |
| O4 | Backup runbook is current | `DescribeBackupPolicy` + `DescribeBackups` | Runbook names both calls and the `BackupInProgress` wait | Update the runbook |
| O5 | Ownership is encoded | `ChangeResourceGroup` / `--ResourceGroupId` | Instance sits in the owning team's resource group | Move with `ChangeResourceGroup` after approval |
| O6 | Upgrades are scheduled, not ad hoc | `UpgradeMinorVersion` params | `--SwitchTime` / `--SwitchTimeMode` set inside a window | Reschedule; never upgrade during peak |
| O7 | Incident triage follows a fixed order | [troubleshooting.md](troubleshooting.md) §2 | Status → instances → endpoints → slow log → CMS → process list → backup | Follow the order, do not skip to restart |
| O8 | Boundaries are documented | Delegation tables in [SKILL.md](../SKILL.md) | CMS, VPC, billing, SLS and GCL owners are named | Delegate; this skill does not own them |

Operating rhythm: daily `DescribeDBInstances --DBInstanceStatus Running` and failed-query alarm
review; weekly slow-log review; monthly backup/retention and quota review; quarterly edition and
multi-AZ review.

---

## Cross-Cutting Guidance

### Edition path selection

| Situation | Path | Never |
|---|---|---|
| Serverless, multi-AZ, Computing Groups, start/stop | Enterprise CLI (`2023-05-22`) | Send `StartDBInstance` to Classic |
| Fixed-spec legacy instance | Classic Go SDK (`clickhouse-20191111`) | Send `NodeScaleMin` / `ComputingGroupId` |
| Ambiguous (`CreateDBInstance` exists on both) | Detect edition first | Guess from the operation name |

### Quota and batch limits

| Resource | Limit | Practice |
|---|---|---|
| Nodes per cluster | 16 fixed / 32 serverless | Check `NodeCount` before scaling |
| Storage per node | 32000 GB | Raise in reviewed steps |
| DB instances per region | 10 (soft) | Ticket for more |
| Databases per cluster | 256 | Prune before `CreateDB` |
| Accounts per cluster | 100 | Prune before `CreateAccount` |
| List pages | `--PageNumber` / `--PageSize` | Project fields; do not dump pages into context |

### Assessment Summary Template

| Pillar | Status | Top gap | Next action | Owner |
|--------|--------|---------|-------------|-------|
| 安全 (Security) | PASS / GAP / UNKNOWN | | | |
| 稳定 (Stability) | | | | |
| 性能 (Performance) | | | | |
| 成本 (Cost) | | | | |
| 运营 (Operations) | | | | |

Every `GAP` needs an owner and a date before the assessment closes.

## Related

- [core-concepts.md](core-concepts.md) — editions, states, quotas, hard limits
- [cli-usage.md](cli-usage.md) — Enterprise operation map and parameters
- [api-sdk-usage.md](api-sdk-usage.md) — Classic Edition SDK method map
- [monitoring.md](monitoring.md) — CMS metric IDs, alarm thresholds
- [troubleshooting.md](troubleshooting.md) — error codes and the diagnostic order
- [integration.md](integration.md) — wrapper chain, traces, credential rules
- [rubric.md](rubric.md) — GCL gate for write operations
