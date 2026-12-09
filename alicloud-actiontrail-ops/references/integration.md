# Integration — Alibaba Cloud ActionTrail (操作审计)

## Go SDK Setup (JIT Fallback)

### SDK Package (verified)

```bash
go get github.com/alibabacloud-go/actiontrail-20200706/v3/client
go get github.com/alibabacloud-go/darabonba-openapi/v2
go get github.com/alibabacloud-go/tea
```

> `v4` of this module does **not** exist on the Go proxy (`go get .../v4` fails);
> `v3` (latest `v3.5.0`) is the supported line. `NewClient` takes
> `*openapiutil.Config` (`= openapi.Config = models.Config`).

### Basic Client Initialization

```go
package main

import (
    "encoding/json"
    "fmt"
    "os"

    openapiutil "github.com/alibabacloud-go/darabonba-openapi/v2/utils"
    "github.com/alibabacloud-go/tea/dara"
    actiontrail "github.com/alibabacloud-go/actiontrail-20200706/v3/client"
)

func main() {
    config := &openapiutil.Config{
        AccessKeyId:     dara.String(os.Getenv("ALIBABA_CLOUD_ACCESS_KEY_ID")),
        AccessKeySecret: dara.String(os.Getenv("ALIBABA_CLOUD_ACCESS_KEY_SECRET")),
        Endpoint:        dara.String("actiontrail.aliyuncs.com"),
    }

    client, err := actiontrail.NewClient(config)
    if err != nil {
        panic(err)
    }

    // Example: DescribeTrails
    response, err := client.DescribeTrails(&actiontrail.DescribeTrailsRequest{})
    if err != nil {
        panic(err)
    }

    body, _ := json.Marshal(response.Body)
    fmt.Println(string(body))
}
```

### Common SDK Usage Patterns

#### Create Trail

```go
request := &actiontrail.CreateTrailRequest{
    Name:          dara.String("my-trail"),
    OssBucketName: dara.String("my-bucket"),
    EventRW:       dara.String("All"),
    TrailRegion:   dara.String("All"),
}
response, err := client.CreateTrail(request)
```

#### Start / Stop Logging

```go
_, err = client.StartLogging(&actiontrail.StartLoggingRequest{Name: dara.String("my-trail")})
_, err = client.StopLogging(&actiontrail.StopLoggingRequest{Name: dara.String("my-trail")})
```

#### Lookup Events

```go
request := &actiontrail.LookupEventsRequest{
    StartTime:  dara.String("2026-05-01T00:00:00Z"),
    EndTime:    dara.String("2026-05-15T23:59:59Z"),
    MaxResults: dara.String("50"), // string, 1-50
    LookupAttribute: []*actiontrail.LookupEventsRequestLookupAttribute{
        {Key: dara.String("ServiceName"), Value: dara.String("Ecs")},
        {Key: dara.String("EventName"), Value: dara.String("DeleteInstances")},
    },
}
response, err := client.LookupEvents(request)
// response.Body.Events (free-form maps), response.Body.NextToken
```

#### Get AccessKey Last Used Info

```go
request := &actiontrail.GetAccessKeyLastUsedInfoRequest{
    AccessKey: dara.String("LTAI5t****"), // parameter is AccessKey, not AccessKeyId
}
response, err := client.GetAccessKeyLastUsedInfo(request)
```

#### Get AccessKey Last Used Events

`ServiceName` is required for Events / Ips / Resources:

```go
request := &actiontrail.GetAccessKeyLastUsedEventsRequest{
    AccessKey:   dara.String("LTAI5t****"),
    ServiceName: dara.String("Ecs"),
    PageSize:    dara.String("50"),
}
response, err := client.GetAccessKeyLastUsedEvents(request)
// response.Body.Events[] -> {EventName, Source, UsedTimestamp}
```

#### Delivery Metrics (SDK-only)

```go
request := &actiontrail.DescribeTrailDeliveryMetricDataRequest{
    MetricName: dara.String("delivery_oss_fail_count"),
    TrailName:  dara.String("my-trail"),
    StartTime:  dara.String("2026-05-09T00:00:00Z"),
    EndTime:    dara.String("2026-05-10T00:00:00Z"),
    Period:     dara.Int64(3600),
}
response, err := client.DescribeTrailDeliveryMetricData(request)
// response.Body.MetricList[] -> {Count, Timestamp(ms)}
```

#### Trail Count (SDK-only)

```go
response, err := client.DescribeUserTrailCount(&actiontrail.DescribeUserTrailCountRequest{})
// response.Body.Data.Counts[] / response.Body.Data.Dates[]
```

#### List Data Event Selectors

```go
response, err := client.ListDataEventSelectors(&actiontrail.ListDataEventSelectorsRequest{
    MaxResults: dara.Int32(20),
})
// response.Body.Data.DataEventSelectorInfos[] -> TrailName, TrailArn, EventSelectors, IsTrailAllRegion, SlsDeliveryConfigs
```

#### Put Data Event Selector

```go
request := &actiontrail.PutDataEventSelectorRequest{
    TrailName:     dara.String("my-trail"),
    EventSelectors: dara.String(`[{"ServiceName":"Oss","ReadWriteType":"All","EventName":{"Equals":["GetObject"]}}]`),
}
response, err := client.PutDataEventSelector(request)
```

#### Enable Insight

```go
_, err = client.EnableInsight(&actiontrail.EnableInsightRequest{
    InsightType: dara.String("IpInsight"),
})
// GetInsightTypes takes no request object and returns Body.InsightTypes (map type->"Enable"|"Disable")
types, err := client.GetInsightTypes()
```

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `ALIBABA_CLOUD_ACCESS_KEY_ID` | Yes | Alibaba Cloud AccessKey ID |
| `ALIBABA_CLOUD_ACCESS_KEY_SECRET` | Yes | Alibaba Cloud AccessKey Secret |
| `ALIBABA_CLOUD_REGION_ID` | No | Region id for endpoint selection |
| `ALIBABA_CLOUD_SECURITY_TOKEN` | No | STS token (when using RAM role) |

## Endpoints

| Type | Endpoint |
|------|----------|
| Global | `actiontrail.aliyuncs.com` |
| Regional | `actiontrail.[region_id].aliyuncs.com` |
| VPC | `actiontrail-vpc.[region_id].aliyuncs.com` (resolves in-VPC only) |

## JIT Go SDK Bootstrap

When the `aliyun` CLI is unavailable, use the JIT Go SDK fallback:

```bash
# Step 1: Check/install Go runtime
if ! command -v go &> /dev/null; then
    OS=$(uname -s | tr '[:upper:]' '[:lower:]')
    ARCH=$(uname -m)
    [ "$ARCH" = "x86_64" ] && ARCH="amd64"
    [ "$ARCH" = "aarch64" ] && ARCH="arm64"
    curl -fsSL "https://go.dev/dl/go1.24.0.${OS}-${ARCH}.tar.gz" | tar -xz -C /tmp/go-runtime
    export PATH="/tmp/go-runtime/go/bin:$PATH"
fi

# Step 2: Create workspace
mkdir -p /tmp/actiontrail-sdk && cd /tmp/actiontrail-sdk
go mod init actiontrail-sdk

# Step 3: Install SDK (v3 — v4 does not exist)
go get github.com/alibabacloud-go/actiontrail-20200706/v3/client
go get github.com/alibabacloud-go/darabonba-openapi/v2
go get github.com/alibabacloud-go/tea

# Step 4: Run SDK script
go run main.go
```

## Multi-GOPROXY Strategy

```bash
GOPROXY_MIRRORS=(
    "https://goproxy.cn,direct"
    "https://goproxy.io,direct"
    "https://proxy.golang.org,direct"
    "direct"
)

for proxy in "${GOPROXY_MIRRORS[@]}"; do
    GOPROXY="$proxy" go get github.com/alibabacloud-go/actiontrail-20200706/v3/client && break
done
```