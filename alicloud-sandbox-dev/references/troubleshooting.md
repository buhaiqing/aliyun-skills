# 故障排查

> **目的**: Sidecar 开发完成后，按「现象 → 定位方法 → 根因 → 修复」排查线上问题。
> 完整错误码表见 [api-reference.md §4](api-reference.md)。

## 1. 按现象定位

| 现象 | 首要检查 | 常见根因 | 修复 |
|---|---|---|---|
| 403 `SignatureDoesNotMatch` | 打印 Sidecar 实际发出的 canonical request（method/uri/query/headers/signedHeaders/bodyHash 六行） | ① header 未小写或值带首尾空格 ② query 未参与签名 ③ `{account}` 占位符未替换 ④ body 读取后未回填 `req.Body` | 对照 [auth-signing.md §1](auth-signing.md) 逐行比对；签名前后 body 必须字节一致 |
| 403 `SignatureDoesNotMatch`，且 canonical headers 里 `host:` 为空 | `grep -n 'req.Host'` 在 signer 里 | 用 `http.NewRequest` 造的请求 `req.Host` 为空，必须用 `req.URL.Host` | 见 [go-implementation.md §3.2](go-implementation.md) |
| 403 `InvalidDate` | 本机时间 `date -u` | 与服务器时间偏差 > 15 分钟 | 同步时钟（NTP），不要改签名有效期 |
| 401 `MissingAuthenticationToken` | Sidecar 日志中的 header 全集 | 只设了 `Authorization`，漏了 `X-Acs-Date` / `X-Acs-Content-Sha256` / `X-Acs-Parent-Id` | 签名函数内一次性设全 |
| 404 路由不命中（`404 page not found`） | 编译时的 Go 版本 `go version` + `go.mod` 的 `go` 行 | Go 1.21 的 `http.ServeMux` 不支持 `"POST /path/{id}"`，会把整串当字面路径，永不命中 | 升级到 Go 1.22+，见 [go-implementation.md §2](go-implementation.md) |
| 数据面全部 404（`/sandboxes/{id}/execute`） | Sidecar 转发的 targetURL | `/execute` 是业务侧别名，上游 canonical 端点是 `/contexts/execute` | 路由层做别名映射 |
| 请求上游丢查询参数（如 `?path=`、`?protocol=json`） | `r.URL.RawQuery` 是否被拼回 | 手写 `TrimPrefix` 拼 URL 时漏了 query | 非空时追加 `?` + `RawQuery` |
| WebSocket 握手 401 | 上游 `Dial` 是否带签名 header | `websocket.Dial(url, nil)` 未签名 | 复用 `Signer.Sign` 生成 header，见 [websocket-tty.md §2.1](websocket-tty.md) |
| WebSocket 握手 101 后立刻断开 | `tenantId` 是否等于本账号 accountID | Sidecar 只做转发，租户隔离靠 tenantId 校验 | 拒绝 `tenantId != accountID` 的请求 |
| 429 且带 `Retry-After` | Sidecar 自身限流桶 | 业务侧突发超过 `RateLimitRPS` | 调大 `RateLimitRPS`，或在客户端退避；**不要**在 Sidecar 内对 POST 自动重试 |
| 429 `QuotaExceeded` | 上游返回体 `error.code` | 模板/沙箱配额打满 | 提配额工单，或清理不用的模板 |
| 400 `SandboxNotReady` | `GET /sandboxes/{id}` 的 `status` | 沙箱还在 `CREATING`，或不是 `READY` 就调 pause/execute | 轮询至 `READY`（5s 间隔，上限 120s） |
| 400 `SandboxNotHibernated` 等状态错误 | `GET /sandboxes/{id}` 的 `status` | 对非 `READY` 调 `pause`，或对非 `PAUSED` 调 `resume` | 先 `pause`（PUT）再 `resume`（PUT） |
| 400 `SandboxTerminated` | 同上，看 `endedAt` | 沙箱已因 idle timeout / 6h 硬上限 / Stop 终止 | 不可恢复，只能重建 |
| 400 `ExecutionTimeout` | 执行体代码复杂度 | 单次执行超过 30 秒上限 | 拆分任务；长任务走进程管理 + 轮询 |
| 404 `TemplateNotFound` | `GET /templates/{name}` | 模板名拼错或已被删 | 先 `GET /templates` 确认 |
| 409 `TemplateAlreadyExists` | 上游返回体 | 同名模板已存在（创建非幂等） | 换名，或改用 `UpdateTemplate` |
| 409 `TemplateDependencyExists` | `GET /sandboxes?templateName=` | 仍有沙箱在用该模板 | 先删除依赖的 Sandbox 再删模板 |
| 413 文件过大 | `Content-Length` | 单文件超过 100MB | 分片：`filesystem/upload` 分批传 |
| 507 存储不足 | `du -sh /workspace` | 沙箱磁盘写满 | 清理 `filesystem/remove` 后重试 |
| 500 `InternalError` | 上游 requestId | 上游偶发 | 仅对 GET / 幂等 DELETE 指数退避重试（≤3 次） |
| 502（Sidecar 自己返回） | Sidecar 日志 `upstream error` | 上游连接失败 / Sidecar `http.Client` 超时 | Sidecar 上游超时必须 < 30s（数据面网关硬限制 30s） |

## 2. 诊断命令

```bash
# 1. Sidecar 是否健康
curl -s http://localhost:8080/healthz
# 预期: {"status":"ok","service":"sandbox-sidecar"}

# 2. 上游是否可达（不签名，只看连通性；401 说明网络通）
curl -s -o /dev/null -w '%{http_code}\n' https://agentrun.<region>.aliyuncs.com/2025-09-10/templates

# 3. 本机时间与签名时间偏差（应 < 15 分钟）
date -u +%Y%m%dT%H%M%SZ

# 4. 日志中检索签名失败（确认日志已脱敏，不含 Authorization 明文）
grep -i 'sign' /var/log/sandbox-sidecar.log | tail -20
```

## 3. 排查纪律

1. **先看 canonical request，再看签名**：99% 的 403 是拼串不一致，不是密钥错误。
2. **不要靠重试解决 4xx**：4xx 是客户端形态错误，重试只会放大计费与日志噪声。
3. **日志永不含凭据**：`Authorization`、`X-Acs-Content-Sha256`、`Credential=` 后的 AK 段一律替换为 `***MASKED***`（[credential-masking.md](../../alicloud-skill-generator/references/credential-masking.md)）。
4. **区分「Sidecar 返回的错」和「上游透传的错」**：Sidecar 自己产生的错误都是 502/500/429 且 body 为 `{"error": "..."}`；上游错误保留 `error.code`。