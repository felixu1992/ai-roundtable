import { type Component, createSignal, For, Show } from 'solid-js'
import type { AgentInfo, Preset } from '../lib/types'
import { getAgents, getPresets, createDiscussion } from '../lib/api'

interface Props {
  onStart: (id: string, agents: string[]) => void
}

const NewDiscussion: Component<Props> = (props) => {
  const [question, setQuestion] = createSignal('')
  const [repo, setRepo] = createSignal('')
  const [agents, setAgents] = createSignal<AgentInfo[]>([])
  const [presets, setPresets] = createSignal<Preset[]>([])
  const [selectedAgents, setSelectedAgents] = createSignal<string[]>([])
  const [selectedPreset, setSelectedPreset] = createSignal('')
  const [maxRounds, setMaxRounds] = createSignal(6)
  const [loading, setLoading] = createSignal(false)
  const [error, setError] = createSignal('')

  // Load agents and presets on mount
  getAgents().then((r) => setAgents(r.agents)).catch(() => {})
  getPresets().then((r) => setPresets(r.presets)).catch(() => {})

  const toggleAgent = (name: string) => {
    const current = selectedAgents()
    if (current.includes(name)) {
      setSelectedAgents(current.filter((a) => a !== name))
    } else {
      setSelectedAgents([...current, name])
    }
    setSelectedPreset('')
  }

  const selectPreset = (id: string) => {
    setSelectedPreset(id)
    const preset = presets().find((p) => p.id === id)
    if (preset) {
      setSelectedAgents(preset.agents)
    }
  }

  const handleSubmit = async (e: Event) => {
    e.preventDefault()
    const q = question().trim()
    if (!q) return

    setLoading(true)
    setError('')
    try {
      const result = await createDiscussion({
        question: q,
        agents: selectedAgents().length > 0 ? selectedAgents() : undefined,
        preset: selectedPreset() || undefined,
        repo: repo().trim() || undefined,
        max_rounds: maxRounds(),
      })
      props.onStart(result.id, result.agents || [])
    } catch (err: any) {
      setError(err.message || 'Failed to create discussion')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div class="flex items-center justify-center min-h-screen bg-gray-50 dark:bg-gray-900">
      <div class="w-full max-w-2xl p-8">
        <h1 class="text-3xl font-bold text-gray-900 dark:text-white mb-2">
          AI Roundtable
        </h1>
        <p class="text-gray-500 dark:text-gray-400 mb-8">
          多 AI 圆桌讨论协调器
        </p>

        <form onSubmit={handleSubmit} class="space-y-6">
          {/* Question */}
          <div>
            <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
              讨论问题
            </label>
            <textarea
              value={question()}
              onInput={(e) => setQuestion(e.currentTarget.value)}
              placeholder="输入你想讨论的技术问题..."
              rows={3}
              class="w-full px-4 py-3 rounded-lg border border-gray-300 dark:border-gray-600
                     bg-white dark:bg-gray-800 text-gray-900 dark:text-white
                     focus:ring-2 focus:ring-indigo-500 focus:border-transparent
                     placeholder-gray-400 resize-none"
            />
          </div>

          {/* Repo */}
          <div>
            <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
              目标项目路径（可选）
            </label>
            <input
              type="text"
              value={repo()}
              onInput={(e) => setRepo(e.currentTarget.value)}
              placeholder="/path/to/project"
              class="w-full px-4 py-2 rounded-lg border border-gray-300 dark:border-gray-600
                     bg-white dark:bg-gray-800 text-gray-900 dark:text-white
                     focus:ring-2 focus:ring-indigo-500 focus:border-transparent
                     placeholder-gray-400"
            />
          </div>

          {/* Presets */}
          <Show when={presets().length > 0}>
            <div>
              <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                预设组合
              </label>
              <div class="flex flex-wrap gap-2">
                <For each={presets()}>
                  {(preset) => (
                    <button
                      type="button"
                      onClick={() => selectPreset(preset.id)}
                      class={`px-4 py-2 rounded-lg text-sm font-medium transition-colors
                        ${selectedPreset() === preset.id
                          ? 'bg-indigo-600 text-white'
                          : 'bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-600'
                        }`}
                    >
                      {preset.name}
                    </button>
                  )}
                </For>
              </div>
            </div>
          </Show>

          {/* Agent Selection */}
          <Show when={agents().length > 0}>
            <div>
              <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                参与者（自定义选择覆盖预设）
              </label>
              <div class="flex flex-wrap gap-3">
                <For each={agents()}>
                  {(agent) => (
                    <label class="flex items-center gap-2 px-4 py-2 rounded-lg border
                                  border-gray-300 dark:border-gray-600 cursor-pointer
                                  hover:border-indigo-400 transition-colors">
                      <input
                        type="checkbox"
                        checked={selectedAgents().includes(agent.name)}
                        onChange={() => toggleAgent(agent.name)}
                        class="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                      />
                      <div>
                        <div class="text-sm font-medium text-gray-900 dark:text-white">
                          {agent.display_name}
                        </div>
                        <div class="text-xs text-gray-500 dark:text-gray-400">
                          {agent.role_focus}
                        </div>
                      </div>
                    </label>
                  )}
                </For>
              </div>
            </div>
          </Show>

          {/* Max Rounds */}
          <div>
            <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
              最大轮次
            </label>
            <input
              type="number"
              value={maxRounds()}
              onInput={(e) => setMaxRounds(parseInt(e.currentTarget.value) || 6)}
              min={1}
              max={20}
              class="w-24 px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600
                     bg-white dark:bg-gray-800 text-gray-900 dark:text-white
                     focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
            />
          </div>

          {/* Error */}
          <Show when={error()}>
            <div class="p-3 rounded-lg bg-red-50 dark:bg-red-900/20 text-red-600 dark:text-red-400 text-sm">
              {error()}
            </div>
          </Show>

          {/* Submit */}
          <button
            type="submit"
            disabled={loading() || !question().trim()}
            class="w-full py-3 px-4 rounded-lg bg-indigo-600 text-white font-medium
                   hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed
                   transition-colors"
          >
            {loading() ? '创建中...' : '开始讨论'}
          </button>
        </form>
      </div>
    </div>
  )
}

export default NewDiscussion
