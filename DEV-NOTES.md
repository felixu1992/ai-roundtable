# AI Roundtable - 开发笔记

> 最后更新：2026-05-08
> 目的：更换电脑后新 Claude Code 可直接接手

## 架构速览

```
用户操作（SolidJS UI）
    ↓ HTTP / SSE
Python 后端（asyncio, 纯标准库）
    ↓ subprocess
CLI Agent（claude CLI / codex CLI）
```

- 后端：`coordinator/server.py`（HTTP server + SSE）
- 核心：`coordinator/orchestrator.py`（多轮讨论、滑动窗口）
- Agent 适配：`coordinator/agents.py`（AgentConfig + AgentSession + AgentRegistry）
- 前端：`app/src/App.tsx`（主界面、SSE 事件处理）
- 桌面壳：`src-tauri/src/backend.rs`（Rust 管理 Python 子进程）

## 已修复的 Bug（2026-05-08）

### Bug 1: on_chunk async/sync 不匹配（最关键）
- **文件**: `coordinator/server.py` → `_run_discussion` 中 `on_chunk`
- **现象**: SSE 中完全没有 `agent_output` 事件
- **原因**: `on_chunk` 是 `async def`，但 `agents.py` 的 `_stream_text` 同步调用 `on_chunk(decoded)`，协程从未 await
- **修复**: 改为 `def on_chunk(...)` + `asyncio.ensure_future(session.emit(...))`

### Bug 2: Codex JSONL 格式不匹配
- **文件**: `coordinator/agents.py` → `_stream_jsonl` / `_parse_jsonl`
- **现象**: Codex 返回的 AI 回复被完全忽略
- **原因**: 代码期望 `{"type":"message","role":"assistant","content":[...]}` 格式，实际输出是 `{"type":"item.completed","item":{"type":"agent_message","text":"..."}}`
- **修复**: 添加 `item.completed` 格式解析

### Bug 3: Claude session ID 格式错误
- **文件**: `coordinator/agents.py` → `AgentSession.__init__`
- **现象**: Claude 面板始终无输出
- **原因**: `uuid.uuid4().hex` 是 32 位无连字符十六进制，Claude CLI 的 `--session-id` 要求带连字符 UUID（`xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`）
- **修复**: `str(uuid.uuid4())`

### Bug 4: stdin drain/close 顺序
- **文件**: `coordinator/agents.py` → `_call_streaming`
- **修复**: `await proc.stdin.drain()` 必须在 `proc.stdin.close()` 之前

### Bug 5: SSE 事件缓冲
- **文件**: `coordinator/server.py` → `DiscussionSession`
- **原因**: 讨论在 POST 后立即开始，SSE 连接建立前的事件丢失
- **修复**: 添加 `_event_buffer`，`emit` 时缓冲，`subscribe` 时回放

### Bug 6: 前端 agent_output 累积竞态
- **文件**: `app/src/App.tsx`
- **修复**: 用 `setAgentStates(prev => ...)` 内部 `prev` 累积，不读外部 signal

### Bug 7: selectedAgents 初始化时序
- **文件**: `app/src/App.tsx` + `app/src/components/NewDiscussion.tsx`
- **修复**: `handleStart(id, agents)` 从 `createDiscussion` 响应立即获取 agents，`onStart` 签名改为 `(id: string, agents: string[]) => void`

## 待解决问题

### 桌面端内容显示仍有问题
用户反馈修复上述 bug 后，Tauri 桌面应用中仍然看不到完整内容。**后端 SSE 已验证正常**（用 curl 直接测试，`agent_output` 事件完整发送）。问题可能出在：

1. **Tauri webview 限制** — CSP 或 webview 对 SSE 的支持问题
2. **Vite 代理 SSE 缓冲** — `http-proxy` 可能缓冲 SSE 响应，导致前端收不到实时事件
3. **前端 SolidJS 响应式** — 事件到达但 UI 未更新

### 排查步骤

**第一步：确认前端能收到 SSE 事件**
在浏览器（不是 Tauri）中打开 `http://localhost:1420`，用 DevTools → Network → EventStream 查看。如果能看到事件，问题在 Tauri webview。

**第二步：如果浏览器也没有事件**
检查 Vite 代理。尝试在 `vite.config.ts` 添加 SSE 相关配置：
```typescript
proxy: {
  '/api': {
    target: 'http://127.0.0.1:8765',
    changeOrigin: true,
  },
}
```
可能需要改为直连后端（不经过 Vite 代理）来测试。

**第三步：如果浏览器有事件但 Tauri 没有**
检查 Tauri CSP 配置（`tauri.conf.json` 中 `app.security.csp`）。可能需要调整 `connect-src`。

### 其他小问题

- `Header` 的 `totalRounds` 传值错误（当前传 `currentRound()`）
- `round_complete` 事件中 summary 阶段 `round=-1`，前端未特殊处理
- 恢复逻辑（`connected` handler 中的 `getDiscussion`）可能与 SSE 缓冲回放冲突

## CLI Agent 调试

两个 CLI 必须能独立运行，否则后端不会有输出：

```bash
# Claude CLI 测试（session-id 必须是标准 UUID 格式）
echo "test" | claude -p --permission-mode plan --session-id $(python3 -c "import uuid;print(uuid.uuid4())")

# Codex CLI 测试（输出 JSONL，关键事件是 item.completed）
echo "test" | codex exec --sandbox read-only --json
```

## 后端 API 速查

```
POST   /api/discussion              创建讨论 → {id, status, agents}
GET    /api/discussion/:id          状态查询 → {status, history, summary, ...}
GET    /api/discussion/:id/events   SSE 实时事件流
POST   /api/discussion/:id/input    提交用户回答
GET    /api/discussion/:id/brief    获取决策包
GET    /api/agents                  可用 agent 列表
GET    /api/presets                 预设组合
GET    /api/health                  健康检查
```

SSE 事件类型：`connected`、`agent_output`、`round_complete`、`input_required`、`discussion_done`、`error`

## 快速验证后端（不需要前端）

```bash
python3 -m coordinator.server --port 8765 &
# 等启动完成后
DISC_ID=$(curl -s http://localhost:8765/api/discussion \
  -X POST -H 'Content-Type: application/json' \
  -d '{"question":"2+2=?","max_rounds":1}' \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['id'])")
echo "ID: $DISC_ID"
curl -s -m 120 -N http://localhost:8765/api/discussion/$DISC_ID/events
```

正常应该看到：`connected` → 多个 `agent_output` → `round_complete` → `discussion_done`
如果只有 `round_complete` 没有 `agent_output`，说明 on_chunk 回调链有问题。
