import { type Component, Show } from 'solid-js'

interface Props {
  question: string
  status: string
  currentRound: number
  totalRounds: number
  maxRounds: number
  agents: string[]
  onNewDiscussion: () => void
}

const Header: Component<Props> = (props) => {
  const statusText = () => {
    switch (props.status) {
      case 'running': return '讨论中'
      case 'waiting_input': return '等待输入'
      case 'completed': return '已完成'
      case 'error': return '出错'
      default: return '准备中'
    }
  }

  const statusColor = () => {
    switch (props.status) {
      case 'running': return 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'
      case 'waiting_input': return 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400'
      case 'completed': return 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400'
      case 'error': return 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400'
      default: return 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300'
    }
  }

  return (
    <header class="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800">
      <div class="flex items-center gap-4 min-w-0">
        <h1 class="text-lg font-bold text-gray-900 dark:text-white whitespace-nowrap">
          AI Roundtable
        </h1>
        <Show when={props.question}>
          <span class="text-sm text-gray-500 dark:text-gray-400 truncate max-w-md">
            {props.question}
          </span>
        </Show>
      </div>

      <div class="flex items-center gap-3">
        <Show when={props.agents.length > 0}>
          <span class="text-xs text-gray-400 dark:text-gray-500">
            {props.agents.join(' + ')}
          </span>
        </Show>

        <Show when={props.currentRound > 0}>
          <span class="text-xs text-gray-400 dark:text-gray-500">
            R{props.currentRound}/{props.maxRounds}
          </span>
        </Show>

        <span class={`px-2 py-1 rounded text-xs font-medium ${statusColor()}`}>
          {statusText()}
        </span>

        <button
          onClick={props.onNewDiscussion}
          class="px-3 py-1.5 text-sm rounded-lg border border-gray-300 dark:border-gray-600
                 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700
                 transition-colors"
        >
          新讨论
        </button>
      </div>
    </header>
  )
}

export default Header
