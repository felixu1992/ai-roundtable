"""讨论协调器 — async 多轮讨论逻辑，支持动态 agent 和 session 保持"""

import asyncio
import json
import re
from pathlib import Path

from .agents import registry, AgentSession

BASE_DIR = Path(__file__).parent
PROMPTS_DIR = BASE_DIR / "prompts"

ROUND1_PROMPT = PROMPTS_DIR / "round1_analysis.md"
DISCUSSION_PROMPT = PROMPTS_DIR / "round_discussion.md"
SUMMARY_PROMPT = PROMPTS_DIR / "round3_summary.md"

MAX_DISCUSSION_ROUNDS = 6
SLIDING_WINDOW_SIZE = 2  # 最近 N 轮传完整内容


# ── Template Rendering ──────────────────────────────────────────

def render_prompt(template_path, **kwargs):
    """渲染 prompt 模板"""
    template = template_path.read_text(encoding="utf-8")
    result = template
    for key, value in kwargs.items():
        result = result.replace("{{" + key + "}}", value)
    return result


# ── Sliding Window History ──────────────────────────────────────

def build_opponent_context(agent_name, history, window_size=SLIDING_WINDOW_SIZE):
    """为指定 agent 构建对手的上下文（滑动窗口 + 摘要）。

    每个 agent 只需要看到对手的输出，自己的历史由 session 保持。
    """
    if not history:
        return "（尚无对方讨论记录）"

    # Collect all rounds, extract only opponent output
    opponent_entries = []
    for record in history:
        round_num = record["round"]
        for name, data in record["results"].items():
            if name != agent_name:
                opponent_entries.append((round_num, name, data))

    if not opponent_entries:
        return "（尚无对方讨论记录）"

    lines = []
    total = len(opponent_entries)

    # Earlier rounds: only conclusion summary
    summary_end = max(0, total - window_size)
    if summary_end > 0:
        lines.append("=== 对方早期观点摘要 ===")
        for round_num, name, data in opponent_entries[:summary_end]:
            config = registry.get(name)
            display = config.display_name if config else name
            conclusion = data.get("conclusion", "")
            lines.append("Round %d [%s]: %s" % (round_num, display, conclusion))
        lines.append("")

    # Recent rounds: full content
    recent = opponent_entries[summary_end:]
    if recent:
        lines.append("=== 对方近期完整观点 ===")
        for round_num, name, data in recent:
            config = registry.get(name)
            display = config.display_name if config else name
            lines.append("--- Round %d [%s] ---" % (round_num, display))
            lines.append(json.dumps(data, ensure_ascii=False, indent=2))
            lines.append("")

    return "\n".join(lines)


def format_discussion_history(history):
    """将完整讨论历史格式化为文本（用于 summary 等需要全量的场景）"""
    if not history:
        return "（尚无讨论记录）"

    lines = []
    for record in history:
        round_num = record["round"]
        lines.append("--- Round %d: %s ---" % (round_num, record["title"]))
        lines.append("")
        for agent_name, data in record["results"].items():
            config = registry.get(agent_name)
            display = config.display_name if config else agent_name
            if data:
                lines.append("[%s]:" % display)
                lines.append(json.dumps(data, ensure_ascii=False, indent=2))
                lines.append("")
    return "\n".join(lines)


def build_comparison_columns(agent_names):
    """生成 summary prompt 中的 comparison 列定义"""
    if len(agent_names) < 2:
        return '{"aspect": "对比维度1"},'

    parts = []
    for name in agent_names:
        config = registry.get(name)
        display = config.display_name if config else name
        key = name + "_view"
        parts.append('"%s": "%s 观点"' % (key, display))

    inner = ', '.join(['"aspect": "对比维度1"'] + parts)
    inner2 = ', '.join(['"aspect": "对比维度2"'] + parts)
    return '    {%s},\n    {%s}' % (inner, inner2)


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
                    return json.loads(text[start: i + 1])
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


def normalize_comparison(comparison, agent_names):
    """标准化对比表"""
    result = []
    for row in comparison:
        if isinstance(row, dict):
            entry = {"aspect": str(row.get("aspect", ""))}
            for name in agent_names:
                key = name + "_view"
                entry[key] = str(row.get(key, ""))
            result.append(entry)
    return result


def normalize_summary(data, agent_names):
    """标准化决策包结果"""
    for field in ["consensus", "disagreements", "risks"]:
        val = data.get(field, [])
        if not isinstance(val, list):
            data[field] = []
    data["comparison"] = normalize_comparison(data.get("comparison", []), agent_names)
    items = data.get("items_needing_decision", [])
    if not isinstance(items, list):
        data["items_needing_decision"] = []
    else:
        data["items_needing_decision"] = [item for item in items if isinstance(item, dict)]
    return data


def should_stop_discussion(results):
    """检查是否应该停止讨论（支持 N 个 agent）"""
    agents_list = list(results.keys())
    if len(agents_list) < 2:
        return True

    # All agents must say stop, or agent saying stop has no opponent objections
    stop_count = 0
    for name in agents_list:
        if not results[name].get("continue_discussion", True):
            stop_count += 1

    # All say stop
    if stop_count == len(agents_list):
        return True

    # One says stop — check if others have unresolved objections
    for name in agents_list:
        if not results[name].get("continue_discussion", True):
            others_have_issues = False
            for other in agents_list:
                if other != name and results[other].get("issues_with_opponent", []):
                    others_have_issues = True
                    break
            if not others_have_issues:
                return True

    return False


def check_human_input(results):
    """检查是否有 AI 需要向用户确认的问题"""
    for data in results.values():
        if data.get("needs_human_input") and data.get("questions_for_human"):
            return True
    return False


# ── Async Discussion Rounds ─────────────────────────────────────

async def run_round1(question, human_context, agent_sessions, on_chunk=None):
    """Round 1: 独立分析。所有 Agent 并发调用。"""
    results = {}

    async def _run_agent(agent_name, session):
        config = registry.get(agent_name)
        role = "%s 侧重于 %s" % (config.display_name, config.role_focus)
        prompt = render_prompt(
            ROUND1_PROMPT,
            question=question,
            human_context=human_context,
            role=role,
        )
        raw = await session.call(
            prompt,
            on_chunk=lambda chunk: on_chunk(agent_name, 1, chunk) if on_chunk else None,
        )
        parsed = normalize_round_result(extract_json(raw))
        results[agent_name] = parsed

    await asyncio.gather(*[
        _run_agent(name, s) for name, s in agent_sessions.items()
    ])
    return results


async def run_discussion_round(question, human_context, round_num,
                               agent_sessions, history, on_chunk=None):
    """后续讨论轮次。使用滑动窗口传对手上下文，Agent 通过 session 保持自己的历史。"""
    results = {}

    async def _run_agent(agent_name, session):
        config = registry.get(agent_name)
        role = "%s 侧重于 %s" % (config.display_name, config.role_focus)
        opponent_context = build_opponent_context(agent_name, history)

        prompt = render_prompt(
            DISCUSSION_PROMPT,
            question=question,
            human_context=human_context,
            opponent_context=opponent_context,
            role=role,
        )
        raw = await session.call(
            prompt,
            on_chunk=lambda chunk: on_chunk(agent_name, round_num, chunk) if on_chunk else None,
        )
        parsed = normalize_round_result(extract_json(raw))
        results[agent_name] = parsed

    await asyncio.gather(*[
        _run_agent(name, s) for name, s in agent_sessions.items()
    ])
    return results


async def run_summary(question, human_context, history, agent_names,
                      session=None, on_chunk=None):
    """生成最终决策包。用第一个 agent（或指定的 summarizer）生成。"""
    full_history = format_discussion_history(history)
    comparison_cols = build_comparison_columns(agent_names)

    prompt = render_prompt(
        SUMMARY_PROMPT,
        question=question,
        human_context=human_context,
        full_discussion_history=full_history,
        comparison_columns=comparison_cols,
    )

    if session:
        raw = await session.call(
            prompt,
            on_chunk=lambda chunk: on_chunk(session.config.name, -1, chunk) if on_chunk else None,
        )
    else:
        # Fallback: create a new session for summary
        s = registry.create_session(agent_names[0])
        raw = await s.call(
            prompt,
            on_chunk=lambda chunk: on_chunk(agent_names[0], -1, chunk) if on_chunk else None,
        )

    return normalize_summary(extract_json(raw), agent_names)


async def run_full_discussion(question, agent_names=None, cwd=None,
                              max_rounds=MAX_DISCUSSION_ROUNDS,
                              on_chunk=None, on_round_complete=None,
                              wait_for_input=None):
    """运行完整讨论流程。

    Args:
        question: 讨论问题
        agent_names: 参与的 agent 列表，默认 ["codex", "claude"]
        cwd: 目标项目路径
        max_rounds: 最大讨论轮次
        on_chunk: 回调 (agent_name, round_num, chunk_text)
        on_round_complete: 回调 (round_num, results)
        wait_for_input: async callable(questions_list) -> answers_list
    Returns:
        dict with keys: history, summary, human_qa, human_context
    """
    if agent_names is None:
        agent_names = ["codex", "claude"]

    # Create agent sessions
    agent_sessions = {}
    for name in agent_names:
        agent_sessions[name] = registry.create_session(name, cwd=cwd)

    human_context = ""
    human_qa = []
    history = []

    # Round 1
    round1_results = await run_round1(
        question, human_context, agent_sessions, on_chunk=on_chunk,
    )
    history.append({"round": 1, "title": "独立分析", "results": round1_results})
    if on_round_complete:
        on_round_complete(1, round1_results)

    if check_human_input(round1_results):
        human_context += await _collect_human_input(
            round1_results, human_qa, wait_for_input,
        )

    # Dynamic discussion rounds
    round_num = 2
    while round_num <= max_rounds + 1:
        if should_stop_discussion(history[-1]["results"]):
            break

        results = await run_discussion_round(
            question, human_context, round_num,
            agent_sessions, history, on_chunk=on_chunk,
        )
        history.append({"round": round_num, "title": "继续讨论", "results": results})
        if on_round_complete:
            on_round_complete(round_num, results)

        if check_human_input(results):
            human_context += await _collect_human_input(
                results, human_qa, wait_for_input,
            )

        round_num += 1

    # Summary — use first agent's session
    summarizer_session = agent_sessions[agent_names[0]]
    summary = await run_summary(
        question, human_context, history, agent_names,
        session=summarizer_session, on_chunk=on_chunk,
    )
    if on_round_complete:
        on_round_complete(-1, summary)

    return {
        "history": history,
        "summary": summary,
        "human_qa": human_qa,
        "human_context": human_context,
        "agent_names": agent_names,
    }


async def _collect_human_input(results, human_qa, wait_for_input):
    """收集用户回答"""
    new_context = ""
    all_questions = []
    for agent_name, data in results.items():
        if data.get("needs_human_input") and data.get("questions_for_human"):
            for q in data["questions_for_human"]:
                all_questions.append({"agent": agent_name, "question": q})

    if not all_questions:
        return new_context

    if wait_for_input:
        answers = await wait_for_input(all_questions)
        for i, qa_item in enumerate(all_questions):
            answer = answers[i] if i < len(answers) else ""
            if answer:
                human_qa.append({
                    "agent": qa_item["agent"],
                    "question": qa_item["question"],
                    "answer": answer,
                })
                new_context += "\n用户补充（回答 %s 的问题「%s」）: %s" % (
                    qa_item["agent"], qa_item["question"], answer,
                )
    return new_context
