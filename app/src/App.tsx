import { type Component, createSignal, onCleanup, Show, For } from 'solid-js'
import type { AgentInfo, InputQuestion, RoundResult, SSEEvent, Summary } from './lib/types'
import { getAgents, streamEvents, submitInput, getDiscussion } from './lib/api'
import NewDiscussion from './components/NewDiscussion'
import Header from './components/Header'
import AgentPanel from './components/AgentPanel'
import HumanInput from './components/HumanInput'
import DecisionBrief from './components/DecisionBrief'

type AgentState = {
  output: string
  status: 'idle' | 'thinking' | 'streaming' | 'done'
  currentResult: RoundResult | null
}

const App: Component = () => {
  const [view, setView] = createSignal<'new' | 'discussion'>('new')
  const [discussionId, setDiscussionId] = createSignal('')
  const [question, setQuestion] = createSignal('')
  const [status, setStatus] = createSignal('pending')
  const [currentRound, setCurrentRound] = createSignal(0)
  const [maxRounds, setMaxRounds] = createSignal(6)
  const [selectedAgents, setSelectedAgents] = createSignal<string[]>([])
  const [summary, setSummary] = createSignal<Summary | null>(null)
  const [error, setError] = createSignal<string | null>(null)
  const [agentStates, setAgentStates] = createSignal<Record<string, AgentState>>({})
  const [agentInfos, setAgentInfos] = createSignal<Record<string, AgentInfo>>({})
  const [inputQuestions, setInputQuestions] = createSignal<InputQuestion[]>([])

  let eventSource: EventSource | null = null

  getAgents().then((r) => {
    const m: Record<string, AgentInfo> = {}
    r.agents.forEach((a) => { m[a.name] = a })
    setAgentInfos(m)
  }).catch(() => {})

  const initAgentState = (agents: string[]) => {
    const prev = agentStates()
    const states: Record<string, AgentState> = {}
    agents.forEach((name) => {
      states[name] = prev[name] || { output: '', status: 'idle' as const, currentResult: null }
    })
    setAgentStates(states)
    setSelectedAgents(agents)
  }

  const updateAgentState = (name: string, patch: Partial<AgentState>) => {
    setAgentStates((prev) => ({
      ...prev,
      [name]: { ...(prev[name] || { output: '', status: 'idle' as const, currentResult: null }), ...patch },
    }))
  }

  const handleStart = (id: string, agents: string[]) => {
    setDiscussionId(id)
    setView('discussion')
    setSummary(null)
    setError(null)
    setCurrentRound(0)
    initAgentState(agents)
    eventSource = streamEvents(id, handleSSEEvent, (err) => {
      setError(err.message)
    })
  }

  const handleSSEEvent = (event: SSEEvent) => {
    switch (event.type) {
      case 'connected':
        setStatus(event.data.status)
        if (event.data.id) {
          getDiscussion(event.data.id).then((d) => {
            setQuestion(d.question)
            setMaxRounds(d.max_rounds)
            setCurrentRound(d.current_round)
            // Recover from completed discussion (e.g. page refresh)
            if (d.status === 'completed' || d.status === 'error') {
              setStatus(d.status)
              if (d.summary) setSummary(d.summary)
              if (d.error) setError(d.error)
              const newStates: Record<string, AgentState> = {}
              for (const record of d.history || []) {
                for (const [name, data] of Object.entries(record.results || {})) {
                  const prev = newStates[name]
                  newStates[name] = {
                    output: prev ? prev.output + '\n' + JSON.stringify(data, null, 2) : JSON.stringify(data, null, 2),
                    status: 'done',
                    currentResult: data as RoundResult,
                  }
                }
              }
              if (Object.keys(newStates).length > 0) {
                setAgentStates(newStates)
              }
            }
          }).catch(() => {})
        }
        break

      case 'agent_output': {
        const { agent, round, chunk } = event.data
        if (round > 0) setCurrentRound(round)
        setAgentStates((prev) => {
          const current = prev[agent] || { output: '', status: 'idle' as const, currentResult: null }
          return {
            ...prev,
            [agent]: { ...current, output: current.output + chunk, status: 'streaming' as const },
          }
        })
        break
      }

      case 'round_complete': {
        const { round, results } = event.data
        if (round > 0) setCurrentRound(round)
        setAgentStates((prev) => {
          const next = { ...prev }
          for (const [name, result] of Object.entries(results)) {
            next[name] = { ...(next[name] || { output: '', status: 'idle' as const, currentResult: null }), status: 'done' as const, currentResult: result as RoundResult }
          }
          return next
        })
        break
      }

      case 'input_required':
        setInputQuestions(event.data.questions)
        setStatus('waiting_input')
        break

      case 'discussion_done':
        setSummary(event.data.summary)
        setStatus('completed')
        eventSource?.close()
        eventSource = null
        break

      case 'error':
        setError(event.data.message)
        setStatus('error')
        break
    }
  }

  const handleInputSubmit = async (answers: string[]) => {
    setInputQuestions([])
    try {
      await submitInput(discussionId(), answers)
      setStatus('running')
    } catch (err: any) {
      setError(err.message)
    }
  }

  const handleNewDiscussion = () => {
    eventSource?.close()
    eventSource = null
    setView('new')
    setAgentStates({})
    setSummary(null)
    setError(null)
    setInputQuestions([])
  }

  onCleanup(() => {
    eventSource?.close()
  })

  return (
    <Show
      when={view() === 'discussion'}
      fallback={<NewDiscussion onStart={handleStart} />}
    >
      <div class="flex flex-col h-screen bg-gray-50 dark:bg-gray-900">
        <Header
          question={question()}
          status={status()}
          currentRound={currentRound()}
          totalRounds={currentRound()}
          maxRounds={maxRounds()}
          agents={selectedAgents()}
          onNewDiscussion={handleNewDiscussion}
        />

        <div class="flex-1 flex min-h-0">
          <div class="flex-1 flex gap-4 p-4 overflow-hidden">
            <For each={selectedAgents()}>
              {(name) => {
                const info = () => agentInfos()[name]
                const state = () => agentStates()[name] || { output: '', status: 'idle' as const, currentResult: null }
                return (
                  <div class="flex-1 min-w-0">
                    <AgentPanel
                      agentName={name}
                      displayName={info()?.display_name || name}
                      roleFocus={info()?.role_focus || ''}
                      output={state().output}
                      currentResult={state().currentResult}
                      status={state().status}
                    />
                  </div>
                )
              }}
            </For>
          </div>
        </div>

        <Show when={summary() && status() === 'completed'}>
          <div class="border-t border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 max-h-96 overflow-y-auto p-6">
            <DecisionBrief summary={summary()!} agents={selectedAgents()} />
          </div>
        </Show>

        <Show when={error()}>
          <div class="px-4 py-2 bg-red-50 dark:bg-red-900/20 text-red-600 dark:text-red-400 text-sm border-t border-red-200 dark:border-red-800">
            Error: {error()}
          </div>
        </Show>

        <Show when={inputQuestions().length > 0}>
          <HumanInput
            questions={inputQuestions()}
            onSubmit={handleInputSubmit}
          />
        </Show>
      </div>
    </Show>
  )
}

export default App
