#!/usr/bin/env python3
"""AI Roundtable - 多 AI 圆桌讨论协调器"""

import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).parent
PROMPTS_DIR = BASE_DIR / "prompts"
RUNS_DIR = BASE_DIR / "runs"

ROLES = {
    "codex": "工程实现、性能、测试、代码结构",
    "claude": "架构设计、安全性、风险评估、长期维护性",
}

ROUND1_PROMPT = PROMPTS_DIR / "round1_analysis.md"
ROUND2_PROMPT = PROMPTS_DIR / "round2_critique.md"
ROUND3_PROMPT = PROMPTS_DIR / "round3_summary.md"


# ── Agent Adapters ──────────────────────────────────────────────

def ask_claude(prompt: str) -> str:
    """调用 Claude Code CLI"""
    result = subprocess.run(
        ["claude", "-p", "--output-format", "json"],
        input=prompt,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Claude CLI 错误: {result.stderr}")
    try:
        data = json.loads(result.stdout)
        return data.get("result", result.stdout)
    except json.JSONDecodeError:
        return result.stdout


def ask_codex(prompt: str) -> str:
    """调用 Codex CLI"""
    result = subprocess.run(
        ["codex", "exec", "--sandbox", "read-only", prompt],
        capture_output=True,
        text=True,
        timeout=300,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Codex CLI 错误: {result.stderr}")
    output = result.stdout.strip()
    # 处理 JSONL 事件流，提取最终消息
    if output.startswith("{"):
        lines = output.split("\n")
        last_msg = ""
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                if event.get("type") == "message" and event.get("role") == "assistant":
                    for block in event.get("content", []):
                        if block.get("type") == "text":
                            last_msg = block["text"]
            except json.JSONDecodeError:
                continue
        return last_msg or output
    return output


AGENT_ADAPTERS = {
    "codex": ask_codex,
    "claude": ask_claude,
}


# ── Prompt Rendering ────────────────────────────────────────────

def render_prompt(template_path: Path, **kwargs) -> str:
    """渲染 prompt 模板"""
    template = template_path.read_text(encoding="utf-8")
    return template.replace("{{" + k + "}}", v for k, v in kwargs.items()) if False else _simple_render(template, kwargs)


def _simple_render(template: str, variables: dict) -> str:
    """简单模板变量替换"""
    result = template
    for key, value in variables.items():
        result = result.replace("{{" + key + "}}", value)
    return result


# ── JSON Extraction ─────────────────────────────────────────────

def extract_json(text: str) -> dict:
    """从 AI 输出中提取 JSON"""
    # 尝试直接解析
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 尝试提取 ```json ... ``` 代码块
    pattern = r"```json\s*\n(.*?)\n```"
    matches = re.findall(pattern, text, re.DOTALL)
    if matches:
        try:
            return json.loads(matches[0])
        except json.JSONDecodeError:
            pass

    # 尝试提取最后一个 { ... } 块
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


# ── Human Interaction ───────────────────────────────────────────

def ask_human(agent_name: str, questions: list[str]) -> str:
    """向用户提问并获取回答"""
    print(f"\n  ⏸ {agent_name} 有问题想确认:")
    for q in questions:
        print(f"    - {q}")
    print(f"  💬 请回答（回车跳过）: ", end="", flush=True)
    answer = input().strip()
    return answer


# ── Discussion Rounds ───────────────────────────────────────────

def run_round1(question: str, human_context: str) -> dict[str, dict]:
    """Round 1: 独立分析"""
    print("\n--- Round 1: 独立分析 ---")

    results = {}
    for agent_name in ["codex", "claude"]:
        adapter = AGENT_ADAPTERS[agent_name]
        prompt = render_prompt(
            ROUND1_PROMPT,
            question=question,
            human_context=human_context,
            role=f"{agent_name} 侧重于 {ROLES[agent_name]}",
        )

        print(f"  [{agent_name.title()}] 分析中...")
        raw_response = adapter(prompt)
        parsed = extract_json(raw_response)
        results[agent_name] = parsed

        conclusion = parsed.get("conclusion", raw_response[:200])
        print(f"  [{agent_name.title()}]: {conclusion}")

    return results


def run_round2(
    question: str,
    human_context: str,
    round1_results: dict[str, dict],
) -> dict[str, dict]:
    """Round 2: 互相 Critique"""
    print("\n--- Round 2: 互相 Critique ---")

    results = {}
    agents = ["codex", "claude"]

    for agent_name in agents:
        opponent = [a for a in agents if a != agent_name][0]
        adapter = AGENT_ADAPTERS[agent_name]

        prompt = render_prompt(
            ROUND2_PROMPT,
            question=question,
            human_context=human_context,
            my_round1=json.dumps(round1_results[agent_name], ensure_ascii=False, indent=2),
            opponent_round1=json.dumps(round1_results[opponent], ensure_ascii=False, indent=2),
            role=f"{agent_name} 侧重于 {ROLES[agent_name]}",
        )

        print(f"  [{agent_name.title()}] Critique 中...")
        raw_response = adapter(prompt)
        parsed = extract_json(raw_response)
        results[agent_name] = parsed

        conclusion = parsed.get("conclusion", raw_response[:200])
        issues = parsed.get("issues_with_opponent", [])
        print(f"  [{agent_name.title()}]: {conclusion}")
        if issues:
            print(f"    质疑对方: {issues[0]}{'...' if len(issues) > 1 else ''}")

    return results


def run_round3(
    question: str,
    human_context: str,
    round1_results: dict[str, dict],
    round2_results: dict[str, dict],
) -> dict:
    """Round 3: 总结决策包"""
    print("\n--- Round 3: 生成决策包 ---")

    # 用 Claude 做总结
    prompt = render_prompt(
        ROUND3_PROMPT,
        question=question,
        human_context=human_context,
        codex_round1=json.dumps(round1_results.get("codex", {}), ensure_ascii=False, indent=2),
        claude_round1=json.dumps(round1_results.get("claude", {}), ensure_ascii=False, indent=2),
        codex_round2=json.dumps(round2_results.get("codex", {}), ensure_ascii=False, indent=2),
        claude_round2=json.dumps(round2_results.get("claude", {}), ensure_ascii=False, indent=2),
    )

    print("  [Claude] 汇总决策包中...")
    raw_response = ask_claude(prompt)
    return extract_json(raw_response)


# ── Output ──────────────────────────────────────────────────────

def check_human_input(results: dict[str, dict]) -> tuple[bool, str]:
    """检查是否有 AI 需要向用户确认的问题"""
    all_questions = []
    for agent_name, data in results.items():
        if data.get("needs_human_input") and data.get("questions_for_human"):
            all_questions.append((agent_name, data["questions_for_human"]))

    if not all_questions:
        return False, ""

    combined_questions = []
    for agent_name, questions in all_questions:
        for q in questions:
            combined_questions.append(f"[{agent_name.title()}] {q}")

    return True, "\n".join(combined_questions)


def print_decision_brief(summary: dict):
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
            aspect = row.get("aspect", "")
            codex_view = row.get("codex_view", "")
            claude_view = row.get("claude_view", "")
            print(f"  {aspect:<20} {codex_view:<25} {claude_view:<25}")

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
            name = item.get("item", "")
            options = item.get("options", [])
            rec = item.get("recommendation", "")
            print(f"  - {name}")
            if options:
                print(f"    选项: {' / '.join(options)}")
            if rec:
                print(f"    推荐: {rec}")

    risks = summary.get("risks", [])
    if risks:
        print("\n⚡ 风险提示:")
        for r in risks:
            print(f"  - {r}")

    print("\n" + "=" * 60)


def save_run(question: str, round1: dict, round2: dict, summary: dict):
    """保存讨论记录"""
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")

    # 保存 JSON 状态
    json_path = RUNS_DIR / f"{timestamp}.json"
    state = {
        "question": question,
        "timestamp": timestamp,
        "round1": round1,
        "round2": round2,
        "summary": summary,
    }
    json_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    # 保存 Markdown 决策包
    md_path = RUNS_DIR / f"{timestamp}.md"
    md_lines = [
        f"# AI Roundtable 决策包",
        f"",
        f"**时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"",
        f"**问题**: {question}",
        f"",
    ]

    consensus = summary.get("consensus", [])
    if consensus:
        md_lines.append("## 共识")
        md_lines.append("")
        for c in consensus:
            md_lines.append(f"- {c}")
        md_lines.append("")

    disagreements = summary.get("disagreements", [])
    if disagreements:
        md_lines.append("## 分歧")
        md_lines.append("")
        for d in disagreements:
            md_lines.append(f"- {d}")
        md_lines.append("")

    comparison = summary.get("comparison", [])
    if comparison:
        md_lines.append("## 方案对比")
        md_lines.append("")
        md_lines.append(f"| 维度 | Codex | Claude |")
        md_lines.append(f"|------|-------|--------|")
        for row in comparison:
            md_lines.append(
                f"| {row.get('aspect', '')} | {row.get('codex_view', '')} | {row.get('claude_view', '')} |"
            )
        md_lines.append("")

    recommended = summary.get("recommended_plan", "")
    detail = summary.get("recommended_plan_detail", "")
    if recommended:
        md_lines.append("## 推荐方案")
        md_lines.append("")
        md_lines.append(f"**{recommended}**")
        md_lines.append("")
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
                md_lines.append(f"  - 选项: {' / '.join(options)}")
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

    # 添加完整讨论记录
    md_lines.append("---")
    md_lines.append("")
    md_lines.append("<details>")
    md_lines.append("<summary>完整讨论记录</summary>")
    md_lines.append("")

    md_lines.append("### Round 1: 独立分析")
    md_lines.append("")
    for agent_name in ["codex", "claude"]:
        data = round1.get(agent_name, {})
        md_lines.append(f"**{agent_name.title()}**:")
        md_lines.append(f"结论: {data.get('conclusion', '')}")
        evidence = data.get("evidence", [])
        if evidence:
            md_lines.append("论据:")
            for e in evidence:
                md_lines.append(f"  - {e}")
        md_lines.append("")

    md_lines.append("### Round 2: 互相 Critique")
    md_lines.append("")
    for agent_name in ["codex", "claude"]:
        data = round2.get(agent_name, {})
        md_lines.append(f"**{agent_name.title()}**:")
        md_lines.append(f"结论: {data.get('conclusion', '')}")
        issues = data.get("issues_with_opponent", [])
        if issues:
            md_lines.append("对对方的质疑:")
            for issue in issues:
                md_lines.append(f"  - {issue}")
        md_lines.append("")

    md_lines.append("</details>")

    md_path.write_text("\n".join(md_lines), encoding="utf-8")

    return json_path, md_path


# ── Main ────────────────────────────────────────────────────────

def main():
    print("🤝 AI Roundtable - 多 AI 圆桌讨论")
    print("=" * 40)

    # 获取用户问题
    if len(sys.argv) > 1:
        question = " ".join(sys.argv[1:])
    else:
        print("🔧 你的问题: ", end="", flush=True)
        question = input().strip()

    if not question:
        print("❌ 请输入问题")
        sys.exit(1)

    print(f"\n📝 问题: {question}")
    human_context = ""

    # Round 1
    round1_results = run_round1(question, human_context)

    # 检查是否需要用户输入
    needs_input, questions_text = check_human_input(round1_results)
    if needs_input:
        combined_questions = []
        for agent_name, data in round1_results.items():
            if data.get("needs_human_input") and data.get("questions_for_human"):
                for q in data["questions_for_human"]:
                    combined_questions.append((agent_name, q))
        for agent_name, q in combined_questions:
            answer = ask_human(agent_name, [q])
            if answer:
                human_context += f"\n用户补充（回答 {agent_name} 的问题「{q}」）: {answer}"

    # Round 2
    round2_results = run_round2(question, human_context, round1_results)

    # 检查是否需要用户输入
    needs_input, questions_text = check_human_input(round2_results)
    if needs_input:
        combined_questions = []
        for agent_name, data in round2_results.items():
            if data.get("needs_human_input") and data.get("questions_for_human"):
                for q in data["questions_for_human"]:
                    combined_questions.append((agent_name, q))
        for agent_name, q in combined_questions:
            answer = ask_human(agent_name, [q])
            if answer:
                human_context += f"\n用户补充（回答 {agent_name} 的问题「{q}」）: {answer}"

    # Round 3
    summary = run_round3(question, human_context, round1_results, round2_results)

    # 输出决策包
    if not summary.get("raw"):
        print_decision_brief(summary)
    else:
        print(f"\n📋 决策包（原始输出）:\n{summary.get('conclusion', '')}")

    # 保存
    json_path, md_path = save_run(question, round1_results, round2_results, summary)
    print(f"\n💾 已保存:")
    print(f"  状态: {json_path}")
    print(f"  决策包: {md_path}")


if __name__ == "__main__":
    main()
