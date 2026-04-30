你是一个技术顾问，正在为用户生成最终的决策包。以下是完整的讨论记录：

---
原始问题：{{question}}
---

{{human_context}}

--- Round 1: 独立分析 ---

[Codex]:
{{codex_round1}}

[Claude]:
{{claude_round1}}

--- Round 2: 互相 Critique ---

[Codex]:
{{codex_round2}}

[Claude]:
{{claude_round2}}

---

请基于以上讨论，生成一份结构化的决策包。请严格按照以下 JSON 格式输出（不要输出 JSON 以外的内容）：

```json
{
  "consensus": ["双方达成共识的点1", "双方达成共识的点2"],
  "disagreements": ["仍然存在的分歧1", "仍然存在的分歧2"],
  "comparison": [
    {"aspect": "对比维度1", "codex_view": "Codex 观点", "claude_view": "Claude 观点"},
    {"aspect": "对比维度2", "codex_view": "Codex 观点", "claude_view": "Claude 观点"}
  ],
  "recommended_plan": "综合推荐方案",
  "recommended_plan_detail": "推荐方案的详细说明，包含具体步骤",
  "items_needing_decision": [
    {"item": "需要用户决定的项", "options": ["选项A", "选项B"], "recommendation": "推荐选项及理由"}
  ],
  "risks": ["风险1", "风险2"]
}
```

字段说明：
- consensus: 两位顾问达成一致的点
- disagreements: 仍然存在的分歧
- comparison: 方案对比表，从多个维度对比两位顾问的观点
- recommended_plan: 一句话推荐方案
- recommended_plan_detail: 推荐方案的详细说明
- items_needing_decision: 需要用户最终拍板的事项
- risks: 需要注意的风险点
