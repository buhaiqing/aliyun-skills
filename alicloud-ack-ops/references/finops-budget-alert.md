# ACK Budget Alert Integration

Configure cluster cost budget threshold alerts via CloudMonitor.

## Alert Configuration

```bash
# Create the budget threshold rule (notifies the ops-team contact group)
aliyun cms PutResourceMetricRule \
  --RuleId "ack-cost-alert" \
  --RuleName "ack-cluster-monthly-cost" \
  --Namespace "acs_user_dashboard" \
  --MetricName "cluster_monthly_cost" \
  --ContactGroups "ops-team" \
  --Interval "86400" \
  --Escalations.Warn.Threshold "500" \
  --Escalations.Warn.ComparisonOperator "GreaterThanThreshold" \
  --Escalations.Warn.Statistics "Average" \
  --Escalations.Warn.Times "1"

# Optionally attach an extra notification target (MNS queue) to the rule
aliyun cms PutMetricRuleTargets \
  --RuleId "ack-cost-alert" \
  --Targets.1.Id "budget-mns-queue" \
  --Targets.1.Arn "acs:mns:cn-hangzhou:1208863178610000:/queues/ack-budget-alert/message" \
  --Targets.1.Level "WARN"
```

## Alert Rules

| Alert | Threshold | Severity | Response |
|-------|-----------|----------|----------|
| 月度成本超标 | >80% budget | P2 | Review resources, identify waste |
| 日成本激增 | >150% baseline | P3 | Check auto-scaling activity |
| 闲置资源累积 | >3 idle nodes | P3 | Clean up idle resources |
