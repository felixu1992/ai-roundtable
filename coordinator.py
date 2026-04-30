#!/usr/bin/env python3
"""AI Roundtable - 多 AI 圆桌讨论协调器"""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).parent
PROMPTS_DIR = BASE_DIR / "prompts"
RUNS_DIR = BASE_DIR / "runs"
LIVE_DIR = RUNS_DIR / ".live"

ROLES = {
    "codex": "工程实现、性能、测试、代码结构",
    "claude": "架构设计、安全性、风险评估、长期维护性",
}

ROUND1_PROMPT = PROMPTS_DIR / "round1_analysis.md"
DISCUSSION_PROMPT = PROMPTS_DIR / "round_discussion.md"
SUMMARY_PROMPT = PROMPTS_DIR / "round3_summary.md"

MAX_DISCUSSION_ROUNDS = 6

# 全局状态
_repo_cwd = None
_ui_mode = "single"  # single | split
_log_dir_path = None  # split 模式下的日志目录


# ── Agent Adapters（非流式）──────────────────────────────────────

def ask_claude(prompt: str) -> str:
    """调用 Claude Code CLI（只读模式）"""
    cmd = ["claude", "-p", "--output-format", "json", "--permission-mode", "plan"]
    result = subprocess.run(
        cmd, input=prompt, capture_output=True, text=True, timeout=300, cwd=_repo_cwd,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Claude CLI 错误: {result.stderr}")
    try:
        data = json.loads(result.stdout)
        return data.get("result", result.stdout)
    except json.JSONDecodeError:
        return result.stdout


def ask_codex(prompt: str) -> str:
    """调用 Codex CLI（只读沙箱，通过 stdin 传入 prompt）"""
    cmd = ["codex", "exec", "--sandbox", "read-only"]
    result = subprocess.run(
        cmd, input=prompt, capture_output=True, text=True, timeout=300, cwd=_repo_cwd,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Codex CLI 错误: {result.stderr}")
    output = result.stdout.strip()
    if output.startswith("{"):
        lines = output.split("\n")
        last_msg = ""
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                if isinstance(event, dict) and event.get("type") == "message" and event.get("role") == "assistant":
                    for block in event.get("content", []):
                        if isinstance(block, dict) and block.get("type") == "text":
                            last_msg = block["text"]
            except json.JSONDecodeError:
                continue
        return last_msg or output
    return output


AGENT_ADAPTERS = {
    "codex": ask_codex,
    "claude": ask_claude,
}


# ── Agent Adapters（流式，用于 split 模式）────────────────────────

def _ask_streaming(agent_name, prompt, round_label=""):
    """流式调用 Agent，实时写入日志文件"""
    log_path = _log_dir_path / f"{agent_name}.log"
    header = f"\n{'='*50}\n  {agent_name.upper()} - {round_label}\n{'='*50}\n\n"

    if agent_name == "claude":
        cmd = ["claude", "-p", "--permission-mode", "plan"]
    else:
        cmd = ["codex", "exec", "--sandbox", "read-only"]

    proc = subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, cwd=_repo_cwd,
    )
    proc.stdin.write(prompt)
    proc.stdin.close()

    # 写入轮次标题
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(header)
        f.flush()

    if agent_name == "claude":
        # Claude 不用 --output-format json，直接流式输出文本
        full_output = []
        with open(log_path, "a", encoding="utf-8") as f:
            for line in proc.stdout:
                full_output.append(line)
                f.write(line)
                f.flush()
        proc.wait(timeout=300)
        return "".join(full_output)
    else:
        # Codex 输出 JSONL，提取文本内容写入日志
        full_output = []
        last_msg = ""
        with open(log_path, "a", encoding="utf-8") as f:
            for line in proc.stdout:
                full_output.append(line)
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    event = json.loads(stripped)
                    if isinstance(event, dict) and event.get("type") == "message" and event.get("role") == "assistant":
                        for block in event.get("content", []):
                            if isinstance(block, dict) and block.get("type") == "text":
                                f.write(block["text"] + "\n")
                                f.flush()
                                last_msg = block["text"]
                except json.JSONDecodeError:
                    f.write(line)
                    f.flush()
        proc.wait(timeout=300)
        return last_msg or "".join(full_output)


# ── 统一 Agent 调用 ────────────────────────────────────────────

def ask_agent(agent_name, prompt, round_label=""):
    """根据 UI 模式选择流式或非流式调用"""
    if _ui_mode == "split":
        return _ask_streaming(agent_name, prompt, round_label)
    return AGENT_ADAPTERS[agent_name](prompt)


# ── iTerm2 分屏 ─────────────────────────────────────────────────

def setup_iterm2_monitors(log_dir):
    """在 iTerm2 中打开监控窗口，左右两个面板显示 Agent 输出"""
    codex_log = log_dir / "codex.log"
    claude_log = log_dir / "claude.log"

    codex_log.parent.mkdir(parents=True, exist_ok=True)
    codex_log.write_text("🤖 Codex 输出\n" + "=" * 50 + "\n等待开始...\n", encoding="utf-8")
    claude_log.write_text("🤖 Claude 输出\n" + "=" * 50 + "\n等待开始...\n", encoding="utf-8")

    codex_cmd = f"clear && printf '\\\\033]2;🤖 Codex\\\\007' && tail -f {shlex.quote(str(codex_log))}"
    claude_cmd = f"clear && printf '\\\\033]2;🤖 Claude\\\\007' && tail -f {shlex.quote(str(claude_log))}"

    script = (
        'tell application "iTerm2"\n'
        '    activate\n'
        '    set newWindow to (create window with default profile)\n'
        '    tell newWindow\n'
        '        tell current session of current tab\n'
        '            set name to "Codex"\n'
        '            split vertically with default profile\n'
        '        end tell\n'
        f'        tell session 1 of current tab\n'
        f'            write text "{codex_cmd}"\n'
        '        end tell\n'
        f'        tell session 2 of current tab\n'
        '            set name to "Claude"\n'
        f'            write text "{claude_cmd}"\n'
        '        end tell\n'
        '    end tell\n'
        'end tell'
    )

    result = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True, text=True, timeout=10,
    )
    if result.returncode != 0:
        print(f"⚠️ iTerm2 布局创建失败: {result.stderr}")
        print("  回退到单终端模式")
        return False
    print("📺 已在 iTerm2 打开 Agent 监控窗口")
    return True


# ── Prompt Rendering ────────────────────────────────────────────

def render_prompt(template_path, **kwargs):
    """渲染 prompt 模板"""
    template = template_path.read_text(encoding="utf-8")
    result = template
    for key, value in kwargs.items():
        result = result.replace("{{" + key + "}}", value)
    return result


def format_discussion_history(history):
    """将讨论历史格式化为文本"""
    if not history:
        return "（尚无讨论记录）"

    lines = []
    for record in history:
        round_num = record["round"]
        lines.append(f"--- Round {round_num}: {record['title']} ---")
        lines.append("")
        for agent_name in ["codex", "claude"]:
            data = record["results"].get(agent_name, {})
            if data:
                lines.append(f"[{agent_name.title()}]:")
                lines.append(json.dumps(data, ensure_ascii=False, indent=2))
                lines.append("")
    return "\n".join(lines)


# ── JSON Extraction & Validation ────────────────────────────────

def extract_json(text):
    """从 AI 输出中提取 JSON"""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    pattern = r"```json\s*\n(.*?)\n```"
    matches = re.findall(pattern, text, re.DOTALL)
    if matches:
        try:
            return json.loads(matches[0])
        except json.JSONDecodeError:
            pass

    depth = 0
    start = -1
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start >= 0:
                try:
                    return json.loads(text[start : i + 1])
                except json.JSONDecodeError:
                    continue

    return {"conclusion": text, "raw": True}


def normalize_round_result(data):
    """标准化每轮讨论结果"""
    defaults = {
        "conclusion": "",
        "evidence": [],
        "issues_with_opponent": [],
        "continue_discussion": True,
        "needs_human_input": False,
        "questions_for_human": [],
        "uncertain_points": [],
    }
    for key, default_val in defaults.items():
        val = data.get(key, default_val)
        if not isinstance(val, type(default_val)):
            data[key] = default_val
        else:
            data[key] = val
    return data


def normalize_comparison(comparison):
    """标准化对比表"""
    result = []
    for row in comparison:
        if isinstance(row, dict):
            result.append({
                "aspect": str(row.get("aspect", "")),
                "codex_view": str(row.get("codex_view", "")),
                "claude_view": str(row.get("claude_view", "")),
            })
    return result


def normalize_summary(data):
    """标准化决策包结果"""
    for field in ["consensus", "disagreements", "risks"]:
        val = data.get(field, [])
        if not isinstance(val, list):
            data[field] = []
    data["comparison"] = normalize_comparison(data.get("comparison", []))
    items = data.get("items_needing_decision", [])
    if not isinstance(items, list):
        data["items_needing_decision"] = []
    else:
        data["items_needing_decision"] = [item for item in items if isinstance(item, dict)]
    return data


# ── Human Interaction ───────────────────────────────────────────

def ask_human(agent_name, questions):
    """向用户提问并获取回答"""
    print(f"\n  ⏸ {agent_name} 有问题想确认:")
    for q in questions:
        print(f"    - {q}")
    print("  💬 请回答（回车跳过）: ", end="", flush=True)
    return input().strip()


# ── Markdown Helpers ────────────────────────────────────────────

def escape_md_cell(text):
    """转义 Markdown 表格单元格"""
    text = str(text).replace("|", "\\|").replace("\n", " ")
    return text


# ── Discussion Rounds ───────────────────────────────────────────

def run_round1(question, human_context):
    """Round 1: 独立分析"""
    print("\n--- Round 1: 独立分析 ---")

    results = {}
    for agent_name in ["codex", "claude"]:
        prompt = render_prompt(
            ROUND1_PROMPT,
            question=question,
            human_context=human_context,
            role=f"{agent_name} 侧重于 {ROLES[agent_name]}",
        )

        print(f"  [{agent_name.title()}] 分析中...")
        raw_response = ask_agent(agent_name, prompt, "Round 1: 独立分析")
        parsed = normalize_round_result(extract_json(raw_response))
        results[agent_name] = parsed

        conclusion = parsed.get("conclusion", raw_response[:200])
        print(f"  [{agent_name.title()}]: {conclusion}")
        if not parsed.get("continue_discussion", True):
            print(f"  [{agent_name.title()}]: 🏁 认为无需继续讨论")

    return results


def run_discussion_round(question, human_context, round_num, history):
    """后续讨论轮次"""
    print(f"\n--- Round {round_num}: 继续讨论 ---")

    history_text = format_discussion_history(history)

    results = {}
    for agent_name in ["codex", "claude"]:
        prompt = render_prompt(
            DISCUSSION_PROMPT,
            question=question,
            human_context=human_context,
            discussion_history=history_text,
            role=f"{agent_name} 侧重于 {ROLES[agent_name]}",
        )

        print(f"  [{agent_name.title()}] 讨论中...")
        raw_response = ask_agent(agent_name, prompt, f"Round {round_num}: 继续讨论")
        parsed = normalize_round_result(extract_json(raw_response))
        results[agent_name] = parsed

        conclusion = parsed.get("conclusion", raw_response[:200])
        issues = parsed.get("issues_with_opponent", [])
        print(f"  [{agent_name.title()}]: {conclusion}")
        if issues:
            print(f"    质疑对方: {issues[0]}{'...' if len(issues) > 1 else ''}")
        if not parsed.get("continue_discussion", True):
            print(f"  [{agent_name.title()}]: 🏁 认为无需继续讨论")

    return results


def should_stop_discussion(results):
    """检查是否应该停止讨论"""
    agents = list(results.keys())
    if len(agents) < 2:
        return True

    a, b = agents[0], agents[1]
    a_stop = not results[a].get("continue_discussion", True)
    b_stop = not results[b].get("continue_discussion", True)

    if a_stop and b_stop:
        return True

    if a_stop:
        return not bool(results[b].get("issues_with_opponent", []))
    if b_stop:
        return not bool(results[a].get("issues_with_opponent", []))

    return False


def run_summary(question, human_context, history):
    """生成最终决策包"""
    print("\n--- 生成决策包 ---")

    full_history = format_discussion_history(history)
    prompt = render_prompt(
        SUMMARY_PROMPT,
        question=question,
        human_context=human_context,
        full_discussion_history=full_history,
    )

    print("  [Claude] 汇总决策包中...")
    raw_response = ask_agent("claude", prompt, "总结决策包")
    return normalize_summary(extract_json(raw_response))


# ── Output ──────────────────────────────────────────────────────

def check_human_input(results):
    """检查是否有 AI 需要向用户确认的问题"""
    for data in results.values():
        if data.get("needs_human_input") and data.get("questions_for_human"):
            return True
    return False


def collect_human_input(results, human_qa):
    """收集用户回答"""
    new_context = ""
    for agent_name, data in results.items():
        if data.get("needs_human_input") and data.get("questions_for_human"):
            for q in data["questions_for_human"]:
                answer = ask_human(agent_name, [q])
                if answer:
                    human_qa.append({"agent": agent_name, "question": q, "answer": answer})
                    new_context += f"\n用户补充（回答 {agent_name} 的问题「{q}」）: {answer}"
    return new_context


def print_decision_brief(summary):
    """打印决策包"""
    print("\n" + "=" * 60)
    print("📋 决策包")
    print("=" * 60)

    consensus = summary.get("consensus", [])
    if consensus:
        print("\n✅ 共识:")
        for c in consensus:
            print(f"  - {c}")

    disagreements = summary.get("disagreements", [])
    if disagreements:
        print("\n⚠️ 分歧:")
        for d in disagreements:
            print(f"  - {d}")

    comparison = summary.get("comparison", [])
    if comparison:
        print("\n📊 方案对比:")
        print(f"  {'维度':<20} {'Codex':<25} {'Claude':<25}")
        print(f"  {'-'*20} {'-'*25} {'-'*25}")
        for row in comparison:
            print(f"  {row.get('aspect', ''):<20} {row.get('codex_view', ''):<25} {row.get('claude_view', ''):<25}")

    recommended = summary.get("recommended_plan", "")
    if recommended:
        print(f"\n✅ 推荐方案: {recommended}")

    detail = summary.get("recommended_plan_detail", "")
    if detail:
        print(f"  {detail}")

    items = summary.get("items_needing_decision", [])
    if items:
        print("\n❓ 需要你决定的:")
        for item in items:
            print(f"  - {item.get('item', '')}")
            options = item.get("options", [])
            if options:
                print(f"    选项: {' / '.join(str(o) for o in options)}")
            rec = item.get("recommendation", "")
            if rec:
                print(f"    推荐: {rec}")

    risks = summary.get("risks", [])
    if risks:
        print("\n⚡ 风险提示:")
        for r in risks:
            print(f"  - {r}")

    print("\n" + "=" * 60)


def save_run(question, human_context, human_qa, history, summary):
    """保存讨论记录"""
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")

    json_path = RUNS_DIR / f"{timestamp}.json"
    state = {
        "question": question,
        "timestamp": timestamp,
        "repo": str(_repo_cwd) if _repo_cwd else None,
        "total_rounds": len(history),
        "human_context": human_context,
        "human_qa": human_qa,
        "history": history,
        "summary": summary,
    }
    json_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    md_path = RUNS_DIR / f"{timestamp}.md"
    md_lines = [
        "# AI Roundtable 决策包",
        "",
        f"**时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        f"**问题**: {question}",
        "",
        f"**讨论轮次**: {len(history)} 轮",
        "",
    ]

    if _repo_cwd:
        md_lines.append(f"**目标项目**: `{_repo_cwd}`")
        md_lines.append("")

    if human_qa:
        md_lines.append("## 用户补充信息")
        md_lines.append("")
        for qa in human_qa:
            md_lines.append(f"- **{qa['agent'].title()}** 问: {qa['question']}")
            md_lines.append(f"  - 用户答: {qa['answer']}")
        md_lines.append("")

    for field, title in [("consensus", "共识"), ("disagreements", "分歧")]:
        items = summary.get(field, [])
        if items:
            md_lines.append(f"## {title}")
            md_lines.append("")
            for item in items:
                md_lines.append(f"- {item}")
            md_lines.append("")

    comparison = summary.get("comparison", [])
    if comparison:
        md_lines.append("## 方案对比")
        md_lines.append("")
        md_lines.append("| 维度 | Codex | Claude |")
        md_lines.append("|------|-------|--------|")
        for row in comparison:
            md_lines.append(
                f"| {escape_md_cell(row.get('aspect', ''))} "
                f"| {escape_md_cell(row.get('codex_view', ''))} "
                f"| {escape_md_cell(row.get('claude_view', ''))} |"
            )
        md_lines.append("")

    recommended = summary.get("recommended_plan", "")
    if recommended:
        md_lines.append("## 推荐方案")
        md_lines.append("")
        md_lines.append(f"**{recommended}**")
        md_lines.append("")
        detail = summary.get("recommended_plan_detail", "")
        if detail:
            md_lines.append(detail)
            md_lines.append("")

    items = summary.get("items_needing_decision", [])
    if items:
        md_lines.append("## 需要决定的事项")
        md_lines.append("")
        for item in items:
            md_lines.append(f"- **{item.get('item', '')}**")
            options = item.get("options", [])
            if options:
                md_lines.append(f"  - 选项: {' / '.join(str(o) for o in options)}")
            rec = item.get("recommendation", "")
            if rec:
                md_lines.append(f"  - 推荐: {rec}")
        md_lines.append("")

    risks = summary.get("risks", [])
    if risks:
        md_lines.append("## 风险提示")
        md_lines.append("")
        for r in risks:
            md_lines.append(f"- {r}")
        md_lines.append("")

    # 完整讨论记录
    md_lines.append("---")
    md_lines.append("")
    md_lines.append("<details>")
    md_lines.append("<summary>完整讨论记录</summary>")
    md_lines.append("")
    for record in history:
        md_lines.append(f"### Round {record['round']}: {record['title']}")
        md_lines.append("")
        for agent_name in ["codex", "claude"]:
            data = record["results"].get(agent_name, {})
            if data:
                md_lines.append(f"**{agent_name.title()}**:")
                md_lines.append(f"结论: {data.get('conclusion', '')}")
                for field, label in [("evidence", "论据"), ("issues_with_opponent", "对对方的质疑")]:
                    items = data.get(field, [])
                    if items:
                        md_lines.append(f"{label}:")
                        for item in items:
                            md_lines.append(f"  - {item}")
                if not data.get("continue_discussion", True):
                    md_lines.append("🏁 认为无需继续讨论")
                md_lines.append("")
    md_lines.append("</details>")

    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    return json_path, md_path


# ── Main ────────────────────────────────────────────────────────

def parse_args():
    parser = argparse.ArgumentParser(description="AI Roundtable - 多 AI 圆桌讨论")
    parser.add_argument("question", nargs="*", help="要讨论的问题")
    parser.add_argument("--repo", "-r", help="目标项目路径，Agent 将在该目录下运行")
    parser.add_argument("--max-rounds", "-m", type=int, default=MAX_DISCUSSION_ROUNDS,
                        help=f"最大讨论轮次（不含 Round 1），默认 {MAX_DISCUSSION_ROUNDS}")
    parser.add_argument("--ui", choices=["single", "split"], default="single",
                        help="UI 模式: single=单终端, split=iTerm2 分屏监控")
    return parser.parse_args()


def main():
    global _repo_cwd, _ui_mode, _log_dir_path

    args = parse_args()

    if args.repo:
        repo_path = os.path.abspath(args.repo)
        if not os.path.isdir(repo_path):
            print(f"❌ 项目路径不存在: {repo_path}")
            sys.exit(1)
        _repo_cwd = repo_path

    _ui_mode = args.ui
    max_rounds = args.max_rounds

    print("🤝 AI Roundtable - 多 AI 圆桌讨论")
    print("=" * 40)
    if _repo_cwd:
        print(f"📁 目标项目: {_repo_cwd}")

    # 获取用户问题
    if args.question:
        question = " ".join(args.question)
    else:
        print("🔧 你的问题: ", end="", flush=True)
        question = input().strip()

    if not question:
        print("❌ 请输入问题")
        sys.exit(1)

    print(f"\n📝 问题: {question}")

    # Split 模式：创建 iTerm2 监控窗口
    if _ui_mode == "split":
        _log_dir_path = LIVE_DIR
        # 清理旧日志
        if _log_dir_path.exists():
            for f in _log_dir_path.iterdir():
                f.unlink()
        _log_dir_path.mkdir(parents=True, exist_ok=True)
        if not setup_iterm2_monitors(_log_dir_path):
            _ui_mode = "single"

    human_context = ""
    human_qa = []
    history = []

    # Round 1: 独立分析
    round1_results = run_round1(question, human_context)
    history.append({"round": 1, "title": "独立分析", "results": round1_results})

    if check_human_input(round1_results):
        human_context += collect_human_input(round1_results, human_qa)

    # 后续讨论轮次（动态）
    round_num = 2
    while round_num <= max_rounds + 1:
        if should_stop_discussion(history[-1]["results"]):
            print("\n🏁 讨论收敛，进入决策包生成")
            break

        results = run_discussion_round(question, human_context, round_num, history)
        history.append({"round": round_num, "title": "继续讨论", "results": results})

        if check_human_input(results):
            human_context += collect_human_input(results, human_qa)

        round_num += 1
    else:
        print(f"\n⚠️ 已达到最大轮次 ({max_rounds + 1})，强制进入决策包生成")

    # 生成决策包
    summary = run_summary(question, human_context, history)

    # 输出决策包
    if not summary.get("raw"):
        print_decision_brief(summary)
    else:
        print(f"\n📋 决策包（原始输出）:\n{summary.get('conclusion', '')}")

    # 保存
    json_path, md_path = save_run(question, human_context, human_qa, history, summary)
    print(f"\n💾 已保存:")
    print(f"  状态: {json_path}")
    print(f"  决策包: {md_path}")

    if _ui_mode == "split":
        print("\n💡 可以关闭 iTerm2 监控窗口了")


if __name__ == "__main__":
    main()
