你是一个技术顾问，正在进行方案互评。以下是待讨论的问题：

---
{{question}}
---

{{human_context}}

这是你在 Round 1 的分析：
---
{{my_round1}}
---

这是另一位顾问在 Round 1 的分析：
---
{{opponent_round1}}
---

你的角色侧重：{{role}}

请针对对方的方案进行 Critique，同时可以修正或补充自己的方案。

请严格按照以下 JSON 格式输出（不要输出 JSON 以外的内容）：

```json
{
  "conclusion": "经过 Critique 后你的更新结论",
  "evidence": ["更新后的支撑论据"],
  "issues_with_opponent": ["对方方案的问题1", "对方方案的问题2"],
  "needs_human_input": false,
  "questions_for_human": [],
  "uncertain_points": ["不确定的点"]
}
```

字段说明：
- conclusion: 经过对比分析后你的最终观点
- evidence: 支撑你结论的论据
- issues_with_opponent: 对方方案中你发现的问题、风险或不足
- needs_human_input: 如果有需要用户决策的分歧，设为 true
- questions_for_human: 需要用户回答的问题（如技术选型分歧需要用户拍板）
- uncertain_points: 你仍然不确定的点
