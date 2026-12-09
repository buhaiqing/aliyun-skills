# API Usage Map: Alibaba Cloud DNS (Alidns / PrivateZone)

This skill is **CLI-first**. Every operation below is executed as
`./scripts/dns-harness-wrapper.sh alidns <Operation>` or
`./scripts/dns-harness-wrapper.sh pvtz <Operation>`; the wrapper forwards to
`aliyun alidns` / `aliyun pvtz`. Command syntax, quoting, and copy-paste
examples live in [cli-usage.md](cli-usage.md).

The OpenAPI schema is canonical for field names and enums. Do not infer fields
from CLI output; confirm them with `jq` on the first live call.

| CLI prefix | API product | API version |
|------------|-------------|-------------|
| `alidns` | Alidns | 2015-01-09 |
| `pvtz` | Pvtz (PrivateZone) | 2018-10-10 |

## Operation Map

### Hosted Domains (alidns)

| Operation | Purpose | Key request params | Key response fields |
|-----------|---------|--------------------|---------------------|
| `AddDomain` | Add a domain to DNS service | `--DomainName` | `DomainId` |
| `DescribeDomains` | List managed domains | `--PageNumber`, `--PageSize` | `Domains.Domain[].DomainId` |
| `DescribeDomainInfo` | Get one domain's details; also the existence probe | `--DomainName` | Domain object (read with `jq`; no field is relied on by this skill) |
| `DeleteDomain` | Remove a domain from DNS service | `--DomainName` | — (destructive; see [dns-safety.md](dns-safety.md)) |

### Records (alidns)

| Operation | Purpose | Key request params | Key response fields |
|-----------|---------|--------------------|---------------------|
| `AddRecord` | Create a record | `--DomainName`, `--RR`, `--Type`, `--Value`, `--TTL`, `--Line`, `--Weight` | `RecordId` |
| `DescribeDomainRecords` | List / filter records | `--DomainName`, `--RRKeyWord`, `--TypeKeyWord`, `--Status`, `--PageNumber`, `--PageSize` | `DomainRecords.Record[].RecordId`, `TotalCount` |
| `DescribeSubDomainRecords` | Records under one sub-domain | Sub-domain selector per OpenAPI schema | `DomainRecords.Record[]` |
| `UpdateDomainRecord` | Change an existing record | `--RecordId`, `--RR`, `--Type`, `--Value`, `--TTL`, `--Line` | `RecordId` |
| `DeleteDomainRecord` | Delete a record | `--RecordId` | — (destructive; impact lasts until TTL expires) |
| `EnableDomainRecord` | Resume a paused record | `--RecordId` | State verified by re-reading `DescribeDomainRecords` |
| `DisableDomainRecord` | Pause a record | `--RecordId` | State verified by re-reading `DescribeDomainRecords` |

Natural idempotency key for record writes: `RR` + `Type` + `Line`; for domain
writes: `DomainName` ([../SKILL.md](../SKILL.md) §API and Response Conventions).

### Lines and Weighted Routing (alidns)

| Operation | Purpose | Key request params | Key response fields |
|-----------|---------|--------------------|---------------------|
| `DescribeLines` | List routing lines available to a domain | `--DomainName` | Available line list |
| `AddRecord` | Add a line-scoped or weighted record | `--Line` (`default`/`telecom`/`unicom`/`mobile`/`oversea`, geographic lines), `--Weight` 1-100 | `RecordId` |
| `UpdateDomainRecord` | Move a record to another line | `--RecordId`, `--Line` | `RecordId` |

Line names and weight semantics: [core-concepts.md](core-concepts.md)
§Line-Based Routing and §Weighted Routing.

### Health Checks and GTM (alidns)

| Operation | Purpose | Key request params | Key response fields |
|-----------|---------|--------------------|---------------------|
| `AddGtmAddressPool` | Create a GTM address pool | `--Name`, `--Type`, `--Addr` | Pool object (read with `jq`) |
| `UpdateGtmAddressPool` | Set health-check config or pool addresses | `--PoolId`, `--HealthCheckConfig`, `--Addr` | Pool object |
| `DescribeGtmAddressPool` | Read pool state and health-check config | `--PoolId` | Pool object |
| `DescribeGtmInstanceStatus` | Read GTM instance / failover status | `--InstanceId` | Instance status object |
| `UpdateGtmInstance` | Change strategy (`AUTO`/`MANUAL`) or name | `--InstanceId`, `--Name`, `--StrategyMode` | Instance object |
| `SwitchGtmFailoverAddressPool` | Manual failover | `--InstanceId` | Failover result; re-read `DescribeGtmInstanceStatus` |

`--HealthCheckConfig` is a JSON string, e.g.
`'{"ProbeContent":"/health","ProbeInterval":60,"ProbeType":"HTTP","ProbePort":80}'`.
Parameter ranges (interval 10-300s, threshold 1-10, timeout 1-30s) are in
[core-concepts.md](core-concepts.md) §Health Checks.

### DNSSEC (alidns)

| Operation | Purpose | Key request params | Key response fields |
|-----------|---------|--------------------|---------------------|
| `EnableDnssec` | Sign the zone | `--DomainName` | — (verify with `DescribeDnssecStatus`) |
| `DisableDnssec` | Stop signing | `--DomainName` | — (availability risk; see [dns-safety.md](dns-safety.md)) |
| `DescribeDnssecStatus` | DNSSEC state probe | `--DomainName` | Status object |

### Query Analytics (alidns)

| Operation | Purpose | Key request params | Key response fields |
|-----------|---------|--------------------|---------------------|
| `DescribeDnsLogs` | Query logs for a domain and window | `--DomainName`, `--StartDate`, `--EndDate` | Log records |
| `DescribeDomainStatistics` | Aggregate query statistics | `--DomainName`, `--StartDate`, `--EndDate` | Statistics records |
| `DescribeDnsRealTimeQps` | Real-time QPS sample | — | QPS sample |

### PrivateZone Zones (pvtz)

| Operation | Purpose | Key request params | Key response fields |
|-----------|---------|--------------------|---------------------|
| `CreateZone` | Create an internal zone | `--ZoneName`, `--Remark` | `ZoneId` |
| `DescribeZones` | List zones | `--PageNumber`, `--PageSize` | Zone list |
| `DescribeZoneInfo` | Zone existence / details probe | `--ZoneId` | Zone object |
| `DeleteZone` | Delete a zone | `--ZoneId` | — (destructive) |

### PrivateZone Records (pvtz)

| Operation | Purpose | Key request params | Key response fields |
|-----------|---------|--------------------|---------------------|
| `AddZoneRecord` | Add an internal record | `--ZoneId`, `--Rr`, `--Type`, `--Value` | Record ID (read with `jq`) |
| `DescribeZoneRecords` | List internal records | `--ZoneId`, `--PageNumber`, `--PageSize` | Record list |
| `UpdateZoneRecord` | Change an internal record | `--RecordId`, `--Rr`, `--Type`, `--Value` | Record object |
| `DeleteZoneRecord` | Delete an internal record | `--RecordId` | — (destructive) |

### PrivateZone VPC Binding (pvtz)

| Operation | Purpose | Key request params | Key response fields |
|-----------|---------|--------------------|---------------------|
| `BindZoneVpc` | Attach a zone to VPCs | `--ZoneId`, `--Vpcs` (`[{"VpcId":"vpc_123","RegionId":"cn-hangzhou"}]`) | Binding result |
| `UnbindZoneVpc` | Detach a zone from VPCs | `--ZoneId`, `--Vpcs` | Binding result |
| `DescribeZoneVpcList` | List bound VPCs | `--ZoneId` | VPC list |

### PrivateZone Forwarding (pvtz)

| Operation | Purpose | Key request params | Key response fields |
|-----------|---------|--------------------|---------------------|
| `AddForwardRule` | Forward a zone to VPC resolvers | `--ZoneName`, `--Vpcs` | Rule object |
| `DescribeForwardRules` | List forwarding rules | `--PageNumber`, `--PageSize` | Rule list |
| `DeleteForwardRule` | Delete a forwarding rule | `--RuleId` | — (destructive) |

## Pagination

`DescribeDomains`, `DescribeDomainRecords`, `DescribeZones`,
`DescribeZoneRecords`, and `DescribeForwardRules` are page-based:

| Parameter | Observed usage in this skill |
|-----------|------------------------------|
| `--PageNumber` | Start at `1`, increment by 1 |
| `--PageSize` | `10` for listing, `50` for record review, `100` for backups |

Read page 1 with an explicit `--PageSize`, then paginate while the returned
count equals the page size. Use `TotalCount` (`DescribeDomainRecords`) to stop
early. Batch scripts that loop over records must verify each write with a
follow-up `DescribeDomainRecords` call ([cli-usage.md](cli-usage.md) §Batch
Operations, [dns-safety.md](dns-safety.md) §Validation Procedures).

## State Transitions

Verified after every write by re-reading the record ([../SKILL.md](../SKILL.md)
§Expected State Transitions):

| Operation | Target state | Poll interval | Max wait |
|-----------|--------------|---------------|----------|
| `AddRecord` | active | 10s | 60s |
| `UpdateDomainRecord` | active | 10s | 60s |
| `DeleteDomainRecord` | absent | 10s | 60s |
| `EnableDomainRecord` | active | 10s | 60s |
| `DisableDomainRecord` | paused | 10s | 60s |

Resolution across public resolvers can lag by the record TTL (up to 24 hours for
standard records, [troubleshooting.md](troubleshooting.md) §3).

## Error Handling

Codes observed in this skill's troubleshooting runbook:

| Code | Meaning | Handling |
|------|---------|----------|
| `Forbidden.AliasRecord` | CNAME conflicts with an existing A/AAAA (or MX/NS) record | Identify the conflicting record with `DescribeDomainRecords --RRKeyWord ... --TypeKeyWord ...`; removing it is destructive and needs explicit confirmation |
| `Throttling` | API rate limit | Back off 1s, 2s, 4s (max 3 retries), then stop and report |
| `SERVFAIL` (DNS response, not an API code) | DNSSEC validation failure at the resolver | Check `DescribeDnssecStatus` and DS records at the registrar |

HALT / RETRY / FALLBACK classification for the full code set is in
[../SKILL.md](../SKILL.md) §Error Taxonomy & Recovery; recovery steps are in
[troubleshooting.md](troubleshooting.md).

## JIT SDK

`../SKILL.md` documents a JIT Go SDK fallback for APIs not exposed by the CLI or
for advanced data processing:

- `github.com/alibabacloud-go/alidns-20150109/v4/client`
- `github.com/alibabacloud-go/pvtz-20181010/v4/client`
- Go 1.21+ runtime (`go_version_jit: 1.24+` in the skill metadata)

Use `alicloud-jit-setup.sh` for the JIT environment, then call the generated
client. Prefer the CLI path: the wrapper supplies retries, traces, and
credential masking that a hand-written SDK main does not.

## Related

- [cli-usage.md](cli-usage.md) — exact commands, quoting, batch and retry loops.
- [core-concepts.md](core-concepts.md) — record types, lines, weights, health checks, TTL.
- [troubleshooting.md](troubleshooting.md) — symptoms, diagnostics, recovery.
- [dns-safety.md](dns-safety.md) — risk table, confirmation gate, rollback.
