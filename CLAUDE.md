# AI Roundtable - 项目指引

## 这是什么

多 AI 圆桌讨论协调器。Python 后端暴露 REST + SSE API，SolidJS + Tauri 前端作为交互桌面客户端。支持动态选择参与 AI（当前支持 Codex CLI 和 Code CLI），每个 AI 在讨论中保持独立 session。

用户偏好：中文和英文、数字之间需要空格。代码和 git commit 中禁止出现 Claude、Anthropic、Co-Authored-By 字样。

## 架构设计

详见 [ARCHITECTURE.md](ARCHITECTURE.md)。

## 项目结构

```
coordinator/             # Python 后端包（async）
  agents.py              # Agent Registry + Session 管理
  orchestrator.py        # 讨论核心逻辑（滑动窗口 prompt、收敛判断）
  server.py              # asyncio HTTP server + SSE
  prompts/               # Prompt 模板
coordinator.py           # 原 CLI 版本（保留，仍可用）
app/                     # SolidJS + TailwindCSS 前端
  src/lib/api.ts         # API 客户端
  src/lib/types.ts       # TypeScript 类型
  src/components/        # UI 组件
src-tauri/               # Tauri v2 桌面壳（Rust）
```

## 开发

```bash
# 后端
python3 -m coordinator.server --port 8765

# 前端（Vite 代理 /api → localhost:8765）
cd app && npm run dev

# 桌面应用（Tauri，自动启动后端 + 前端）
cd app && npm run tauri dev
```

## 技术约束

- Python 3.9 兼容（不能用 `str | None`、`match` 等高版本语法）
- 纯标准库，不依赖第三方包
- Agent 通过 CLI session 保持上下文（Code CLI 用 `--session-id`，Codex CLI 用 `exec resume`）
- 讨论阶段只读

## 当前进度与已知问题

**日期：2026-05-08**

项目已完成 Phase 1（后端）、Phase 2（前端）、Phase 3（Tauri 集成）。桌面应用可以启动并运行讨论，但仍有内容显示问题需要排查。详见 [DEV-NOTES.md](DEV-NOTES.md)。
