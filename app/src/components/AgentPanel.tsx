import { type Component, Show, For, createMemo } from 'solid-js'
import type { RoundResult } from '../lib/types'

interface Props {
  agentName: string
  displayName: string
  roleFocus: string
  output: string
  currentResult: RoundResult | null
  status: 'idle' | 'thinking' | 'streaming' | 'done'
}

const AgentPanel: Component<Props> = (props) => {
  const statusIndicator = createMemo(() => {
    switch (props.status) {
      case 'thinking':
        return (
          <span class="flex items-center gap-1.5 text-yellow-600 dark:text-yellow-400">
            <span class="w-2 h-2 rounded-full bg-yellow-500 animate-pulse" />
            思考中
          </span>
        )
      case 'streaming':
        return (
          <span class="flex items-center gap-1.5 text-blue-600 dark:text-blue-400">
            <span class="w-2 h-2 rounded-full bg-blue-500 animate-pulse" />
            输出中
          </span>
        )
      case 'done':
        return (
          <span class="flex items-center gap-1.5 text-green-600 dark:text-green-400">
            <span class="w-2 h-2 rounded-full bg-green-500" />
            完成
          </span>
        )
      default:
        return (
          <span class="text-gray-400 dark:text-gray-500">
            等待中
          </span>
        )
    }
  })

  return (
    <div class="flex flex-col h-full bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden">
      {/* Header */}
      <div class="px-4 py-3 border-b border-gray-100 dark:border-gray-700">
        <div class="flex items-center justify-between">
          <div>
            <h3 class="text-sm font-semibold text-gray-900 dark:text-white">
              {props.displayName}
            </h3>
            <p class="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
              {props.roleFocus}
            </p>
          </div>
          {statusIndicator()}
        </div>
      </div>

      {/* Streaming Output */}
      <div class="flex-1 overflow-y-auto px-4 py-3 min-h-0">
        <Show when={props.output}>
          <pre class="text-sm text-gray-800 dark:text-gray-200 whitespace-pre-wrap font-mono leading-relaxed">
            {props.output}
          </pre>
        </Show>

        <Show when={!props.output && props.status === 'idle'}>
          <div class="flex items-center justify-center h-32 text-gray-400 dark:text-gray-500 text-sm">
            等待讨论开始...
          </div>
        </Show>
      </div>

      {/* Current Result Summary */}
      <Show when={props.currentResult}>
        <div class="px-4 py-3 border-t border-gray-100 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/50">
          <Show when={props.currentResult?.conclusion}>
            <div class="mb-2">
              <span class="text-xs font-medium text-gray-500 dark:text-gray-400">结论</span>
              <p class="text-sm text-gray-900 dark:text-white mt-0.5">
                {props.currentResult!.conclusion}
              </p>
            </div>
          </Show>

          <Show when={(props.currentResult?.evidence?.length ?? 0) > 0}>
            <div class="mb-2">
              <span class="text-xs font-medium text-gray-500 dark:text-gray-400">论据</span>
              <ul class="mt-0.5 space-y-0.5">
                <For each={props.currentResult!.evidence}>
                  {(item) => (
                    <li class="text-xs text-gray-600 dark:text-gray-300">- {item}</li>
                  )}
                </For>
              </ul>
            </div>
          </Show>

          <Show when={(props.currentResult?.issues_with_opponent?.length ?? 0) > 0}>
            <div>
              <span class="text-xs font-medium text-orange-500">质疑对方</span>
              <ul class="mt-0.5 space-y-0.5">
                <For each={props.currentResult!.issues_with_opponent}>
                  {(item) => (
                    <li class="text-xs text-orange-600 dark:text-orange-400">- {item}</li>
                  )}
                </For>
              </ul>
            </div>
          </Show>
        </div>
      </Show>
    </div>
  )
}

export default AgentPanel
