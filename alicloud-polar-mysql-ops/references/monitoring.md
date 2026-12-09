# Monitoring & Alerts — PolarDB MySQL

> Version: 1.0.0 | Last Updated: 2026-05-16

## CloudMonitor Namespace

`acs_polardb_dashboard`

## Key Metrics

| Metric | Description | Unit | Typical Threshold |
|--------|-------------|------|-------------------|
| CpuUsage | CPU utilization percentage | % | Warning: > 80%, Critical: > 95% |
| MemoryUsage | Memory utilization percentage | % | Warning: > 80%, Critical: > 95% |
| IOPSUsage | IOPS utilization percentage | % | Warning: > 80%, Critical: > 90% |
| ConnectionUsage | Connection utilization percentage | % | Warning: > 80%, Critical: > 95% |
| DiskUsage | Storage utilization percentage | % | Warning: > 85%, Critical: > 95% |
| TPS | Transactions per second | count/s | Alert on sudden drops |
| QPS | Queries per second | count/s | Alert on sudden drops |
| DiskDataAmount | Data stored on disk | GB | Alert when approaching limit |
| InnodbBufferUsageRatio | InnoDB buffer pool hit ratio | % | Warning: < 90% |
| ActiveSessions | Active sessions count | count | Alert based on workload |
| SlowQueries | Slow query count | count/s | Warning: > 10/h |

## Alarm Configuration

```bash
# Create CPU alarm rule
aliyun cms PutResourceMetricRule \
  --RuleId "PolarDB-MySQL-CPU-Alert" \
  --RuleName "PolarDB-MySQL-CPU-Alert" \
  --Namespace acs_polardb_dashboard \
  --MetricName CpuUsage \
  --Resources '[{"instanceId":"<db_cluster_id>"}]' \
  --Escalations.Warn.Statistics Average \
  --Escalations.Warn.ComparisonOperator GreaterThanOrEqualToThreshold \
  --Escalations.Warn.Threshold 85 \
  --ContactGroups '["<contact-group>"]' \
  --SilenceTime 3600
```

> Notification channels (`NotifyType`) have no CLI parameter — configure them in the console; the command above applies the rule and contact groups.

## Delegation Points

- For CMS alarm rules → `alicloud-cms-ops`
- For performance diagnosis → `alicloud-das-ops`
- For this skill cluster health check → Follow Cruise workflow in SKILL.md
