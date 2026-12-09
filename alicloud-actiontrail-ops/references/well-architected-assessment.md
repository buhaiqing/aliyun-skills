# Well-Architected Assessment — Alibaba Cloud ActionTrail

This document evaluates the ActionTrail skill's operations against Alibaba Cloud's
[Well-Architected Framework](https://help.aliyun.com/zh/product/2362200.html).

## 安全 (Security)

### Identity & Access Management

| Requirement | Guidance |
|-------------|----------|
| **RAM Policy** | Use scoped permissions: `acs:actiontrail:*:*:trail/*` for trail management, `acs:actiontrail:*:*:event/*` for event lookup. Avoid wildcard `*` actions. |
| **Least Privilege** | Create dedicated RAM users/roles with minimum required permissions. Never use `AdministratorAccess`. |
| **STS Tokens** | Use `AssumeRole` for temporary access with 1-hour expiry for automation. |
| **AccessKey Rotation** | Rotate AccessKeys every 90 days. `DisableAccessKey` is **not** a RAM API — use `aliyun ram UpdateAccessKey --Status Inactive` to revoke a compromised key. |

### Network Security

- Immutable Logs
- KMS Encryption
- Integrity Validation
- Use the VPC endpoint `actiontrail-vpc.[region_id].aliyuncs.com` for in-VPC access

### Data Protection

- Enable encryption at rest for sensitive data
- Use HTTPS endpoints for all API calls
- Enable audit logging for compliance

## 稳定 (Stability)

### Failure-Oriented Design

- All operations follow Pre-flight → Execute → Validate → Recover pattern
- Self-repair applies to read-only operations only; mutating operations never retry silently
- `TrailNotFoundException` is the only documented `DeleteTrail` error — deletion is idempotent from the agent's perspective

### Backup & Recovery

- OSS Archive
- SLS Storage
- Multi-region Trail

### Recovery Objectives

| Metric | Target | Measurement |
|--------|--------|-------------|
| RTO | < 4 hours | Time to restore audit delivery |
| RPO | < 1 hour | Data loss window (from OSS/SLS delivery) |

## 成本 (Cost)

### Billing Model Selection

| Billing Type | Best Use Case | Notes |
|-------------|---------------|-------|
| Free | Event recording + 90-day retention + Insight | No charge for the audit store itself |
| Pay-As-You-Go (OSS/SLS/MaxCompute storage) | Long-term retention | Charged by the destination service |
| Data replenishment | Backfill up to 90 days | Charged by processed event volume |

### Cost Optimization

- Cap OSS retention with lifecycle rules; tier cold audit data
- Keep trails at `EventRW: Write` where read events are not required for compliance
- Use one all-region trail instead of per-region trails

## 效率 (Efficiency)

### Automation

- Batch reads via `LookupEvents` with `LookupAttribute` filters (max 2 per call)
- Respect flow control: 10 calls/s for `LookupEvents` / `LookupInsightEvents`
- Integrate with CI/CD pipelines

### Operational Integration

- Map skill errors to CMS alarm rules
- Document escalation paths
- Maintain change history via ActionTrail

## 性能 (Performance)

### Key Metrics

| Metric | Namespace | Optimization Action |
|--------|-----------|---------------------|
| EventCount | acs_alicloud_actiontrail | Threshold |
| StorageSize | acs_alicloud_actiontrail | Threshold |
| QueryLatency | acs_alicloud_actiontrail | Threshold; keep `LookupEvents` windows narrow |

### Query Cost Controls

- `LookupEvents`: default window is the last 7 days; `MaxResults` max 50; paginate with `NextToken`
- `LookupInsightEvents`: span <= 30 days, start within 90 days
- Older events: query the OSS/SLS delivery target instead of the ActionTrail API

---

*This assessment follows the Well-Architected Framework five pillars: Security, Stability, Cost, Efficiency, Performance.*