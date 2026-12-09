# Failure Recovery Reference — ActionTrail (操作审计)

## Error Taxonomy

### Product error codes (verified from the 2020-07-06 OpenAPI metadata)

| Error Code | HTTP | Triggering operations | Retryable | Agent Action |
|------------|------|----------------------|-----------|--------------|
| `TrailNotFoundException` | 404 | DeleteTrail, StartLogging, StopLogging, GetTrailStatus, UpdateTrail, DeleteDataEventSelector, GetDataEventSelector | No | HALT; list trails with `DescribeTrails` first |
| `TrailAlreadyExistsException` | 400 | CreateTrail | No | HALT; pick another trail name or `UpdateTrail` |
| `InvalidTrailNameException` | 400 | CreateTrail, UpdateTrail | No | HALT; 6-36 chars, lowercase letter start, `[a-z0-9_-]` only |
| `InvalidDeliveryConfigurationException` | 400 | CreateTrail, UpdateTrail | No | HALT; set at least one of `OssBucketName` / `SlsProjectArn` / `MaxComputeProjectArn` |
| `InvalidPrefixException` | 400 | CreateTrail, UpdateTrail | No | HALT; `OssKeyPrefix` must start with a letter (6-32 chars) |
| `RepeatOssBucket` | 400 | CreateTrail, UpdateTrail | No | HALT; bucket already used by another trail — change trail or bucket |
| `SlsProjectDoesNotExistException` | 400 | CreateTrail, UpdateTrail | No | HALT; verify `SlsProjectArn` |
| `BucketDoesNotExistException` | 404 | CreateTrail, UpdateTrail | No | HALT; create the OSS bucket or fix the name |
| `InsufficientBucketPolicyException` | 403 | CreateTrail, UpdateTrail | No | HALT; grant the ActionTrail service-linked role access to the bucket |
| `InsufficientSlsPolicyException` | 403 | CreateTrail, UpdateTrail | No | HALT; grant the ActionTrail service-linked role access to the SLS project |
| `MaximumNumberOfTrailsExceededException` | 403 | CreateTrail | No | HALT; max **5 trails per region** — delete unused trails first |
| `MaximumNumberOfOrganizationTrailExceeded` | 400 | CreateTrail | No | HALT; only one organization trail per account |
| `NotAllowCreateOrganizationTrail` | 400 | CreateTrail | No | HALT; account is not eligible for organization trails (open a ticket) |
| `InvalidParameterCombination` | 400 | LookupEvents, LookupInsightEvents, GetInsightsEventsCount | No | HALT; `EndTime` must be later than `StartTime` |
| `InvalidParameterStartTime` | 400 | LookupEvents, LookupInsightEvents | No | HALT; ISO 8601 UTC, e.g. `2026-05-01T00:00:00Z` |
| `InvalidParameterEndTime` | 400 | LookupEvents, LookupInsightEvents | No | HALT; ISO 8601 UTC; must pair with `StartTime` |
| `InvalidParameterDateOutOfRange` | 400 | LookupInsightEvents | No | HALT; shrink the window — **span <= 30 days** |
| `InvalidParameterStartTimeOutOfDate` | 400 | LookupInsightEvents | No | HALT; start time must be within the last **90 days** |
| `InvalidParameterStartTimeExceedsCurrent` | 400 | LookupInsightEvents | No | HALT; start time is in the future |
| `InvalidTimeRangeException` | 400 | GetInsightsEventsCount, LookupInsightEvents | No | HALT; span **<= 30 days** and `EndTime` > `StartTime` |
| `InvalidQueryParameter` | 400 | LookupEvents, LookupInsightEvents, all `GetAccessKeyLastUsed*` | No | HALT; check parameter names/types (`LookupAttribute`, `AccessKey`, `ServiceName`) |
| `InsightTypeNotAvailable` | 400 | EnableInsight | No | HALT; use one of `IpInsight`, `ApiCallRateInsight`, `ApiErrorRateInsight`, `AkInsight`, `PolicyChangeInsight`, `PasswordChangeInsight`, `TrailConcealmentInsight` |
| `InsightTypeNotValid` | 400 | EnableInsight / DisableInsight | No | HALT; the type string is misspelled |
| `InsightSelectorDoesNotExistException` | 400 | GetInsightSelectors / PutInsightSelectors | No | HALT; verify `TrailName`, then set selectors with `PutInsightSelectors` |
| `IncompleteSignature` | 400 | Most operations | No | HALT; credentials or signing mode are wrong — re-check `ALIBABA_CLOUD_ACCESS_KEY_*` |

### Transport / framework errors (emitted by the CLI or gateway, not per-API)

| Error Code | Retryable | Max Retries | Backoff | Agent Action |
|------------|-----------|-------------|---------|--------------|
| `Throttling` / `Throttling.User` | Yes | 3 | 1s / 2s / 4s | Backoff. Verified flow control: `LookupEvents` and `LookupInsightEvents` **10 calls/s**; `DescribeTrails`, `GetTrailStatus`, `DescribeRegions` **100 calls/s**; `GetAccessKeyLastUsed*` **50 calls/s**; `EnableInsight`/`PutDataEventSelector` **5 calls/s** |
| `ServiceUnavailable` | Yes | 3 | 2s / 4s / 8s | Retry; if persistent, check service health |
| `RequestError` / `ConnectionTimeout` | Yes | 3 | 1s / 2s / 4s | Retry; check network reachability of `actiontrail.aliyuncs.com` |
| `InvalidAccessKeyId.*` / `Forbidden.AccessKeyDisabled` | No | 0 | — | HALT; the AccessKey is disabled or deleted |
| `Forbidden` / `NoPermission` | No | 0 | — | HALT; attach an ActionTrail RAM policy (see `well-architected.md`) |

> **CLI-side validation errors** (`'--X' is not a valid parameter or flag`,
> `required parameters not assigned`) are raised locally by `aliyun` with exit code 2
> and never reach the server. They mean the command does not match
> `aliyun actiontrail <Api> --help` — fix the flag, do not retry.

## HALT vs Retry Decision Matrix

| Condition | Decision | Rationale |
|-----------|----------|-----------|
| Business error (`TrailNotFound*`, `InvalidTrailName*`, `InvalidDeliveryConfiguration*`) | **HALT** | Configuration or naming action required |
| Quota (`MaximumNumberOf*Exceeded*`) | **HALT** | Requires trail cleanup or quota ticket |
| Permission (`Insufficient*PolicyException`, `Forbidden*`) | **HALT** | Requires RAM / bucket-policy fix |
| Credential (`IncompleteSignature`, `InvalidAccessKeyId*`) | **HALT** | Requires credential fix |
| Parameter (`InvalidParameter*`, `InvalidQueryParameter`, `InvalidTimeRangeException`) | **HALT** | Requires a corrected request (times, AK, filters) |
| Throttling (`Throttling*`) | **Retry** | Temporary; backoff resolves |
| Network (`RequestError`, `ConnectionTimeout`, `ServiceUnavailable`) | **Retry** | Temporary infrastructure issue |

## Time-range recovery pattern

When `InvalidTimeRangeException` / `InvalidParameterDateOutOfRange` /
`InvalidParameterStartTimeOutOfDate` is returned, shrink the window instead of retrying
blindly:

```bash
START=$(date -u -d '7 days ago' +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -v-7d +%Y-%m-%dT%H:%M:%SZ)
END=$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u +%Y-%m-%dT%H:%M:%SZ)
aliyun actiontrail LookupEvents --StartTime "$START" --EndTime "$END" --MaxResults 50
```

Caps (per API, from the published error codes): `LookupInsightEvents` and
`GetInsightsEventsCount` both cap the span at **30 days**
(`InvalidParameterDateOutOfRange` / `InvalidTimeRangeException`), and
`LookupInsightEvents` requires `StartTime` within the last **90 days**
(`InvalidParameterStartTimeOutOfDate`); its parameter description also mentions a
93-day truncation, so treat 30 days as the safe bound. `LookupEvents` has **no
documented span cap**, only the **90-day** retention window and a 7-day default when
`StartTime`/`EndTime` are both omitted. For events older than 90 days, query the
OSS/SLS delivery target instead.