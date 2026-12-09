# Advanced Query & Governance SDK Runbook

Executable JIT Go SDK runbook for the ActionTrail operations that predate the product's
mainstream CLI surface: Advanced Query scenes/templates/history, resource lifecycle events,
data event services, and governance/usage metrics.

> **Verified against**: Go SDK `github.com/alibabacloud-go/actiontrail-20200706/v3` **v3.5.0**
> and `aliyun` CLI **3.3.23** (`aliyun actiontrail <op> --help`). The `v4` module path used
> elsewhere in this skill's history does not exist on the Go proxy; `v3` is the latest line.
> All 15 operations below are also exposed by the CLI at this baseline, so the SDK path is for
> programmatic batching, typed responses, or older CLI versions.

## Operations Covered

| # | API OperationId | Go Method | CLI Equivalent |
|---|---|---|---|
| 1 | DescribeScenes | `DescribeScenes` | `aliyun actiontrail DescribeScenes` |
| 2 | DescribeSearchTemplates | `DescribeSearchTemplates` | `aliyun actiontrail DescribeSearchTemplates` |
| 3 | CreateAdvancedQueryTemplate | `CreateAdvancedQueryTemplate` | `aliyun actiontrail CreateAdvancedQueryTemplate` |
| 4 | DescribeAdvancedQueryTemplate | `DescribeAdvancedQueryTemplate` | `aliyun actiontrail DescribeAdvancedQueryTemplate` |
| 5 | UpdateAdvancedQueryTemplate | `UpdateAdvancedQueryTemplate` | `aliyun actiontrail UpdateAdvancedQueryTemplate` |
| 6 | DeleteAdvancedQueryTemplate | `DeleteAdvancedQueryTemplate` | `aliyun actiontrail DeleteAdvancedQueryTemplate` |
| 7 | GetAdvancedQueryTemplate | `GetAdvancedQueryTemplate` | `aliyun actiontrail GetAdvancedQueryTemplate` |
| 8 | CreateAdvancedQueryHistory | `CreateAdvancedQueryHistory` | `aliyun actiontrail CreateAdvancedQueryHistory` |
| 9 | DescribeAdvancedQueryHistory | `DescribeAdvancedQueryHistory` | `aliyun actiontrail DescribeAdvancedQueryHistory` |
| 10 | DeleteAdvancedQueryHistory | `DeleteAdvancedQueryHistory` | `aliyun actiontrail DeleteAdvancedQueryHistory` |
| 11 | DescribeResourceLifeCycleEvents | `DescribeResourceLifeCycleEvents` | `aliyun actiontrail DescribeResourceLifeCycleEvents` |
| 12 | ListDataEventServices | `ListDataEventServices` | `aliyun actiontrail ListDataEventServices` |
| 13 | GetGovernanceMetrics | `GetGovernanceMetrics` | `aliyun actiontrail GetGovernanceMetrics` |
| 14 | DescribeUserAlertCount | `DescribeUserAlertCount` | `aliyun actiontrail DescribeUserAlertCount` |
| 15 | DescribeUserLogCount | `DescribeUserLogCount` | `aliyun actiontrail DescribeUserLogCount` |

## Pre-flight Checks

| Check | Method | Expected | On Failure |
|---|---|---|---|
| CLI baseline (CLI path) | `aliyun version` | `>= 3.3.23` | Upgrade per §14.0 of AGENTS.md, or use the SDK path |
| Go runtime (SDK path) | `go version` | `>= go1.21` | Install Go 1.21+ (JIT bootstrap in [integration.md](integration.md)) |
| Credentials | `test -n "$ALIBABA_CLOUD_ACCESS_KEY_ID" && test -n "$ALIBABA_CLOUD_ACCESS_KEY_SECRET"` | Non-empty | HALT; user configures env |
| Region | `ALIBABA_CLOUD_REGION_ID` | Optional for the global endpoint | Use `actiontrail.<region>.aliyuncs.com` when region-bound |
| RAM permission | caller has `actiontrail:Describe*` (read), `actiontrail:Create*/Update*/Delete*` (writes) | API returns 200 | Diagnose RAM policy; delegate to `alicloud-ram-ops` |
| Network | reach `actiontrail.aliyuncs.com:443` | TLS handshake | Check proxy / VPC endpoint |

Read-only operations (1, 2, 4, 7, 9, 11, 12, 13, 14, 15) are safe to run on any account.
Write operations (3, 5, 6, 8, 10) mutate templates or history records; treat as
low-risk-but-irreversible for 6 and 10 and confirm with the user first.

## Execute

### 1. Workspace and dependency

```bash
mkdir -p /tmp/actiontrail-sdk && cd /tmp/actiontrail-sdk
go mod init actiontrail-sdk
go get github.com/alibabacloud-go/actiontrail-20200706/v3/client@v3.5.0
go get github.com/alibabacloud-go/darabonba-openapi/v2/client
go get github.com/alibabacloud-go/tea
```

If the default proxy fails, retry with the mirror list in [integration.md](integration.md)
(Multi-GOPROXY Strategy).

### 2. `advanced_query.go`

```go
// advanced_query.go — executable Advanced Query / governance client for ActionTrail.
// Build: go build -o advanced_query advanced_query.go
// Requires: ALIBABA_CLOUD_ACCESS_KEY_ID / ALIBABA_CLOUD_ACCESS_KEY_SECRET
package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"

	actiontrail "github.com/alibabacloud-go/actiontrail-20200706/v3/client"
	openapi "github.com/alibabacloud-go/darabonba-openapi/v2/client"
	"github.com/alibabacloud-go/tea/tea"
)

const usage = `usage: advanced_query <op> [flags]

ops:
  scenes            [--search-code S]
  templates         --scene-id ID [--page-number N] [--page-size N]
  create-template   --template-sql SQL --simple-query [--template-name NAME]
  describe-template [--template-name NAME] [--page-number N] [--page-size N]
  update-template   --template-id ID --simple-query [--template-name NAME] [--template-sql SQL]
  delete-template   [--template-id ID]
  get-template      --template-id ID
  create-history    --simple-query [--query-sql SQL] [--dry-run]
  describe-history
  delete-history    --query-id ID
  lifecycle         [--resource-type T] [--service-name S]
  data-services     [--max-results N] [--next-token TOKEN]
  governance
  alert-count       [--start-date YYYY-MM-DD] [--end-date YYYY-MM-DD]
  log-count         [--start-date YYYY-MM-DD] [--end-date YYYY-MM-DD]
`

func main() {
	if len(os.Args) < 2 {
		fmt.Fprint(os.Stderr, usage)
		os.Exit(2)
	}
	client, err := newClient()
	must(err)
	op, args := os.Args[1], os.Args[2:]
	var body interface{}

	switch op {
	case "scenes":
		fs := flag.NewFlagSet(op, flag.ExitOnError)
		search := fs.String("search-code", "", "optional search code")
		_ = fs.Parse(args)
		req := &actiontrail.DescribeScenesRequest{SearchCode: str(search)}
		resp, err := client.DescribeScenes(req)
		must(err)
		body = resp.Body

	case "templates":
		fs := flag.NewFlagSet(op, flag.ExitOnError)
		scene := fs.String("scene-id", "", "required scene id")
		page := fs.Int("page-number", 0, "optional page number")
		size := fs.Int("page-size", 0, "optional page size")
		_ = fs.Parse(args)
		require(*scene, "scene-id")
		req := &actiontrail.DescribeSearchTemplatesRequest{
			SceneId:    tea.String(*scene),
			PageNumber: int32p(*page),
			PageSize:   int32p(*size),
		}
		resp, err := client.DescribeSearchTemplates(req)
		must(err)
		body = resp.Body

	case "create-template":
		fs := flag.NewFlagSet(op, flag.ExitOnError)
		sql := fs.String("template-sql", "", "required SQL text")
		name := fs.String("template-name", "", "optional template name")
		simple := fs.Bool("simple-query", false, "required: simple query mode")
		_ = fs.Parse(args)
		require(*sql, "template-sql")
		req := &actiontrail.CreateAdvancedQueryTemplateRequest{
			TemplateSql:  tea.String(*sql),
			TemplateName: str(name),
			SimpleQuery:  tea.Bool(*simple),
		}
		resp, err := client.CreateAdvancedQueryTemplate(req)
		must(err)
		body = resp.Body

	case "describe-template":
		fs := flag.NewFlagSet(op, flag.ExitOnError)
		name := fs.String("template-name", "", "optional template name")
		page := fs.Int64("page-number", 0, "optional page number")
		size := fs.Int64("page-size", 0, "optional page size")
		_ = fs.Parse(args)
		req := &actiontrail.DescribeAdvancedQueryTemplateRequest{
			TemplateName: str(name),
			PageNumber:   int64p(*page),
			PageSize:     int64p(*size),
		}
		resp, err := client.DescribeAdvancedQueryTemplate(req)
		must(err)
		body = resp.Body

	case "update-template":
		fs := flag.NewFlagSet(op, flag.ExitOnError)
		id := fs.String("template-id", "", "required template id")
		sql := fs.String("template-sql", "", "optional SQL text")
		name := fs.String("template-name", "", "optional template name")
		simple := fs.Bool("simple-query", false, "required: simple query mode")
		_ = fs.Parse(args)
		require(*id, "template-id")
		req := &actiontrail.UpdateAdvancedQueryTemplateRequest{
			TemplateId:   tea.String(*id),
			TemplateSql:  str(sql),
			TemplateName: str(name),
			SimpleQuery:  tea.Bool(*simple),
		}
		resp, err := client.UpdateAdvancedQueryTemplate(req)
		must(err)
		body = resp.Body

	case "delete-template":
		fs := flag.NewFlagSet(op, flag.ExitOnError)
		id := fs.String("template-id", "", "optional template id")
		_ = fs.Parse(args)
		resp, err := client.DeleteAdvancedQueryTemplate(&actiontrail.DeleteAdvancedQueryTemplateRequest{
			TemplateId: str(id),
		})
		must(err)
		body = resp.Body

	case "get-template":
		fs := flag.NewFlagSet(op, flag.ExitOnError)
		id := fs.String("template-id", "", "required template id")
		_ = fs.Parse(args)
		require(*id, "template-id")
		resp, err := client.GetAdvancedQueryTemplate(&actiontrail.GetAdvancedQueryTemplateRequest{
			TemplateId: tea.String(*id),
		})
		must(err)
		body = resp.Body

	case "create-history":
		fs := flag.NewFlagSet(op, flag.ExitOnError)
		sql := fs.String("query-sql", "", "optional SQL text")
		simple := fs.Bool("simple-query", false, "required: simple query mode")
		dry := fs.Bool("dry-run", false, "optional dry run")
		_ = fs.Parse(args)
		req := &actiontrail.CreateAdvancedQueryHistoryRequest{
			QuerySql:    str(sql),
			SimpleQuery: tea.Bool(*simple),
			DryRun:      tea.Bool(*dry),
		}
		resp, err := client.CreateAdvancedQueryHistory(req)
		must(err)
		body = resp.Body

	case "describe-history":
		resp, err := client.DescribeAdvancedQueryHistory()
		must(err)
		body = resp.Body

	case "delete-history":
		fs := flag.NewFlagSet(op, flag.ExitOnError)
		id := fs.String("query-id", "", "required query id")
		_ = fs.Parse(args)
		require(*id, "query-id")
		resp, err := client.DeleteAdvancedQueryHistory(&actiontrail.DeleteAdvancedQueryHistoryRequest{
			QueryId: tea.String(*id),
		})
		must(err)
		body = resp.Body

	case "lifecycle":
		fs := flag.NewFlagSet(op, flag.ExitOnError)
		rt := fs.String("resource-type", "", "optional resource type")
		svc := fs.String("service-name", "", "optional service name")
		_ = fs.Parse(args)
		resp, err := client.DescribeResourceLifeCycleEvents(&actiontrail.DescribeResourceLifeCycleEventsRequest{
			ResourceType: str(rt),
			ServiceName:  str(svc),
		})
		must(err)
		body = resp.Body

	case "data-services":
		fs := flag.NewFlagSet(op, flag.ExitOnError)
		max := fs.Int("max-results", 0, "optional max results")
		token := fs.String("next-token", "", "optional pagination token")
		_ = fs.Parse(args)
		resp, err := client.ListDataEventServices(&actiontrail.ListDataEventServicesRequest{
			MaxResults: int32p(*max),
			NextToken:  str(token),
		})
		must(err)
		body = resp.Body

	case "governance":
		resp, err := client.GetGovernanceMetrics()
		must(err)
		body = resp.Body

	case "alert-count":
		fs := flag.NewFlagSet(op, flag.ExitOnError)
		start := fs.String("start-date", "", "optional start date")
		end := fs.String("end-date", "", "optional end date")
		_ = fs.Parse(args)
		resp, err := client.DescribeUserAlertCount(&actiontrail.DescribeUserAlertCountRequest{
			StartDate: str(start),
			EndDate:   str(end),
		})
		must(err)
		body = resp.Body

	case "log-count":
		fs := flag.NewFlagSet(op, flag.ExitOnError)
		start := fs.String("start-date", "", "optional start date")
		end := fs.String("end-date", "", "optional end date")
		_ = fs.Parse(args)
		resp, err := client.DescribeUserLogCount(&actiontrail.DescribeUserLogCountRequest{
			StartDate: str(start),
			EndDate:   str(end),
		})
		must(err)
		body = resp.Body

	default:
		fmt.Fprintf(os.Stderr, "unknown op %q\n\n%s", op, usage)
		os.Exit(2)
	}

	out, _ := json.MarshalIndent(body, "", "  ")
	fmt.Println(string(out))
}

func newClient() (*actiontrail.Client, error) {
	id := os.Getenv("ALIBABA_CLOUD_ACCESS_KEY_ID")
	secret := os.Getenv("ALIBABA_CLOUD_ACCESS_KEY_SECRET")
	if id == "" || secret == "" {
		return nil, fmt.Errorf("ALIBABA_CLOUD_ACCESS_KEY_ID and ALIBABA_CLOUD_ACCESS_KEY_SECRET must be set")
	}
	return actiontrail.NewClient(&openapi.Config{
		AccessKeyId:     tea.String(id),
		AccessKeySecret: tea.String(secret),
		Endpoint:        tea.String("actiontrail.aliyuncs.com"),
	})
}

func must(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, "ERROR:", err)
		os.Exit(1)
	}
}

func str(v *string) *string {
	if v == nil || *v == "" {
		return nil
	}
	return v
}

func int32p(v int) *int32 {
	if v == 0 {
		return nil
	}
	return tea.Int32(int32(v))
}

func int64p(v int64) *int64 {
	if v == 0 {
		return nil
	}
	return tea.Int64(v)
}

func require(v, name string) {
	if v == "" {
		fmt.Fprintf(os.Stderr, "missing required --%s\n", name)
		os.Exit(2)
	}
}
```

### 3. Build and run

```bash
go build -o advanced_query advanced_query.go
go vet ./...

# discovery / read-only
./advanced_query scenes
./advanced_query templates --scene-id <scene-id> --page-size 20
./advanced_query describe-template --template-name <name>
./advanced_query get-template --template-id <id>
./advanced_query describe-history
./advanced_query lifecycle --service-name ecs
./advanced_query data-services --max-results 50
./advanced_query governance
./advanced_query alert-count --start-date 2026-11-01 --end-date 2026-12-01
./advanced_query log-count --start-date 2026-11-01 --end-date 2026-12-01

# writes (confirm first)
./advanced_query create-template --template-sql 'SELECT * FROM actiontrail_event LIMIT 10' --simple-query
./advanced_query update-template --template-id <id> --template-name renamed --simple-query
./advanced_query delete-template --template-id <id>
./advanced_query create-history --query-sql 'SELECT * FROM actiontrail_event LIMIT 10' --simple-query --dry-run
./advanced_query delete-history --query-id <id>
```

## Request Field Matrix

Field names and types below come from the v3.5.0 Go SDK structs (`go doc`).

| Op | Request Struct | Fields (type; required) |
|---|---|---|
| scenes | `DescribeScenesRequest` | `SearchCode` (*string; optional) |
| templates | `DescribeSearchTemplatesRequest` | `SceneId` (*string; optional per SDK, pass it), `PageNumber` (*int32), `PageSize` (*int32) |
| create-template | `CreateAdvancedQueryTemplateRequest` | `TemplateSql` (*string; required in practice), `TemplateName` (*string), `SimpleQuery` (*bool) |
| describe-template | `DescribeAdvancedQueryTemplateRequest` | `TemplateName` (*string), `PageNumber` (*int64), `PageSize` (*int64) |
| update-template | `UpdateAdvancedQueryTemplateRequest` | `TemplateId` (*string; required in practice), `TemplateSql` (*string), `TemplateName` (*string), `SimpleQuery` (*bool) |
| delete-template | `DeleteAdvancedQueryTemplateRequest` | `TemplateId` (*string) |
| get-template | `GetAdvancedQueryTemplateRequest` | `TemplateId` (*string; required in practice) |
| create-history | `CreateAdvancedQueryHistoryRequest` | `QuerySql` (*string), `SimpleQuery` (*bool), `DryRun` (*bool) |
| describe-history | *(none)* | method takes no request: `client.DescribeAdvancedQueryHistory()` |
| delete-history | `DeleteAdvancedQueryHistoryRequest` | `QueryId` (*string; required in practice) |
| lifecycle | `DescribeResourceLifeCycleEventsRequest` | `ResourceType` (*string), `ServiceName` (*string) |
| data-services | `ListDataEventServicesRequest` | `MaxResults` (*int32), `NextToken` (*string) |
| governance | *(none)* | method takes no request: `client.GetGovernanceMetrics()` |
| alert-count | `DescribeUserAlertCountRequest` | `StartDate` (*string), `EndDate` (*string) |
| log-count | `DescribeUserLogCountRequest` | `StartDate` (*string), `EndDate` (*string) |

> The SDK tags every field `omitempty`; "required in practice" means the API rejects the call
> without it even though Go compiles with the field unset.

## Validate

Every run prints the response body as JSON. Check these top-level keys:

| Op | Expected top-level keys | Semantic check |
|---|---|---|
| scenes | `SceneList[]`, `RequestId` | `SceneList` non-empty for a normal account |
| templates | `TemplateList[]`, `PageNumber`, `PageSize`, `RequestId` | templates non-empty when the scene has system templates |
| create-template | `TemplateId`, `TemplateName`, `TemplateSql`, `SimpleQuery`, `RequestId` | keep `TemplateId`; it is the handle for update/get/delete |
| describe-template | `TemplatePage`, `RequestId` | `TemplatePage.TemplateList[]` holds the templates |
| update-template | `TemplateId`, `TemplateName`, `TemplateSql`, `SimpleQuery`, `RequestId` | echoed values equal what you sent |
| delete-template | `RequestId` | follow-up `get-template` returns a not-found error |
| get-template | `TemplateId`, `TemplateName`, `TemplateSql`, `SimpleQuery`, `RequestId` | matches the id you asked for |
| create-history | `QueryId`, `QuerySql`, `SimpleQuery`, `DryRunResult`, `RequestId` | with `--dry-run`, `DryRunResult` explains the SQL without executing it |
| describe-history | `QueryHistoryList[]`, `RequestId` | list contains the `QueryId` just created |
| delete-history | `RequestId` | the id disappears from `describe-history` |
| lifecycle | `Data` (string), `RequestId` | `Data` is a JSON string; parse it a second time |
| data-services | `Data`, `RequestId` | `Data` holds the service list; page with `NextToken` |
| governance | `Data`, `RequestId` | `Data` holds the maturity metrics |
| alert-count | `Data`, `RequestId` | `Data` holds per-day alert counts |
| log-count | `Data`, `RequestId` | `Data` holds per-day log counts |

Automated spot check after a read call:

```bash
./advanced_query scenes | jq -e '.SceneList and .RequestId' >/dev/null && echo VALID
```

## Recover

| Symptom | Error code | Action |
|---|---|---|
| Bad/expired key | `InvalidAccessKeyId.NotFound` / `SignatureDoesNotMatch` | HALT; re-export `ALIBABA_CLOUD_ACCESS_KEY_ID/SECRET` (or STS token) |
| Missing permission | `Forbidden.RAM` | HALT; grant `actiontrail:*` for the needed ops via `alicloud-ram-ops` |
| Rate limited | `Throttling` / `Throttling.User` | Back off exponentially (1s, 2s, 4s…), max 5 retries |
| Bad parameter | `InvalidParameter` / `MissingParameter` | Fix the flag; re-run `./advanced_query <op> --help` |
| Template/history not found | `InvalidTemplateId` / `InvalidQueryId` | Re-list with `describe-template` / `describe-history` |
| Server error | `InternalError` / `ServiceUnavailable` | Retry twice, then HALT and report `RequestId` |

Error taxonomy and the HALT-vs-retry matrix: [failure-recovery.md](failure-recovery.md).
The SDK error string includes the API code, message, and RequestId; copy it into the report.

## Constraints

- `DescribeAdvancedQueryHistory` and `GetGovernanceMetrics` take **no request object**.
- `BasicQuery`/`SimpleQuery` is a plain `*bool`; the SDK will send `false` if you omit it, so
  pass it explicitly for create/update.
- Pagination is server-driven: carry `NextToken` (`data-services`) or `PageNumber`
  (`templates`, `describe-template`) until the response stops returning more.
- Runtime verification against the live endpoint was not possible in the build sandbox
  (no credentials / no DNS to `actiontrail.aliyuncs.com`). The program was verified with
  `go build` and `go vet` against v3.5.0; `./advanced_query governance` reached client
  construction and failed only at DNS resolution.