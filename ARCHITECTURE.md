# AI Roundtable - 架构设计与优化方向

## 项目概述

一个多 AI 圆桌讨论协调器，通过 CLI 调用 Codex CLI 和 Claude Code CLI，让两个 AI 围绕用户提出的问题进行多轮讨论，最终输出结构化决策包，由用户做最终决定。

项目地址：`/Users/tingyi/github/ai-roundtable`

## 核心架构

```
用户提问 → coordinator.py（协调器） → subprocess 调用 CLI Agent → 多轮讨论 → 决策包
```

### 设计原则

1. **CLI Agent 而非 API** — 通过 subprocess 调用 `claude -p` 和 `codex exec`，保留项目上下文、文件系统访问、工具调用能力
2. **单脚本实现** — 只有 `coordinator.py`，不依赖数据库、消息队列、Web 框架
3. **只读讨论阶段** — Claude 用 `--permission-mode plan`，Codex 用 `--sandbox read-only`，讨论阶段不修改任何文件
4. **按需中断** — AI 有疑问才暂停等用户回答，不强制每轮参与
5. **JSON + Markdown 双输出** — JSON 存状态方便程序读取，Markdown 给人看

### 项目结构

```
ai-roundtable/
  coordinator.py              # 主程序，协调调度
  prompts/
    round1_analysis.md         # Round 1: 独立分析 prompt
    round_discussion.md        # 后续轮次通用讨论 prompt
    round3_summary.md          # 决策包生成 prompt
  runs/                        # 讨论记录输出（.gitignore）
    .live/                     # split 模式实时日志
  ARCHITECTURE.md              # 本文档
```

### 角色分工

| Agent | 侧重方向 |
|-------|---------|
| Codex | 工程实现、性能、测试、代码结构 |
| Claude | 架构设计、安全性、风险评估、长期维护性 |

### 讨论流程（动态多轮）

```
Round 1: 独立分析
  ├─ Codex 和 Claude 分别独立给出分析
  └─ 有疑问？→ 暂停等用户 → 无则继续

Round 2+: 继续讨论（动态）
  ├─ 双方看到完整历史，继续讨论
  ├─ 每轮输出 continue_discussion: true/false
  ├─ 收敛判断：
  │   ├─ 双方都说停 → 停止
  │   ├─ 一方说停 + 对方无未解决质疑 → 停止
  │   └─ 一方说停 + 对方有质疑 → 继续
  └─ 有疑问？→ 暂停等用户 → 无则继续

最终: 生成决策包
  ├─ Claude 汇总全部讨论
  └─ 输出共识、分歧、对比表、推荐方案、待决策项、风险
```

### AI 输出格式（每轮）

```json
{
  "conclusion": "本轮结论",
  "evidence": ["支撑论据"],
  "issues_with_opponent": ["对对方观点的质疑"],
  "continue_discussion": true,
  "needs_human_input": false,
  "questions_for_human": [],
  "uncertain_points": ["不确定的点"]
}
```

### Agent 调用方式

```python
# Claude Code CLI（只读）
claude -p --permission-mode plan    # 非流式
claude -p --permission-mode plan    # 流式（不加 --output-format json）

# Codex CLI（只读）
codex exec --sandbox read-only      # 通过 stdin 传入 prompt
```

### UI 模式

- `--ui single`（默认）— 单终端，静默执行后打印
- `--ui split` — 通过 iTerm2 AppleScript 自动打开监控窗口，左右分屏实时显示 Agent 输出

## 当前实现状态

### 已完成

- [x] coordinator.py 主程序（动态多轮讨论）
- [x] 3 个 prompt 模板（分析、讨论、总结）
- [x] Agent 适配器（Claude CLI + Codex CLI）
- [x] Codex JSONL 输出解析
- [x] 按需用户中断（AI 有疑问才暂停）
- [x] 收敛判断（双方+质疑检查）
- [x] JSON + Markdown 双输出
- [x] 用户 Q&A 记录保存到 runs/
- [x] 输出结构校验（normalize 系列函数）
- [x] Markdown 表格转义
- [x] `--repo` 参数支持目标项目路径
- [x] `--max-rounds` 最大轮次限制（默认 6）
- [x] iTerm2 分屏模式（`--ui split`）

### 已修复的 Bug

- Python 3.9 不支持 `str | None` 类型注解 → 改为直接赋值
- Codex JSONL 解析时 content 可能包含非 dict 元素 → 加 isinstance 检查
- prompt 模板 render 函数语法错误 → 去掉无用三元表达式
- round1_analysis.md 中 "请严格按照..." 重复 → 去掉重复行

## 优化方向

### 高优先级

1. **Codex 调用稳定性**
   - 当前通过 stdin 传入 prompt，Codex 的 JSONL 输出格式可能随版本变化
   - 建议研究 `codex exec --output-last-message` 或 `--json` 的稳定输出模式
   - 可以写一个临时文件用 `codex exec --output-last-message tmpfile` 替代 JSONL 解析

2. **iTerm2 AppleScript 健壮性**
   - 当前 session 编号假设为 1/2，不同 iTerm2 版本可能不同
   - 建议测试并兼容 iTerm2 不同版本（稳定版 vs 夜间版）
   - 可考虑用 `tell current session` 替代硬编码 session number

3. **错误处理与重试**
   - Agent 调用超时或失败时，当前直接抛异常
   - 建议加 retry 机制（最多 2 次重试）和超时可配置
   - 单个 Agent 失败不应导致整个讨论崩溃

### 中优先级

4. **Prompt 优化**
   - 当前 prompt 要求 AI 输出 JSON，但 AI 有时输出不规范
   - 可以考虑用 Claude 的 `--json-schema` 参数强制输出格式
   - Codex 侧用 `--output-schema` 类似参数
   - 或者改成让 AI 输出 Markdown，再用正则解析关键字段

5. **讨论历史压缩**
   - 多轮讨论后，完整历史会越来越长，可能超出 Agent 的上下文窗口
   - 建议在超过一定轮次后，对早期轮次做摘要压缩
   - 只保留最近 2-3 轮的完整内容 + 早期轮次的结论摘要

6. **Round 3 总结者可配置**
   - 当前固定用 Claude 做总结，可能引入单方偏差
   - 建议支持 `--summarizer codex|claude|both` 参数
   - `both` 模式：两个都生成总结，取并集

7. **实时日志清理**
   - split 模式的 `runs/.live/` 日志在讨论结束后没有自动停止 tail
   - 讨论结束时在日志末尾写入结束标记
   - 可选：用 `tail --pid=PID -f` 让 tail 在 coordinator 进程结束后自动退出

### 低优先级

8. **测试覆盖**
   - 当前没有测试
   - 建议用 mock subprocess 测试核心逻辑：收敛判断、JSON 解析、输出格式
   - 不需要测试真实 CLI 调用

9. **配置文件**
   - 将角色定义、prompt 路径、默认参数提取到 config.yaml
   - 支持自定义角色（比如加入第三个 Agent）

10. **Web UI**
    - 未来可考虑用 Flask/FastAPI 加一个简单的 Web 界面
    - WebSocket 推送实时讨论进度
    - 但当前终端模式已经足够 MVP

11. **外部入口集成**
    - 当前只有终端交互模式
    - 如果要接 GitHub/飞书/钉钉，需要把 `input()` 改成异步回调模式
    - 建议预留 `--mode cli|api` 参数

## 关键代码路径

| 功能 | 文件:行号 |
|------|----------|
| 主入口 & 参数解析 | coordinator.py → `main()` |
| Agent 非流式调用 | coordinator.py → `ask_claude()`, `ask_codex()` |
| Agent 流式调用 | coordinator.py → `_ask_streaming()` |
| 统一调用入口 | coordinator.py → `ask_agent()` |
| iTerm2 分屏 | coordinator.py → `setup_iterm2_monitors()` |
| 收敛判断 | coordinator.py → `should_stop_discussion()` |
| Round 1 独立分析 | coordinator.py → `run_round1()` |
| 动态讨论轮次 | coordinator.py → `run_discussion_round()` |
| 决策包生成 | coordinator.py → `run_summary()` |
| JSON 解析 | coordinator.py → `extract_json()` |
| 输出校验 | coordinator.py → `normalize_*()` 系列 |
| 讨论记录保存 | coordinator.py → `save_run()` |

## 使用方式

```bash
cd /Users/tingyi/github/ai-roundtable

# 基本用法
python3 coordinator.py "怎么实现用户认证？"

# 指定目标项目
python3 coordinator.py --repo /path/to/project "问题"

# iTerm2 分屏模式
python3 coordinator.py --ui split "问题"

# 调整最大轮次
python3 coordinator.py --max-rounds 3 "问题"

# 组合使用
python3 coordinator.py --ui split --repo ~/my-project --max-rounds 4 "怎么重构认证模块？"
```
