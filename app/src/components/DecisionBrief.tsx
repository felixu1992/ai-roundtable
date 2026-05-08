import { type Component, For, Show } from 'solid-js'
import type { Summary } from '../lib/types'

interface Props {
  summary: Summary
  agents: string[]
}

const DecisionBrief: Component<Props> = (props) => {
  const agentDisplayName = (name: string) => {
    const map: Record<string, string> = { codex: 'Codex', claude: 'Claude' }
    return map[name] || name
  }

  return (
    <div class="space-y-6">
      <h2 class="text-xl font-bold text-gray-900 dark:text-white">决策包</h2>

      {/* Consensus */}
      <Show when={(props.summary.consensus?.length ?? 0) > 0}>
        <div>
          <h3 class="text-sm font-semibold text-green-700 dark:text-green-400 mb-2">
            共识
          </h3>
          <ul class="space-y-1">
            <For each={props.summary.consensus}>
              {(item) => (
                <li class="text-sm text-gray-700 dark:text-gray-300 flex gap-2">
                  <span class="text-green-500 mt-0.5">+</span>
                  {item}
                </li>
              )}
            </For>
          </ul>
        </div>
      </Show>

      {/* Disagreements */}
      <Show when={(props.summary.disagreements?.length ?? 0) > 0}>
        <div>
          <h3 class="text-sm font-semibold text-orange-700 dark:text-orange-400 mb-2">
            分歧
          </h3>
          <ul class="space-y-1">
            <For each={props.summary.disagreements}>
              {(item) => (
                <li class="text-sm text-gray-700 dark:text-gray-300 flex gap-2">
                  <span class="text-orange-500 mt-0.5">!</span>
                  {item}
                </li>
              )}
            </For>
          </ul>
        </div>
      </Show>

      {/* Comparison Table */}
      <Show when={(props.summary.comparison?.length ?? 0) > 0}>
        <div>
          <h3 class="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-2">
            方案对比
          </h3>
          <div class="overflow-x-auto">
            <table class="w-full text-sm border-collapse">
              <thead>
                <tr class="border-b border-gray-200 dark:border-gray-700">
                  <th class="text-left py-2 px-3 text-gray-500 dark:text-gray-400 font-medium">
                    维度
                  </th>
                  <For each={props.agents}>
                    {(name) => (
                      <th class="text-left py-2 px-3 text-gray-500 dark:text-gray-400 font-medium">
                        {agentDisplayName(name)}
                      </th>
                    )}
                  </For>
                </tr>
              </thead>
              <tbody>
                <For each={props.summary.comparison}>
                  {(row) => (
                    <tr class="border-b border-gray-100 dark:border-gray-700/50">
                      <td class="py-2 px-3 text-gray-900 dark:text-white font-medium">
                        {row.aspect}
                      </td>
                      <For each={props.agents}>
                        {(name) => (
                          <td class="py-2 px-3 text-gray-600 dark:text-gray-300">
                            {row[name + '_view'] || '-'}
                          </td>
                        )}
                      </For>
                    </tr>
                  )}
                </For>
              </tbody>
            </table>
          </div>
        </div>
      </Show>

      {/* Recommended Plan */}
      <Show when={props.summary.recommended_plan}>
        <div class="p-4 rounded-lg bg-indigo-50 dark:bg-indigo-900/20 border border-indigo-200 dark:border-indigo-800">
          <h3 class="text-sm font-semibold text-indigo-700 dark:text-indigo-400 mb-1">
            推荐方案
          </h3>
          <p class="text-sm text-gray-900 dark:text-white font-medium">
            {props.summary.recommended_plan}
          </p>
          <Show when={props.summary.recommended_plan_detail}>
            <p class="text-sm text-gray-600 dark:text-gray-300 mt-2">
              {props.summary.recommended_plan_detail}
            </p>
          </Show>
        </div>
      </Show>

      {/* Items Needing Decision */}
      <Show when={(props.summary.items_needing_decision?.length ?? 0) > 0}>
        <div>
          <h3 class="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-2">
            需要你决定
          </h3>
          <div class="space-y-3">
            <For each={props.summary.items_needing_decision}>
              {(item) => (
                <div class="p-3 rounded-lg border border-gray-200 dark:border-gray-600">
                  <p class="text-sm font-medium text-gray-900 dark:text-white">
                    {item.item}
                  </p>
                  <Show when={(item.options?.length ?? 0) > 0}>
                    <div class="flex flex-wrap gap-2 mt-2">
                      <For each={item.options}>
                        {(opt) => (
                          <span class="px-2 py-1 text-xs rounded bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-300">
                            {opt}
                          </span>
                        )}
                      </For>
                    </div>
                  </Show>
                  <Show when={item.recommendation}>
                    <p class="text-xs text-indigo-600 dark:text-indigo-400 mt-2">
                      推荐: {item.recommendation}
                    </p>
                  </Show>
                </div>
              )}
            </For>
          </div>
        </div>
      </Show>

      {/* Risks */}
      <Show when={(props.summary.risks?.length ?? 0) > 0}>
        <div>
          <h3 class="text-sm font-semibold text-red-700 dark:text-red-400 mb-2">
            风险提示
          </h3>
          <ul class="space-y-1">
            <For each={props.summary.risks}>
              {(item) => (
                <li class="text-sm text-gray-700 dark:text-gray-300 flex gap-2">
                  <span class="text-red-500 mt-0.5">*</span>
                  {item}
                </li>
              )}
            </For>
          </ul>
        </div>
      </Show>
    </div>
  )
}

export default DecisionBrief
