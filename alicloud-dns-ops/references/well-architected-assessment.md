# Well-Architected Assessment — Alibaba Cloud DNS (云解析 DNS)

## How to Use This Assessment

DNS is **global traffic control**: a wrong record does not degrade a workload, it
removes it from the internet until every resolver's TTL expires. The five
pillars apply, but the knobs are different from compute — **record inventory, NS
delegation, TTL discipline, health-check/failover wiring, and the confirmation
gate on destructive operations** replace instance family and capacity.

All evidence commands are **read-only** and run through the wrapper. Score each
check `PASS` / `GAP` / `UNKNOWN`; `UNKNOWN` means evidence could not be
collected and must not be reported as a pass.

```bash
cd alicloud-dns-ops
./scripts/dns-harness-wrapper.sh alidns DescribeDomains --PageNumber 1 --PageSize 10
./scripts/dns-harness-wrapper.sh alidns DescribeDomainInfo --DomainName "example.com"
./scripts/dns-harness-wrapper.sh alidns DescribeDnssecStatus --DomainName "example.com"
```

---

## §2.1 安全 (Security)

| # | Check | Evidence (read-only) | Expected | Action on mismatch |
|---|-------|----------------------|----------|--------------------|
| S1 | Domain is actually managed by this account | `DescribeDomainInfo --DomainName` | Domain object returned | `DomainNotExists` → add the domain or stop and verify ownership with the registrar |
| S2 | NS delegation points at Alibaba Cloud | `dig NS example.com @a.gtld-servers.net` | `ns1.alidns.com`, `ns2.alidns.com` | Do not write records; fix NS at the registrar (CRITICAL, see [dns-safety.md](dns-safety.md)) |
| S3 | DNSSEC enabled on production domains | `DescribeDnssecStatus`; `dig +dnssec ...`; `dig DS example.com @a.gtld-servers.net` | Signed answer; DS present at registrar | Enable with confirmation; verify DS before declaring done |
| S4 | Least-privilege DNS access | `aliyun ram GetUserPolicy --UserName <user> --PolicyName "AliyunDNSFullAccess"` (delegate `alicloud-ram-ops`) | No write `alidns:`/`pvtz:` action on readers | Revoke, enable MFA (dns-safety §Access Control) |
| S5 | Changes are auditable | ActionTrail coverage (delegate `alicloud-actiontrail-ops`) | Every DNS change visible; ≥ 90 days retained | Enable trail; treat gap as a finding |
| S6 | Query logging is on | `DescribeDnsLogs --DomainName --StartDate --EndDate` | Records returned for the window | Enable logs; without them hijack triage is blind |
| S7 | Every destructive write is confirmed | GCL trace / session record | Explicit user confirmation present before execution | HALT — no confirmation means no execution |
| S8 | Credentials never printed | Wrapper logs / traces | Secret rendered as `****` | Rotate the key; fix the logging path |
| S9 | PrivateZone is scoped to intended VPCs | `DescribeZoneVpcList --ZoneId` | Only approved VPC IDs | Unbind the foreign VPC after confirmation |

## §2.2 稳定 (Reliability)

| # | Check | Evidence (read-only) | Expected | Action on mismatch |
|---|-------|----------------------|----------|--------------------|
| R1 | Written record reaches target state | `DescribeDomainRecords --DomainName --Status "ENABLE"` | Record present and enabled | Poll 10s up to 60s, then roll back |
| R2 | Resolution is consistent across resolvers | `dig A www.example.com @ns1.alidns.com` / `@ns2.alidns.com` / `@8.8.8.8` / `@1.1.1.1` | Same answer | Suspect stale TTL or line routing; re-check after TTL |
| R3 | TTL matches environment | `dig +ttlid A ... @ns1.alidns.com` | Prod 300-600s, dev 60-120s, emergency 60s | Reset TTL before the next change window |
| R4 | No record-type conflicts | `DescribeDomainRecords --RRKeyWord www --TypeKeyWord A` and `--TypeKeyWord CNAME` | CNAME never coexists with A/AAAA/MX/NS | Remove the conflicting record (destructive, confirm) |
| R5 | Critical endpoints have health checks | `DescribeGtmAddressPool --PoolId` | Probe type/interval/port configured | Configure `--HealthCheckConfig`, then retest |
| R6 | Failover is wired and known | `DescribeGtmInstanceStatus --InstanceId` | Strategy `AUTO` for automated recovery | Schedule a failover test with confirmation; keep manual runbook |
| R7 | Configuration is backed up before change | `DescribeDomainRecords --PageSize 100 > dns-backup-$(date +%Y%m%d).json` | Snapshot exists for the domain and zones | Take the snapshot before executing any write |
| R8 | Rollback path exists and is current | [dns-safety.md](dns-safety.md) §Rollback Procedures | Record/domain/NS/GTM rollback steps named | Write the rollback into the change ticket |
| R9 | Propagation delay is in the change plan | Change window vs TTL | Plan allows the full TTL (standard records up to 24h) | Reduce TTL to 60s ahead of the window |

## §2.3 性能 (Performance)

| # | Check | Evidence | Expected | Action on mismatch |
|---|-------|----------|----------|--------------------|
| P1 | Resolution latency within budget | `dig A www.example.com @ns1.alidns.com \| grep "Query time"` | < 500ms warning, < 2000ms critical | Check routing/TTL; escalate if sustained |
| P2 | TTL balances freshness and cache hit rate | `dig +ttlid` per record class | Matches the table in [core-concepts.md](core-concepts.md) §TTL Guidelines | Retune record by record |
| P3 | Bulk reads are page-maximal | `--PageSize 100` on inventory reads | One read per page, no repeats | Reduce `PageSize`, re-run — never fan out parallel pages |
| P4 | Global services use line routing | `DescribeLines --DomainName` vs record set | Lines exist for the served regions/ISPs | Add line-scoped records via `AddRecord --Line` |
| P5 | High query volume is explained | `DescribeDnsRealTimeQps`; `DescribeDomainStatistics` | Within 10x baseline | Investigate at >10x, page at >100x |
| P6 | Caching is used where allowed | Application/resolver config | Local cache configured | Add caching; DNS is not a request-rate limiter |

## §2.4 成本 (Cost)

This skill documents **no pricing model**. Do not assert charges; mark cost
items `UNKNOWN` unless the account's billing data says otherwise.

| # | Check | Evidence | Expected | Action on mismatch |
|---|-------|----------|----------|--------------------|
| C1 | Query volume is understood | `DescribeDomainStatistics` for the window | Trend stable; spikes correlate with a launch or an attack | Explain >10x; treat >100x as incident |
| C2 | Record inventory has owners | `DescribeDomainRecords --DomainName --PageSize 100` | Every record maps to a workload | Retire orphans after confirmation |
| C3 | GTM instances and pools are live | `DescribeGtmInstanceStatus`, `DescribeGtmAddressPool` | Each maps to a served service | Remove unused pools after confirmation |
| C4 | Log queries stay narrow | `DescribeDnsLogs --StartDate --EndDate` | Window matches the investigation | Narrow the window; widen only for incidents |
| C5 | DNSSEC/GTM assets are deliberate | `DescribeDnssecStatus`, GTM inventory | Enabled only where required | Record the justification or disable with confirmation |

## §2.5 运营 (Operations)

| # | Check | Evidence | Expected | Action on mismatch |
|---|-------|----------|----------|--------------------|
| O1 | Ownership is explicit | RACI / on-call roster | Named owner per domain and PrivateZone | Assign before the next change |
| O2 | Alert thresholds are set | Monitoring config (delegate `alicloud-cms-ops`) | See metric table below | Create the missing alarm |
| O3 | Change flow is followed | GCL trace + ticket | Review, approve, execute, verify, document | Block the change; restart the flow |
| O4 | Post-change validation runs | Record state re-read within 60s | Matches expected transition table | Roll back per runbook |
| O5 | Audit cadence is real | ActionTrail review notes | Monthly config review, quarterly security audit | Schedule and record the review |
| O6 | Escalation path is known | [troubleshooting.md](troubleshooting.md) §Escalation Procedures | L1-L4 contacts current | Update the roster |
| O7 | Access reviews happen | RAM review output | No stale DNS admin principals | Revoke, enable MFA |

### Metrics and thresholds

| Metric | Warning | Critical |
|--------|---------|----------|
| DNS Query Volume | > 10x normal | > 100x normal |
| DNS Response Time | > 500ms | > 2000ms |
| Health Check Failures | > 3 consecutive | > 10 consecutive |
| GTM Failover Events | Any | Any |
| DNSSEC Validation Errors | Any | Any |

---

## Cross-Cutting Guidance

### Destructive surface and the confirmation gate

These operations are irreversible or take traffic away, and are the reason this
skill has a safety reference at all:

| Operation | Risk | Impact window | Required before execution |
|-----------|------|---------------|--------------------------|
| `DeleteDomain` | CRITICAL | Permanent | Zone-file backup, dependency check, explicit confirmation |
| `DeleteDomainRecord` | HIGH | Until TTL expires | Record backup, health-check review, explicit confirmation |
| `UpdateDomainRecord` (NS/SOA) | CRITICAL / HIGH | Until TTL expires | New NS/SOA validated, resolution tested, confirmation |
| `EnableDnssec` / `DisableDnssec` | HIGH | Until propagation | DS records verified at registrar, confirmation |
| `SwitchGtmFailoverAddressPool` | HIGH | Until manual revert | Primary recovery verified, confirmation |
| `DeleteZone` / `DeleteZoneRecord` / `UnbindZoneVpc` | Destructive (not itemised in the dns-safety risk table) | Permanent / until re-bind | `DescribeZoneRecords --PageSize 100` backup, explicit confirmation |

Gate rules:

1. **Default deny.** No explicit user confirmation in the current session → the
   operation must not run; GCL returns ABORT.
2. **No delegation of consent.** A dry-run, a previous session's approval, or an
   inferred intent is not confirmation.
3. **Trace it.** The GCL trace records `user_confirmation` with the user's words.
4. **Backup first.** `DescribeDomainRecords --PageSize 100` (and
   `DescribeZoneRecords` for PrivateZone) before any write.

### Batch guidance

| Operation class | Practice |
|-----------------|----------|
| Record creation loop | One `AddRecord` per record, then verify each with `DescribeDomainRecords` |
| Inventory read | `--PageSize 100`, sequential pages |
| Zone/record backup | Redirect `DescribeDomainRecords` / `DescribeZoneRecords` to dated JSON |
| GTM address pools | Update one pool, re-read `DescribeGtmAddressPool`, then the next |

### Assessment Summary Template

| Pillar | Status | Top gap | Next action | Owner |
|--------|--------|---------|-------------|-------|
| 安全 (Security) | PASS / GAP / UNKNOWN | | | |
| 稳定 (Reliability) | | | | |
| 性能 (Performance) | | | | |
| 成本 (Cost) | | | | |
| 运营 (Operations) | | | | |

Scoring rules:

- Any `GAP` on S1, S2, or S7 (ownership, NS delegation, confirmation gate)
  fails the security pillar regardless of the other checks.
- `UNKNOWN` never counts as `PASS`; list the missing evidence.
- Every `GAP` needs an owner and a date before the assessment closes.

## Related

- [core-concepts.md](core-concepts.md) — record types, lines, weights, health checks, TTL.
- [dns-safety.md](dns-safety.md) — risk table, validation, rollback, monitoring.
- [troubleshooting.md](troubleshooting.md) — symptoms, diagnostics, escalation.
- [api-sdk-usage.md](api-sdk-usage.md) — operation map and pagination.
- [../SKILL.md](../SKILL.md) — pre-flight checks and error taxonomy.
