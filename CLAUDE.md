# AI Roundtable - 项目指引

## 这是什么

多 AI 圆桌讨论协调器。通过 subprocess 调用 Codex CLI 和 Claude Code CLI，让两个 AI 围绕用户问题进行多轮讨论，最终输出结构化决策包。

用户偏好：中文和英文、数字之间需要空格。代码和 git commit 中禁止出现 Claude、Anthropic、Co-Authored-By 字样。

## 架构设计 & 优化方向

详见 [ARCHITECTURE.md](ARCHITECTURE.md)，包含完整架构、当前状态、待优化清单、关键代码路径索引。

## 当前状态

项目可正常运行，基本功能已实现。下一步按 ARCHITECTURE.md 中的「优化方向」列表继续推进。

## 技术约束

- Python 3.9 兼容（不能用 `str | None`、`match` 等高版本语法）
- 纯标准库，不依赖第三方包
- 单脚本 `coordinator.py`，不拆分模块
- Codex CLI 通过 stdin 传入 prompt，输出 JSONL 需解析
- Claude CLI 用 `claude -p --permission-mode plan`，讨论阶段只读
