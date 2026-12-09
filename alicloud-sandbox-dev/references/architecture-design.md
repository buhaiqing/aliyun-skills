# Architecture Design Guide

> **Purpose**: How to design the FC Sandbox Sidecar proxy architecture for Go/Python implementations.

## 1. Why Sidecar?

### Problem Statement

Java business containers calling AgentRun Sandbox APIs directly face these challenges:

- Complex ACS3-HMAC-SHA256 signing (~250 lines of Java code)
- AK/SK credential exposure risk in application memory
- Each language must re-implement signing logic
- WebSocket TTY handling in Java adds dependency complexity
- API changes require code changes in every service

### Solution: Sidecar Proxy Pattern

```text
┌─────────────────────────────────────────────────────────────────┐
│                      K8s Pod / FC Container                      │
│                                                                 │
│  ┌──────────────────────┐    ┌───────────────────────────────┐  │
│  │  Java Business        │    │  Sidecar Container             │  │
│  │  Container            │    │  (Go or Python)                │  │
│  │                      │    │                               │  │
│  │  ┌────────────────┐  │    │  ┌─────────────────────────┐ │  │
│  │  │ SandboxClient   │──┼────┼─►│  HTTP/gRPC Listener      │ │  │
│  │  │ (lightweight)   │  │    │  │  (localhost:8080)       │ │  │
│  │  └────────────────┘  │    │  └─────────────────────────┘ │  │
│  │  - No AK/SK          │    │                               │  │
│  │  - No signing        │    │  ┌─────────────────────────┐ │  │
│  │  - No API awareness  │    │  │  Auth Manager            │ │  │
│  └──────────────────────┘    │  │  - AK/SK storage         │ │  │
│                              │  │  - STS token rotation    │ │  │
│                              │  │  - Signature generation  │ │  │
│                              │  └─────────────────────────┘ │  │
│                              │                               │  │
│                              │  ┌─────────────────────────┐ │  │
│                              │  │  Request Router          │ │  │
│                              │  │  - Control plane → API   │ │  │
│                              │  │  - Data plane → API      │ │  │
│                              │  │  - Region from env       │ │  │
│                              │  └─────────────────────────┘ │  │
│                              │                               │  │
│                              │  ┌─────────────────────────┐ │  │
│                              │  │  Resilience Layer        │ │  │
│                              │  │  - Rate limiter (429)    │ │  │
│                              │  │  - No POST auto-retry    │ │  │
│                              │  └─────────────────────────┘ │  │
│                              │                               │  │
│                              │  ┌─────────────────────────┐ │  │
│                              │  │  Observability           │ │  │
│                              │  │  - Prometheus /metrics   │ │  │
│                              │  │  - OpenTelemetry tracing │ │  │
│                              │  └─────────────────────────┘ │  │
│                              └───────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                                      │
                                      │ (HTTPS with signing)
                                      ▼
                    ┌─────────────────────────────────┐
                    │  Aliyun AgentRun API             │
                    │  Control: agentrun.{region}...   │
                    │  Data: {account}.agentrun-data...│
                    └─────────────────────────────────┘
```

> **弹性边界**：只实现限流（超限 429 + `Retry-After: 1`）。**不对 POST 自动重试**——创建模板 / 创建 Sandbox 非幂等，自动重试会重复下单计费；5xx 的交由业务侧按 [api-reference.md §4.3](api-reference.md) 的重试策略处理。熔断器（circuit breaker）不引入：Sidecar 是进程内、低扇出代理，熔断的状态机维护成本高于收益。

## 2. Deployment Mode Decision Matrix

| Factor | Sidecar (Same Pod) | Independent Deployment |
|--------|--------------------|----------------------|
| **Latency** | < 1ms (localhost/UDS) | 2-5ms (K8s network) |
| **Credential Isolation** | Same Pod Secret | Complete isolation |
| **Resource Overhead** | Per-Pod (~50MB) | Shared (1 instance → N pods) |
| **Scaling** | 1:1 with business pods | Independent scaling |
| **FC Compatibility** | Needs FC Sidecar support | ✅ Always works |
| **Recommended For** | High-frequency K8s calls | Low-frequency, FC environments |

**Decision**: For low-frequency usage + FC environment → **Independent Deployment** is recommended.

## 3. Core Module Architecture

### 3.1 Module Dependency Graph

```text
                    ┌─────────────┐
                    │   main()    │
                    │   entry     │
                    └──────┬──────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
              ▼            ▼            ▼
      ┌──────────────┐ ┌──────────┐ ┌──────────────┐
      │ HTTP Server   │ │ Config   │ │ Logger       │
      │ (net/http)    │ │ (env)    │ │ (zap)        │
      └──────┬───────┘ └──────────┘ └──────────────┘
             │
      ┌──────┴───────┐
      │  Middleware   │
      │  Chain        │
      └──────┬───────┘
             │
    ┌────────┴────────┐
    │                 │
    ▼                 ▼
┌───────┐       ┌──────────┐
│ Auth  │       │ Rate     │
│Signing│       │Limit     │
└───┬───┘       └──────────┘
    │
    ▼
┌──────────────────┐
│  Request Router  │
├──────────────────┤
│ Control Plane    │──► agentrun.{region}.aliyuncs.com
│ Data Plane       │──► {account}.agentrun-data.{region}.aliyuncs.com
│ WebSocket Proxy  │──► WS upgrade + proxy
└──────────────────┘
```

### 3.2 Module Responsibilities

| Module | Go Implementation | Python Implementation |
|--------|-------------------|----------------------|
| HTTP Server | `net/http` (stdlib) | `FastAPI` |
| Auth Manager | Custom HMAC-SHA256 | `hmac` + `hashlib` (stdlib) |
| Rate Limiter | stdlib buffered channel + `time.Ticker` | `asyncio.Semaphore`（`aioratelimit` 不在基线依赖中） |
| Config | `os.Getenv`（环境变量） | `pydantic-settings` |
| Logger | `go.uber.org/zap` | `structlog` |
| Prometheus | `prometheus/client_golang` | `prometheus_client` |
| OTel | `go.opentelemetry.io/otel` | `opentelemetry-api` |

> 熔断器（circuit breaker）不在当前实现范围内：Sidecar 的失败面主要是上游 4xx/5xx 与网络超时，重试策略见 [api-reference.md §4.3](api-reference.md)。不要引入未实现的 `gobreaker` / `circuitbreaker` 依赖。

## 4. Communication Protocols

| Protocol | Use Case | Business-Side Interface |
|----------|----------|------------------------|
| **HTTP REST** | Control plane, simple data plane calls | `POST /api/sandbox/v1/sandboxes` |
| **WebSocket** | Interactive TTY sessions | `WS /ws/tty/{sandboxId}` |
| **Unix Domain Socket** | Same-host ultra-low-latency | `http+unix:///tmp/sandbox.sock` |

### API Design Pattern (Business → Sidecar)

```yaml
# Sidecar exposes simplified endpoints to business applications
# Business never sees: signing, region URLs, account IDs

GET  /api/sandbox/v1/templates          → GET  agentrun.{region}/.../templates
POST /api/sandbox/v1/templates          → POST agentrun.{region}/.../templates
DELETE /api/sandbox/v1/templates/:id    → DELETE agentrun.{region}/.../templates/:id

POST /api/sandbox/v1/sandboxes          → POST agentrun.{region}/.../sandboxes
POST /api/sandbox/v1/sandboxes/:id/stop → POST agentrun.{region}/.../sandboxes/:id/stop
DELETE /api/sandbox/v1/sandboxes/:id    → DELETE agentrun.{region}/.../sandboxes/:id

POST /api/sandbox/v1/sandboxes/:id/execute    → POST {account}.agentrun-data....
GET  /api/sandbox/v1/sandboxes/:id/health     → GET {account}.agentrun-data....
GET  /api/sandbox/v1/sandboxes/:id/files      → GET {account}.agentrun-data....
POST /api/sandbox/v1/sandboxes/:id/files      → POST {account}.agentrun-data....
WS   /ws/tty/:id                             → WS {account}.agentrun-data....

GET  /metrics                          → Prometheus metrics endpoint
GET  /healthz                          → Sidecar health check
```

## 5. State Synchronization Architecture

Sidecar 不持久化沙箱状态，一律以 AgentRun 控制面（`GET /2025-09-10/sandboxes/{sandboxId}`）为准。Sidecar 只做**短 TTL 缓存 + 事件通知**，因为 Java 业务侧不应该直接轮询上游 API（会放大 N 倍请求并暴露 AK/SK）。

| 关注点 | Go | Python |
|---|---|---|
| 轮询 | `time.Ticker`（5–10s） | `asyncio.create_task` + `asyncio.sleep` |
| 状态存储 | `sync.Map`（key = sandboxId） | `dict` + `asyncio.Lock` |
| 变更通知 | channel 广播 | `asyncio.Event` |
| 多 Pod 去重 | Redis 分布式锁（`SET NX PX`） | `redis.asyncio` 同语义 |

**边界**：缓存 TTL 必须小于 `sandboxIdleTimeoutInSeconds`，否则业务侧会读到已终止实例的过期状态；沙箱进入 `TERMINATED` 后立即从缓存删除，不保留墓碑。多 Pod 场景必须加分布式锁，否则轮询请求数随 Pod 数线性放大。

## 6. Security Considerations

1. **AK/SK must never leave the Sidecar**
2. **Use STS temporary credentials** when possible (auto-rotate every 1 hour)
3. **Encrypt sensitive data** in transit (HTTPS mandatory)
4. **Implement rate limiting** to prevent abuse
5. **Log sanitized requests** — never log Authorization headers or body content containing credentials

## 7. Technology Selection Summary

| Decision | Recommendation | Reasoning |
|----------|----------------|-----------|
| **Language** | Go | Single binary, goroutines, mature HTTP lib |
| **Deployment** | Independent Deployment (for FC) | Better compatibility, resource efficiency |
| **Protocol** | HTTP REST + WebSocket | Simple for Java clients, good WS support |
| **Signing** | Custom HMAC-SHA256 | No official AgentRun SDK exists yet |
| **State Sync** | Background ticker + event channels | Low overhead, event-driven |
