# WebSocket TTY 交互实现

> **目的**: 如何为 FC Sandbox Sidecar 实现 WebSocket 交互式终端功能。

## 1. 背景

Sandbox 支持通过 WebSocket 进行交互式终端操作（TTY），允许用户在沙箱内执行交互式 shell 命令、系统管理、调试等。这是 Sidecar 最复杂的通信需求。

### 端点

```text
GET wss://{account}.agentrun-data.{region}.aliyuncs.com/sandboxes/{sandboxId}/processes/tty?protocol=json&tenantId={accountID}
```

> 握手必须使用 `wss://` scheme。用 `https://` 发起带 `Upgrade: websocket` 的请求会在握手阶段失败（scheme 不匹配被拒），拿不到 101 Switching Protocols。

### 连接要求

| 要求 | 值 |
|---|---|
| `Connection` | `Upgrade` |
| `Upgrade` | `websocket` |
| `Sec-WebSocket-Key` | Base64 编码的随机 16 字节 |
| `Sec-WebSocket-Version` | `13` |
| `Authorization` | `ACS3-HMAC-SHA256` 签名（见 `references/auth-signing.md`） |

## 2. Go 实现

### 2.1 使用 gorilla/websocket

```go
// internal/handler/websocket.go
package handler

import (
	"net/http"
	"sync"

	"sandbox-sidecar/internal/auth"

	"github.com/gorilla/websocket"
	"go.uber.org/zap"
)

var upgrader = websocket.Upgrader{
	ReadBufferSize:  1024,
	WriteBufferSize: 1024,
	CheckOrigin: func(r *http.Request) bool {
		return true // 生产环境应限制来源
	},
}

// signWebSocketHeaders 为 WS 握手生成 ACS3-HMAC-SHA256 签名 header。
// 与 references/auth-signing.md 的 Signer.Sign 完全一致：GET + 空 body（HashedPayload = SHA256("")），
// Sign 负责补齐 Authorization / X-Acs-Date / X-Acs-Content-Sha256。
func signWebSocketHeaders(signer *auth.Signer, targetURL, accountID string) (http.Header, error) {
	req, err := http.NewRequest(http.MethodGet, targetURL, nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("X-Acs-Parent-Id", accountID)
	if err := signer.Sign(req, nil); err != nil {
		return nil, err
	}
	return req.Header, nil
}

// HandleWebSocket 代理 WebSocket TTY 连接
func HandleWebSocket(w http.ResponseWriter, r *http.Request, signer *auth.Signer, targetURL, accountID string, logger *zap.Logger) {
	// 1. 验证 tenantId 参数，确保租户隔离
	// targetURL 会把调用方传入的 tenantId 原样转发给上游，
	// 因此这里必须拒绝 tenantId != 本地 accountID 的请求。
	tenantID := r.URL.Query().Get("tenantId")
	if tenantID == "" || tenantID != accountID {
		logger.Warn("websocket unauthorized: invalid tenantId",
			zap.String("tenantId", tenantID),
			zap.String("expected", accountID))
		http.Error(w, "unauthorized", http.StatusUnauthorized)
		return
	}

	// 2. 升级客户端连接
	clientConn, err := upgrader.Upgrade(w, r, nil)
	if err != nil {
		logger.Error("websocket upgrade failed", zap.Error(err))
		return
	}
	defer clientConn.Close()

	// 3. 连接到上游 Sandbox WebSocket 端点（必须带 ACS3 签名）
	// targetURL 由调用方构造，已包含 protocol 与 tenantId：
	//   wss://{account}.agentrun-data.{region}.aliyuncs.com/sandboxes/{sandboxId}/processes/tty?protocol=json&tenantId={accountID}
	// 上游必须带 Authorization / X-Acs-Date / X-Acs-Content-Sha256 / X-Acs-Parent-Id；
	// 未签名的 Dial 会被 401 拒绝。
	headers, err := signWebSocketHeaders(signer, targetURL, accountID)
	if err != nil {
		logger.Error("upstream websocket sign failed", zap.Error(err))
		clientConn.WriteMessage(websocket.CloseMessage, websocket.FormatCloseMessage(websocket.CloseInternalServerErr, "sign failed"))
		return
	}
	serverConn, _, err := websocket.DefaultDialer.Dial(targetURL, headers)
	if err != nil {
		logger.Error("upstream websocket connect failed", zap.Error(err))
		clientConn.WriteMessage(websocket.CloseMessage, websocket.FormatCloseMessage(websocket.CloseInternalServerErr, "connect upstream failed"))
		return
	}
	defer serverConn.Close()

	// 4. 双向代理
	// 关键：任一侧断开后必须关闭对端，否则另一个 goroutine 会永远阻塞在
	// ReadMessage 上，wg.Wait() 永不返回——连接残留在 Prometheus 计数里，直到进程重启。
	var once sync.Once
	shutdown := func() {
		once.Do(func() {
			clientConn.Close()
			serverConn.Close()
		})
	}
	defer shutdown()

	var wg sync.WaitGroup
	wg.Add(2)

	// 客户端 → 上游
	go func() {
		defer wg.Done()
		defer shutdown()
		for {
			msgType, msg, err := clientConn.ReadMessage()
			if err != nil {
				return
			}
			if err := serverConn.WriteMessage(msgType, msg); err != nil {
				return
			}
		}
	}()

	// 上游 → 客户端
	go func() {
		defer wg.Done()
		defer shutdown()
		for {
			msgType, msg, err := serverConn.ReadMessage()
			if err != nil {
				return
			}
			if err := clientConn.WriteMessage(msgType, msg); err != nil {
				return
			}
		}
	}()

	wg.Wait()
}
```

### 2.2 TTY 消息格式（JSON 模式）

业务侧通过 Sidecar 发送/接收的 JSON 消息：

| 消息类型 | 方向 | 字段 | 说明 |
|---|---|---|---|
| `input` | 业务 → Sandbox | `{type: "input", data: "ls -la\n"}` | 发送击键/命令 |
| `output` | Sandbox → 业务 | `{type: "output", data: "total 24...", stream: "stdout"}` | 接收终端输出 |
| `resize` | 业务 → Sandbox | `{type: "resize", rows: 24, cols: 80}` | 调整终端尺寸 |
| `status` | Sandbox → 业务 | `{type: "status", message: "..."}` | 终端状态变更 |
| `ping`/`pong` | 双向 | `{type: "ping"}` / `{type: "pong"}` | 心跳保活 |
| `connectionEstablished` | Sandbox → 业务 | `{type: "connectionEstablished", sessionId: "..."}` | 连接确认 |
| `timeoutWarning` | Sandbox → 业务 | `{type: "timeoutWarning", seconds: 30}` | 超时警告 |
| `connectionClosing` | Sandbox → 业务 | `{type: "connectionClosing"}` | 连接关闭通知 |

### 2.3 心跳保活实现

```go
// keepalive 双向心跳：Sidecar 每 30s 向下游客户端发 Ping；
// 同时给上游连接设置读超时（120s），无帧则判定死链并关闭。
// 注意：gorilla 的 WriteControl 与 ReadMessage 不能并发调用，
// 因此 ping 必须在独立 goroutine 里、且用 SetWriteDeadline 限时。
func startKeepalive(clientConn, serverConn *websocket.Conn, done <-chan struct{}) {
	go func() {
		ticker := time.NewTicker(30 * time.Second)
		defer ticker.Stop()
		for {
			select {
			case <-ticker.C:
				_ = clientConn.WriteControl(websocket.PingMessage, nil, time.Now().Add(10*time.Second))
			case <-done:
				return
			}
		}
	}()
	// 上游 90s 无心跳发警告、120s 断开（与 §4 的阈值一致）
	serverConn.SetReadLimit(1 << 20)
	_ = serverConn.SetReadDeadline(time.Now().Add(120 * time.Second))
	serverConn.SetPongHandler(func(string) error {
		return serverConn.SetReadDeadline(time.Now().Add(120 * time.Second))
	})
}
```

> 上游 90s 的“警告”由 `timeoutWarning` 消息下发（见 §2.2 消息表），不是独立定时器；Sidecar 只需在转发时原样透传该帧。

## 3. Python 实现

### 3.1 使用 websockets 库

```python
import asyncio
import websockets
from fastapi import WebSocket, WebSocketDisconnect


async def proxy_websocket(client_ws: WebSocket, target_url: str, headers: dict) -> None:
    """代理 WebSocket TTY 连接。websockets>=12 用 additional_headers（extra_headers 已废弃）。"""
    async with websockets.connect(target_url, additional_headers=headers) as upstream:
        async def client_to_upstream() -> None:
            try:
                while True:
                    await upstream.send(await client_ws.receive_text())
            except WebSocketDisconnect:
                return
            except websockets.ConnectionClosed:
                return

        async def upstream_to_client() -> None:
            try:
                async for message in upstream:
                    await client_ws.send_text(message)
            except websockets.ConnectionClosed:
                return

        await asyncio.gather(client_to_upstream(), upstream_to_client())


@app.websocket("/ws/tty/{sandbox_id}")
async def tty_websocket(websocket: WebSocket, sandbox_id: str) -> None:
    await websocket.accept()

    target = (
        f"wss://{settings.data_endpoint}/sandboxes/{sandbox_id}/processes/tty"
        f"?protocol=json&tenantId={settings.account_id}"
    )
    # 握手头必须带 ACS3 签名：Authorization / X-Acs-Date / X-Acs-Content-Sha256 / X-Acs-Parent-Id。
    # 用 python-implementation.md 的 AgentRunSigner.sign 生成，未签名的握手会被 401 拒绝。
    headers = signer.sign("GET", f"/sandboxes/{sandbox_id}/processes/tty",
                          "protocol=json", b"", settings.data_endpoint)
    await proxy_websocket(websocket, target, headers)
```

> **版本约束**：`websockets.connect(..., additional_headers=...)` 需要 `websockets>=12`（本 skill requirements.txt 已钉 `12.0`）。Starlette 的 `WebSocket` 没有异步迭代器，必须用 `receive_text()` 循环——写成 `async for message in websocket` 会在运行时报 `TypeError`。

### 3.2 FastAPI + httpx-ws 完整实现

```python
# 备选方案：httpx-ws（pip install httpx-ws）。当上游需要 httpx 的代理/超时配置时使用。
from fastapi import WebSocket, WebSocketDisconnect
import asyncio
import httpx
from httpx_ws import aconnect_ws, WebSocketDisconnect as HttpxWsDisconnect


@app.websocket("/ws/tty/{sandbox_id}")
async def tty_ws(websocket: WebSocket, sandbox_id: str) -> None:
    await websocket.accept()

    target = f"wss://{settings.data_endpoint}/sandboxes/{sandbox_id}/processes/tty"
    params = {"protocol": "json", "tenantId": settings.account_id}
    # 与 §3.1 一致：握手头必须由 signer 生成的 ACS3 签名组成，不能只带 X-Acs-Parent-Id
    headers = signer.sign("GET", f"/sandboxes/{sandbox_id}/processes/tty",
                          "protocol=json", b"", settings.data_endpoint)

    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0)) as http_client:
        try:
            async with aconnect_ws(
                target, http_client, params=params, additional_headers=headers
            ) as upstream_ws:
                async def forward_client() -> None:
                    try:
                        while True:
                            await upstream_ws.send_text(await websocket.receive_text())
                    except (WebSocketDisconnect, HttpxWsDisconnect):
                        return

                async def forward_upstream() -> None:
                    try:
                        while True:
                            await websocket.send_text(await upstream_ws.receive_text())
                    except (WebSocketDisconnect, HttpxWsDisconnect):
                        return

                await asyncio.gather(forward_client(), forward_upstream())
        except Exception as exc:  # 上游握手失败等：记录后关闭客户端连接
            logger.error("tty proxy failed", error=str(exc))
            await websocket.close()
```

## 4. 心跳保活机制

| 参数 | 值 | 说明 |
|---|---|---|
| 客户端 ping 间隔 | **30 秒** | 必须每 30 秒发一次 ping |
| 服务器超时警告 | **90 秒** | 无心跳 90 秒后发警告 |
| 服务器断开 | **120 秒** | 无心跳 120 秒后强制关闭 |
| 断连后果 | **TTY 进程销毁** | 所有正在运行的命令立即停止 |

### 缓解措施

```bash
# 在上游 TTY 中使用 screen/tmux 创建持久会话
# 即使 WebSocket 断开，屏幕会话仍存活
screen -S sandbox-session
# 重连后: screen -r sandbox-session
```

## 5. 文本模式 vs JSON 模式

| 模式 | 参数 | 说明 | 性能 |
|---|---|---|---|
| **JSON** | `?protocol=json` | 结构化消息，易于调试 | 中 |
| **Text** | `?protocol=text` | 直接终端输出（含 ANSI），xterm.js 兼容 | 高 |

**推荐**: 使用 JSON 模式进行开发和调试，生产环境如果需要低延迟可切换到 text 模式。

## 6. 安全注意事项

1. **WebSocket 握手同样需要 ACS3 签名**：`Sec-WebSocket-Key` 只服务握手本身，请求头仍必须带 `Authorization` / `X-Acs-Date` / `X-Acs-Content-Sha256` / `X-Acs-Parent-Id`；未签名的 `Dial` 会被 401 拒绝
2. **tenantId 是签名之外的租户隔离校验**：除签名外还必须校验 `tenantId={accountID}` 与本地账号一致，它不能替代签名
3. **敏感命令过滤**：如需限制，可在 Sidecar 中拦截 `input` 消息并过滤危险命令
4. **连接限制**：每个 Sandbox 的 TTY 连接数应有限制，防止资源耗尽
