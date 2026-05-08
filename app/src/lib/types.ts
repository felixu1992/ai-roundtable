export interface AgentInfo {
  name: string
  display_name: string
  role_focus: string
  supports_session: boolean
}

export interface Preset {
  id: string
  name: string
  description: string
  agents: string[]
}

export interface RoundResult {
  conclusion: string
  evidence: string[]
  issues_with_opponent: string[]
  continue_discussion: boolean
  needs_human_input: boolean
  questions_for_human: string[]
  uncertain_points: string[]
}

export interface HistoryEntry {
  round: number
  title: string
  results: Record<string, RoundResult>
}

export interface ComparisonRow {
  aspect: string
  [key: string]: string
}

export interface DecisionItem {
  item: string
  options: string[]
  recommendation: string
}

export interface Summary {
  consensus: string[]
  disagreements: string[]
  comparison: ComparisonRow[]
  recommended_plan: string
  recommended_plan_detail: string
  items_needing_decision: DecisionItem[]
  risks: string[]
  raw?: boolean
  conclusion?: string
}

export interface Discussion {
  id: string
  status: 'pending' | 'running' | 'waiting_input' | 'completed' | 'error'
  question: string
  agents: string[]
  current_round: number
  total_rounds: number
  max_rounds: number
  history: HistoryEntry[]
  summary: Summary | null
  human_qa: HumanQA[]
  error: string | null
}

export interface HumanQA {
  agent: string
  question: string
  answer: string
}

export interface CreateDiscussionRequest {
  question: string
  agents?: string[]
  preset?: string
  repo?: string
  max_rounds?: number
}

export type SSEEvent =
  | { type: 'connected'; data: { id: string; status: string } }
  | { type: 'agent_output'; data: { agent: string; round: number; chunk: string } }
  | { type: 'round_complete'; data: { round: number; results: Record<string, RoundResult> } }
  | { type: 'input_required'; data: { questions: InputQuestion[] } }
  | { type: 'discussion_done'; data: { summary: Summary } }
  | { type: 'error'; data: { message: string } }

export interface InputQuestion {
  agent: string
  question: string
}
