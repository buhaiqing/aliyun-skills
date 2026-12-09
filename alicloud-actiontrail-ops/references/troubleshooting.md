# Troubleshooting — Alibaba Cloud ActionTrail (操作审计)

## Error Code Reference

Product codes below are the ones the 2020-07-06 OpenAPI actually documents. Codes that
older drafts invented (`InvalidEventType`, `TimeRangeExceeded`, `QuotaExceeded`,
`DependencyViolation`, `AccessKeyNotFoundException`) do not exist — do not match on them.

| Error Code | Trigger | Common Causes | Resolution |
|------------|---------|---------------|------------|
| `TrailNotFoundException` | DeleteTrail / StartLogging / StopLogging / GetTrailStatus / UpdateTrail / `*DataEventSelector` | Trail name wrong or trail deleted | `aliyun actiontrail DescribeTrails` and verify `$.TrailList[].Name` |
| `TrailAlreadyExistsException` | CreateTrail | Duplicate name in the account | Different name, or `UpdateTrail` the existing one |
| `InvalidTrailNameException` | CreateTrail / UpdateTrail | Name violates 6–36 chars, lowercase-letter start, `[a-z0-9_-]` | Rename |
| `InvalidDeliveryConfigurationException` | CreateTrail / UpdateTrail | None of OSS / SLS / MaxCompute specified | Set one delivery target |
| `InvalidPrefixException` | CreateTrail / UpdateTrail | `OssKeyPrefix` illegal | Letter start, 6–32 chars |
| `RepeatOssBucket` | CreateTrail / UpdateTrail | Bucket already bound to another trail | Change trail or bucket |
| `SlsProjectDoesNotExistException` | CreateTrail / UpdateTrail | Wrong `SlsProjectArn` | Verify ARN |
| `BucketDoesNotExistException` | CreateTrail / UpdateTrail | Bucket missing or wrong region | Create the bucket |
| `InsufficientBucketPolicyException` / `InsufficientSlsPolicyException` | CreateTrail / UpdateTrail | Service-linked role lacks access | Fix bucket / SLS project policy |
| `MaximumNumberOfTrailsExceededException` | CreateTrail | **5 trails per region** reached | Delete unused trails |
| `MaximumNumberOfOrganizationTrailExceeded` | CreateTrail | Second organization trail | One organization trail per account |
| `NotAllowCreateOrganizationTrail` | CreateTrail | Account not eligible | Open a ticket |
| `InvalidParameterCombination` | LookupEvents / LookupInsightEvents | `EndTime` earlier than `StartTime` | Swap bounds |
| `InvalidParameterStartTime` / `InvalidParameterEndTime` | LookupEvents / LookupInsightEvents | Not ISO 8601 UTC (`YYYY-MM-DDThh:mm:ssZ`) | Reformat |
| `InvalidParameterDateOutOfRange` | LookupInsightEvents | Query span > **93 days** (server message text may still say 30) | Shrink the window |
| `InvalidParameterStartTimeOutOfDate` | LookupInsightEvents | Start time beyond **90 days** | Query within retention or use trail delivery |
| `InvalidParameterStartTimeExceedsCurrent` | LookupInsightEvents | Start time in the future | Fix clock / arg |
| `InvalidTimeRangeException` | GetInsightsEventsCount / LookupInsightEvents | Span > **30 days** (`GetInsightsEventsCount`) / **93 days** (`LookupInsightEvents`), or end ≤ start | Shrink / reorder |
| `InvalidQueryParameter` | LookupEvents / LookupInsightEvents / `GetAccessKeyLastUsed*` | Bad flag name or value (e.g. `--EventName` instead of `--LookupAttribute`) | Follow `aliyun actiontrail <Api> --help` |
| `InsightTypeNotAvailable` / `InsightTypeNotValid` | EnableInsight / DisableInsight | Unknown or misspelled type | Use one of the 7 valid types |
| `InsightSelectorDoesNotExistException` | `Get`/`PutInsightSelectors` | Selector not configured for the trail | `PutInsightSelectors` first |
| `IncompleteSignature` | Any | Wrong secret / signing mode / clock skew | Re-check credentials and system time |
| `Forbidden` / `NoPermission` | Any | RAM policy missing | Attach ActionTrail read/manage policy |
| `InvalidAccessKeyId.*` / `Forbidden.AccessKeyDisabled` | Any | AccessKey disabled or deleted | Rotate credentials (`aliyun ram UpdateAccessKey --Status Active`) |
| `Throttling` / `Throttling.User` | Any | Rate limit hit | Backoff. `LookupEvents` and `LookupInsightEvents` allow **10 calls/s**; `DescribeTrails`, `GetTrailStatus`, `DescribeRegions` **100 calls/s** |
| `ServiceUnavailable` / `RequestError` | Any | Transient infra / network | Retry with backoff |

> CLI-side errors (`ERROR: '--X' is not a valid parameter or flag`, `exit 2`;
> `required parameters not assigned`, `exit 3`) never reach the server. Fix the flag.

## Diagnostic Steps

### Step 1: Verify Credentials

```bash
test -n "$ALIBABA_CLOUD_ACCESS_KEY_ID" && echo "AK set" || echo "AK missing"
test -n "$ALIBABA_CLOUD_ACCESS_KEY_SECRET" && echo "Secret set" || echo "Secret missing"

# Basic reachability probe (returns regions, not trails)
aliyun actiontrail DescribeRegions
```

### Step 2: Check Trail Configuration

```bash
# List all trails
aliyun actiontrail DescribeTrails

# Check one trail's status
aliyun actiontrail GetTrailStatus --Name {{user.trail_name}}
```

### Step 3: Verify Event Delivery

```bash
# Delivery health: IsLogging, LatestDeliveryError, OSS/SLS store status
aliyun actiontrail GetTrailStatus --Name {{user.trail_name}}

# Look for recent events (no filter = last 7 days)
aliyun actiontrail LookupEvents --MaxResults 10
```

### Step 4: Check Quotas

`DescribeUserTrailCount` is **SDK-only**; derive the count from the CLI:

```bash
aliyun actiontrail DescribeTrails | jq '.TrailList | length'
```

### Step 5: Check Insight Configuration

```bash
# Lists a map: {"IpInsight":"Enable", ...}
aliyun actiontrail GetInsightTypes
```

## Common Issues

### Issue: Trail Created but No Events Being Delivered

**Cause:** Trails are created in `Fresh` (disabled) state by default.

**Fix:**

```bash
aliyun actiontrail StartLogging --Name {{user.trail_name}}
```

### Issue: LookupEvents Returns No Results

**Possible causes:**

1. Time range outside the 90-day retention window
2. No matching events for the filters
3. Filters too narrow (max **two** `LookupAttribute` items per call)

**Fix:**

```bash
# Start from the default 7-day window, then narrow down
aliyun actiontrail LookupEvents --MaxResults 50

# Add filters one at a time (max 2 at once)
aliyun actiontrail LookupEvents \
  --LookupAttribute.1.Key ServiceName --LookupAttribute.1.Value Ecs \
  --MaxResults 50
```

Time caps: `LookupEvents` has no documented span cap (only a 7-day default), but
older events (> 90 days) are not retained unless a trail delivers them to OSS/SLS.
`LookupInsightEvents` caps the span at **93 days** and the start at 90 days.

### Issue: Cannot Create Trail — Too Many Trails

**Cause:** `MaximumNumberOfTrailsExceededException` — max 5 trails per region.

**Fix:**

```bash
# List existing trails
aliyun actiontrail DescribeTrails

# Delete unused trails (destructive — confirm with user first)
aliyun actiontrail DeleteTrail --Name {{unused_trail_name}}
```

### Issue: AccessKey Audit Returns No Data

**Possible causes:**

1. AccessKey ID wrong (parameter is `--AccessKey`)
2. `Events` / `Ips` / `Resources` called without `--ServiceName` (required)
3. AccessKey never used, or last used > 90 days ago

**Fix:**

```bash
aliyun actiontrail GetAccessKeyLastUsedInfo --AccessKey {{user.access_key_id}}
aliyun actiontrail GetAccessKeyLastUsedEvents --AccessKey {{user.access_key_id}} --ServiceName Ecs --PageSize 50

# Historical usage that predates the last-used summary
aliyun actiontrail LookupEvents \
  --LookupAttribute.1.Key EventAccessKeyId --LookupAttribute.1.Value {{user.access_key_id}}
```

### Issue: Insight Events Not Appearing After Enabling

**Cause:** Insight events take at least 24 hours to generate after enabling, and the
analysis needs ~7 days of historical management events.

**Fix:**

- Wait at least 24 hours after enabling the InsightType
- Verify state: `aliyun actiontrail GetInsightTypes` → `{"<type>": "Enable"}`
- Check enough history exists (7 days)

### Issue: InsightTypeNotAvailable Error

**Cause:** Invalid or misspelled InsightType.

**Fix:** Use one of `IpInsight`, `ApiCallRateInsight`, `ApiErrorRateInsight`,
`AkInsight`, `PolicyChangeInsight`, `PasswordChangeInsight`, `TrailConcealmentInsight`;
check current state with `aliyun actiontrail GetInsightTypes`.

### Issue: Trail Deletion Fails

**Possible causes:**

1. Trail name wrong — the only documented `DeleteTrail` error is `TrailNotFoundException`
2. A data event selector still references the trail

**Fix:**

```bash
# List selectors (account-wide), then filter for this trail
aliyun actiontrail ListDataEventSelectors --MaxResults 20 \
  | jq --arg t {{user.trail_name}} '.Data.DataEventSelectorInfos[]? | select(.TrailName == $t)'

# Clear the selector config for the trail (destructive — confirm with user)
aliyun actiontrail DeleteDataEventSelector --TrailName {{user.trail_name}}

# Retry deletion
aliyun actiontrail DeleteTrail --Name {{user.trail_name}}
```

### Issue: `--EventType` / `--ServiceName` / `--EventName` Rejected

**Cause:** Those are not LookupEvents flags. CLI exits 2 with
`'--EventType' is not a valid parameter or flag`.

**Fix:** Use `--LookupAttribute.1.Key <key> --LookupAttribute.1.Value <value>`
(see `references/cli-usage.md` for the valid key table).

### Issue: `ListDataEventSelectors --TrailName` Rejected

**Cause:** The operation takes no trail filter — only `--MaxResults` / `--NextToken`.

**Fix:** Filter the response client-side on `TrailName` (see the jq above).

## Best Practices

1. **Enable trails immediately** after creation with `StartLogging`
2. **Use descriptive trail names** for easy identification
3. **Monitor delivery health** with `GetTrailStatus` (`LatestDeliveryError`,
   `OssBucketStatus`, `SlsLogStoreStatus`) — `DescribeTrailDeliveryMetricData` is SDK-only
4. **Set up SLS delivery** for real-time event analysis and alerting
5. **Enable insight** for anomaly detection on API call patterns
6. **Regularly audit AccessKeys** using the AccessKey audit APIs
7. **Use organization trails** for multi-account environments
8. **Configure data event selectors** for data-level audit requirements