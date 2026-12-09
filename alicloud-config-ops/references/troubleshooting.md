<!-- markdownlint-disable MD003 MD013 MD022 MD024 MD034 MD041 MD060 -->

# Troubleshooting — Alibaba Cloud Cloud Config (配置审计)

Every code below is copied from a Config **2019-01-08** per-operation API error
table (`.../api-config-2019-01-08-<operation>`) or from the product
[error-code page](https://www.alibabacloud.com/help/zh/cloud-config/latest/api-config-2019-01-08-errorcodes).
`Throttling` and `InvalidParameter` are Alibaba Cloud gateway-level codes and are
not listed in the product tables; they are handled by the generic retry/fix rules.
The HTTP column is the value published on the per-operation table. The global
page publishes `AccountNotExisted` as `400` while the per-operation tables
publish `404`; it is non-retryable either way. `ConfigServiceNotEnabled` is
published only on the global page.

All commands run through the canonical wrapper
(`./scripts/config-harness-wrapper.sh <ApiName> ...`). Never call the raw
`aliyun config` binary unless both wrappers are missing; record the reason.

## Error Code Reference

| Error Code | HTTP | Cause | Action |
|------------|------|-------|--------|
| `NoPermission` | 400 | Caller lacks `config:<Operation>`, or an explicit `Deny` applies. | **HALT.** Grant the minimal action from the RAM reference below; retrying cannot help. |
| `MemberNotBelongToMaster` | 400 | `MemberId` does not belong to your organization / resource directory. | **HALT.** Verify RD membership (delegate `alicloud-resourcemanager-ops`); omit `MemberId` for single-account reads. |
| `AccountNotExisted` | 404 | Account or member ID is invalid, or not in the resource directory. | **HALT.** Re-confirm the account ID with the user; never fabricate an ID. |
| `ServiceUnavailable` | 503 | Temporary server-side failure. | **Retry** with bounded backoff (1s / 2s / 4s, max 3), then HALT and report `RequestId`. |
| `ConfigRuleNotExists` | 400 | Rule ID is wrong or already deleted, or belongs to another account/group. | **HALT.** Re-list rules (`ListConfigRules`); if still absent, report it as missing. |
| `ConfigRuleExists` | 400 | `PutConfigRule` name collides with an existing rule. | **HALT.** Reuse the existing rule or choose another name. `PutConfigRule` is deprecated; prefer 2020-09-07 `CreateConfigRule` / `UpdateConfigRule` (SDK). |
| `ExceedMaxRuleCount` | 400 | 200 rules per account (product limit). | **HALT.** Remove unused rules only with explicit confirmation, or request a quota increase. |
| `DeliveryChannelNotExists` | 400 | No delivery channel configured, or `DeliveryChannelId` is wrong. | **HALT.** Read channels with `DescribeDeliveryChannels`; create or repair via console or 2020-09-07 `CreateConfigDeliveryChannel`. |
| `DeliveryChannelOssUnreachable` | 400 | Bucket missing, wrong region, wrong target ARN, or the delivery role cannot write. | **HALT.** Verify bucket, target ARN, and `aliyunserviceroleforconfig`; resubmit only after the target is writable. |
| `DeliveryChannelSlsUnreachable` | 400 | Project/logstore missing, wrong region, or role lacks SLS write permission. | **HALT.** Verify the logstore ARN and role policy; rectify in SLS, then resubmit. |
| `DeliveryChannelMnsUnreachable` | 400 | Topic missing, wrong region, or role lacks MNS publish permission. | **HALT.** Verify the topic ARN and role policy; rectify in MNS, then resubmit. |
| `Invalid.DeliveryChannelTargetArn.Format` | 400 | Target ARN is not in the required form. | Fix to `acs:oss:{RegionId}:{Aliuid}:{bucketName}`, `acs:mns:{RegionId}:{Aliuid}:/topics/{topicName}`, or `acs:log:{RegionId}:{Aliuid}:project/{project}/logstore/{logstore}`. |
| `ProcessIsRunning` | 400 | A recorder update or rule evaluation is already running. | **Wait** (poll 5s, ≤300s); never start a parallel write; a write returning this is not a success. |
| `RDMemberNoPermission` | 400 | Resource Directory is not enabled, or the caller is not the RD management account. | **HALT.** Run from the management account (or delegated admin); member accounts cannot perform this operation. |
| `CloudConfigServiceRoleNotExisted` | 404 | Service-linked role `AliyunServiceRoleForConfig` is missing. | **HALT.** Recreate it (re-open the service in console, or create the SLR in RAM), then retry the read. |
| `ConfigRuleStatusNotActive` | 400 | `StopConfigRules` target is not in `ACTIVE` state. | **No-op.** Re-read state; report "already stopped"; do not force a transition. |
| `ConfigRuleStatusNotInActive` | 400 | `ActiveConfigRules` target is not in `INACTIVE` state. | **No-op.** Re-read state; report "already active"; do not force a transition. |
| `Invalid.ConfigRuleIds.SizeExceed` | 400 | More than 20 rule IDs in one call. | Split into batches of ≤ 20 (`--ConfigRuleIds "cr-a,cr-b"`). |
| `DryRunOperation` | 400 | A request was validated with `DryRun` set; **nothing was executed**. The 2019-01-08 CLI exposes no `--DryRun` flag, so this only comes from an SDK/OpenAPI call. | Expected pre-check outcome. If an SDK call set `DryRun`, re-issue without it after explicit confirmation; there is no CLI flag to remove. Do not treat this as a failure. |
| `IdempotentParameterMismatch` | 400 | The same `ClientToken` was reused with different parameters. | **HALT.** Reuse the original parameters or generate a fresh `ClientToken`. |
| `IdempotentRequestInProgress` | 409 | The same `ClientToken` is still executing. | **Poll** the target state; do not issue a second request. |
| `IdempotentResultPending` | 503 | The previous request outcome is unknown. | **Verify state first.** Resubmit only with the same token/parameters after confirming nothing applied; escalate to support if still unknown. |
| `CreateSLRFail` | 500 | SLR creation was denied while enabling the recorder (missing `ram:CreateServiceLinkedRole`, SCP, or tenant policy). | **HALT.** Grant SLR creation, create the role manually, then retry `StartConfigurationRecorder`. |
| `ConfigServiceNotEnabled` | 404 | Cloud Config has never been enabled for this account. | Enable via console or `StartConfigurationRecorder` (side effect: requires explicit confirmation). |
| `Invalid.region.Value` | 400 | `Region` is invalid or malformed. Published on the global error page; per-operation tables do not list it. | Fix to a documented region ID (for example `cn-hangzhou`); for timeline operations pass `--Region` explicitly. |
| `ConfigRuleCanNotDelete` | 400 | The API refuses deletion for this rule's current state. | **HALT.** Re-read the rule and its compliance-pack membership (2020-09-07 `ListCompliancePacks` / `GetCompliancePack`) with the owner; never force deletion. |

## Diagnostic Order

Run these in order; stop at the first failure. Every step is read-only.

1. **Credentials present (never printed).**

   ```bash
   test -n "$ALIBABA_CLOUD_ACCESS_KEY_ID" && test -n "$ALIBABA_CLOUD_ACCESS_KEY_SECRET" && echo ok
   ```

   If the CLI reports `CanNotResolveEndpoint` / `unknown endpoint for
   config/<region>`, endpoint discovery (the Location service) could not run —
   usually a disabled or limited AK. Verify the AK is active, or pin the
   endpoint explicitly. Cloud Config's endpoint is **region-independent**: it is
   fixed by the account's site (中国站 `config.cn-shanghai.aliyuncs.com`, 国际站
   `config.ap-southeast-1.aliyuncs.com`), not by the target resource's region
   ([官方集成概览](https://help.aliyun.com/zh/document_detail/2402069.html)).

2. **Service enabled and recorder healthy.**

   ```bash
   ./scripts/config-harness-wrapper.sh DescribeConfigurationRecorder \
     | jq -r '.ConfigurationRecorder | {status: .ConfigurationRecorderStatus, types: (.ResourceTypes | length)}'
   ```

   `REGISTERED` is required. `REGISTRABLE` = never enabled; `BUILDING` /
   `REBUILDING` = in progress (wait, do not issue writes).

3. **Region and resource key.** Both timeline operations require `--Region`,
   `--ResourceId`, and `--ResourceType`. `DescribeDiscoveredResource` requires
   the resource key; pass `--Region` as well so the CLI queries the intended
   region (a malformed value returns `Invalid.region.Value`).

4. **RAM action.** Compare the failing operation with its `config:<Operation>`
   action, then check the caller's policy (delegate policy inspection to
   `alicloud-ram-ops`).

5. **Resource type is supported and in scope.** Support list comes from the API,
   never from a static table:

   ```bash
   ./scripts/config-harness-wrapper.sh GetSupportedResourceTypes \
     | jq -r '[.ResourceTypes[] | (fromjson? // .)] | flatten[]' | sort
   ```

   Then confirm the type is inside the recorder scope (`ResourceTypes` from
   step 2). A supported type outside scope produces an empty inventory, not an
   error.

6. **Time window.** `StartTime` / `EndTime` are **epoch milliseconds**. A
   date-string or second-based value silently returns an empty timeline.

7. **Rule identity and state.** `ListConfigRules` → `DescribeConfigRule`
   (`ConfigRuleState` is `ACTIVE` / `EVALUATING` / `INACTIVE`).

8. **Delivery target.** `DescribeDeliveryChannels` for channel state and
   content toggles; reachability errors require fixing the target, not retrying.

9. **Idempotency.** If a write was retried, compare `ClientToken` and parameters
   before another attempt.

## HALT vs Retry Matrix

| Condition | Codes | Decision |
|-----------|-------|----------|
| Permission / identity | `NoPermission`, `RDMemberNoPermission`, `MemberNotBelongToMaster`, `AccountNotExisted` | **HALT.** Fix authorization or the account reference. |
| Missing object / state | `ConfigRuleNotExists`, `ConfigRuleStatusNotActive`, `ConfigRuleStatusNotInActive`, `DeliveryChannelNotExists`, `CloudConfigServiceRoleNotExisted` | **HALT** or treat as no-op after re-reading state. |
| Quota / batch size | `ExceedMaxRuleCount`, `Invalid.ConfigRuleIds.SizeExceed` | **HALT**, then reduce scope or split the batch (≤ 20 IDs; 200 rules/account; 5 delivery tasks/account). |
| Transient infrastructure | `ServiceUnavailable` | **Retry** with bounded exponential backoff (1s / 2s / 4s, max 3). |
| Idempotency | `IdempotentRequestInProgress`, `IdempotentResultPending` | **Retry only after** observing state; `IdempotentResultPending` means the outcome is unknown — verify before resubmitting. |
| Parameter mismatch | `IdempotentParameterMismatch`, `Invalid.DeliveryChannelTargetArn.Format`, `Invalid.region.Value` | **Fix the request**; retrying unchanged input cannot succeed. |
| Dry run | `DryRunOperation` | **Check the request result**: validation passed, nothing executed. If an SDK call set `DryRun`, re-issue without it after confirmation; the CLI has no such flag. |
| In-flight work | `ProcessIsRunning` | **Wait**, then re-read; never parallelize the same write. |
| SLR / enablement | `CreateSLRFail`, `ConfigServiceNotEnabled` | **HALT.** Fix the enablement prerequisite, then retry once. |

Hard rules:

- A write that fails ambiguously (timeout, `IdempotentResultPending`) is **not**
  a success and **not** a plain retry: re-read the object state first.
- `ServiceUnavailable` on a **write** also requires a state read before retry.
- Never convert a HALT into a retry because the user is impatient; report the
  blocker with `RequestId`.

## RAM Permission Reference

- **Service code:** `config` (all actions are `config:<Action>`, for example
  `config:ListDiscoveredResources`).
- **2019-01-08 (CLI path):** every action is authorized against **all
  resources** — the API metadata publishes `Resource: *` for all 25 operations.
  A policy therefore cannot scope a CLI read to a single rule or resource ID.
- **2020-09-07 (SDK/OpenAPI only):** resource-level ARNs are supported.

| Resource type | ARN form |
|---------------|----------|
| Rule | `acs:config:*:{accountId}:rule/{ConfigRuleId}` |
| CompliancePack | `acs:config:*:{accountId}:compliancepack/{CompliancePackId}` |
| AggregateConfigRule | `acs:config:*:{accountId}:aggregateconfigrule/{ConfigRuleId}` |
| AggregateCompliancePack | `acs:config:*:{accountId}:aggregatecompliancepack/{AggregatorCompliancePackId}` |
| Aggregator | `acs:config:*:{accountId}:aggregator/{AggregatorId}` |
| AggregateDelivery | `acs:config:*:{accountId}:aggregatedelivery/{DeliveryChannelId}` |
| ReportTemplate | `acs:config::{accountId}:reporttemplate/{ReportTemplateId}` |
| Resource | `acs:config:*:{accountId}:resource/{ResourceId}` |

### Read-only auditor policy (2019-01-08)

```json
{
  "Version": "1",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "config:ListDiscoveredResources",
        "config:DescribeDiscoveredResource",
        "config:GetDiscoveredResourceCounts",
        "config:GetDiscoveredResourceSummary",
        "config:GetSupportedResourceTypes",
        "config:DescribeConfigurationRecorder",
        "config:GetResourceConfigurationTimeline",
        "config:GetResourceComplianceTimeline",
        "config:ListConfigRules",
        "config:DescribeConfigRule",
        "config:DescribeCompliance",
        "config:DescribeComplianceSummary",
        "config:DescribeEvaluationResults",
        "config:DescribeDeliveryChannels"
      ],
      "Resource": "*"
    }
  ]
}
```

Write actions (`config:StartConfigurationRecorder`, `config:StartConfigRuleEvaluation`,
`config:StopConfigRules`, `config:ActiveConfigRules`, `config:DeleteConfigRules`,
`config:PutConfigRule`, `config:PutDeliveryChannel`, `config:PutConfigurationRecorder`,
`config:PutEvaluations`) belong to a separate operator role and only for the
confirmed operation.

### Service-linked roles

| Role | Purpose | Failure symptom |
|------|---------|-----------------|
| `AliyunServiceRoleForConfig` | Lets Config read resource configurations and deliver data; delivery ARN example `acs:ram::{accountId}:role/aliyunserviceroleforconfig` | `CloudConfigServiceRoleNotExisted`, `CreateSLRFail` |
| `AliyunServiceRoleForConfigRemediation` | Lets auto-remediation execute OOS/FC actions (2020-09-07) | `NoPermissionCreateRemediationSLR` (remediation setup only) |

Do not delete either role while the service is in use; deleting the Config SLR
also destroys the service's ability to collect data.

## Credential vs Quota vs Business Errors

| Class | Signals | Correct response |
|-------|---------|------------------|
| **Credential / identity** | `NoPermission`, `RDMemberNoPermission`, `CloudConfigServiceRoleNotExisted`, `CreateSLRFail`; generic OpenAPI failures for a bad AK or signature mismatch (not in Config's product table) | Verify env vars exist, clock skew, RAM policy and SLR. HALT; never retry the same credential. |
| **Quota / limit** | `ExceedMaxRuleCount`, `Invalid.ConfigRuleIds.SizeExceed`, `AggregatorAccountExceedMaxCount`, `AggregatorExceedMaxCount` | Reduce or batch the request; request a quota increase. HALT, no blind retry. |
| **Business / state** | `ConfigRuleNotExists`, `ConfigRuleExists`, `ConfigRuleStatusNotActive`, `ConfigRuleStatusNotInActive`, `DeliveryChannel*`, `ProcessIsRunning` | Re-read the object, report no-op or fix the object; retry only after the state changes. |
| **Transient** | `ServiceUnavailable`, `IdempotentRequestInProgress` | Bounded backoff with the same parameters. |
| **Ambiguous write** | `IdempotentResultPending`, network timeout after a write | Re-read state before any retry; keep the same `ClientToken`. |

## Common Issues

### `CanNotResolveEndpoint` / `unknown endpoint for config/<region>`

- The CLI resolves product endpoints through the Location service, which needs
  an active AccessKey. A disabled AK (`InvalidAccessKeyId.Inactive`) surfaces
  first as an endpoint error.
- **Config's endpoint is region-independent** — it follows the account's
  site, not the resource's region:

| 账号站点 | 公网接入地址 | VPC 接入地址 |
|---|---|---|
| 中国站 | `config.cn-shanghai.aliyuncs.com` | `config-vpc.cn-shanghai.aliyuncs.com` |
| 国际站 | `config.ap-southeast-1.aliyuncs.com` | `config-vpc.ap-southeast-1.aliyuncs.com` |

  Source: [集成概览](https://help.aliyun.com/zh/document_detail/2402069.html).
  `--endpoint config.<target-region>.aliyuncs.com` is **wrong** for regions
  other than the site's home region; pin the site endpoint instead:
  `./scripts/config-harness-wrapper.sh <Op> --endpoint config.cn-shanghai.aliyuncs.com ...`
- The error is client-side, not a Config quota or permission decision.

### Empty resource inventory

1. `ConfigurationRecorderStatus` must be `REGISTERED` (step 2 above).
2. The resource type must be **in scope**; the default all-type scope
   auto-includes new services, a custom scope does not.
3. Query both lifecycle states: `--ResourceDeleted 1` (retained, default) and
   `--ResourceDeleted 0` (deleted).
4. Region must be the resource's actual region; inventory is cross-region but
   detail/timeline calls are region-scoped.
5. Allow the 10-minute detection window before concluding a resource is missing.

### Resource exists but no configuration history

- History starts when the type enters the monitoring scope; widening scope
  today does not explain changes from before that point.
- The 10-minute window can collapse several changes, or hide a change that was
  reverted inside the window.
- `StartTime` / `EndTime` must be epoch **milliseconds**; `NextToken` must be
  used only for the same resource and window.
- For "who changed it", delegate to `alicloud-actiontrail-ops` — Config records
  configuration state, not API callers.

### Rule does not evaluate

- `ConfigRuleState=EVALUATING` means results are in flight; poll, do not start
  a duplicate evaluation.
- `ConfigRuleStatusNotActive` on stop / `ConfigRuleStatusNotInActive` on enable
  means the requested transition is already satisfied — report a no-op.
- `ProcessIsRunning` means another evaluation or recorder update owns the lock.
- `CloudConfigServiceRoleNotExisted` blocks evaluation reads: recreate the SLR.
- `INSUFFICIENT_DATA` is not "compliant": the rule could not read data (for
  example, a rule that depends on CloudMonitor metrics on an unmonitored host).

### Delivery channel fails to configure

1. Validate the target ARN form (table above) — the most common error is a
   project/logstore or topic separator mistake.
2. Confirm the target exists **in the same region** as the ARN.
3. Confirm `aliyunserviceroleforconfig` can write to the target.
4. Cross-account targets only work inside a resource directory
   (`DeliveryChannelAccountNotSupport` otherwise).
5. One target ARN can back only one channel (`DeliveryChannelTargetAlreadyUsed`).

### Multi-account read denied

`RDMemberNoPermission` / `MemberNotBelongToMaster` mean the caller or the member
is outside the resource-directory relationship. Account-group reads are a
2020-09-07 SDK capability; the 2019-01-08 `MemberId` / `MultiAccount` parameters
are deprecated and must not be used for new flows.

## Escalation Data

Collect before opening a ticket:

- `RequestId` from the failed response (never the AccessKey secret).
- Operation name, `Region`, `ResourceType`, `ResourceId`.
- `ConfigRuleId` (and `CompliancePackId` if applicable), rule state.
- `AccountId` / `MemberId`, resource-directory relationship.
- Recorder status (`REGISTERED` / `BUILDING` / …) and scope size.
- Delivery channel ID, type, target ARN, `Status`.
- `ClientToken`, SDK `DryRun` flag (no CLI equivalent), and the exact retry history.

## Related

- [cli-usage.md](cli-usage.md) — operation map and parameter formats.
- [api-sdk-usage.md](api-sdk-usage.md) — response containers and 2020-09-07 gap.
- [monitoring.md](monitoring.md) — delivery health and event observability.
- [core-concepts.md](core-concepts.md) — 10-minute window, retention, quotas.
