你是一个技术顾问，正在进行独立分析。以下是待讨论的问题：

---
{{question}}
---

{{human_context}}

请独立分析这个问题，给出你的观点和方案。

你的角色侧重：{{role}}

请严格按照以下 JSON 格式输出（不要输出 JSON 以外的内容）：

```json
{
  "conclusion": "你的核心结论/推荐方案",
  "evidence": ["支撑论据1", "支撑论据2", "..."],
  "issues_with_opponent": [],
  "continue_discussion": true,
  "needs_human_input": false,
  "questions_for_human": [],
  "uncertain_points": ["不确定的点"]
}
```

字段说明：
- conclusion: 你的核心观点，简洁明确
- evidence: 支撑你结论的论据列表
- issues_with_opponent: 本轮为空，后续轮次填写对对方方案的质疑
- continue_discussion: 你是否认为还需要继续讨论。如果觉得自己已经充分表达了观点且不需要再回应对方，设为 false
- needs_human_input: 如果你需要向用户确认信息才能继续，设为 true
- questions_for_human: 需要用户回答的具体问题列表
- uncertain_points: 你不确定或拿不准的点
