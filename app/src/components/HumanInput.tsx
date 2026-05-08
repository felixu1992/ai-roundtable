import { type Component, For, createSignal } from 'solid-js'
import type { InputQuestion } from '../lib/types'

interface Props {
  questions: InputQuestion[]
  onSubmit: (answers: string[]) => void
}

const HumanInput: Component<Props> = (props) => {
  const answers = createSignal<Record<number, string>>({})

  const setAnswer = (index: number, value: string) => {
    const current = { ...answers[0]() }
    current[index] = value
    answers[1](current)
  }

  const handleSubmit = () => {
    const result = props.questions.map((_, i) => answers[0]()[i] || '')
    props.onSubmit(result)
  }

  return (
    <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div class="bg-white dark:bg-gray-800 rounded-xl shadow-xl max-w-lg w-full mx-4 p-6">
        <h3 class="text-lg font-semibold text-gray-900 dark:text-white mb-4">
          需要你的输入
        </h3>

        <div class="space-y-4">
          <For each={props.questions}>
            {(q, i) => (
              <div>
                <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  <span class="text-xs text-indigo-600 dark:text-indigo-400">
                    {q.agent}
                  </span>
                  {' '}
                  <span class="text-gray-900 dark:text-white">{q.question}</span>
                </label>
                <textarea
                  value={answers[0]()[i()] || ''}
                  onInput={(e) => setAnswer(i(), e.currentTarget.value)}
                  rows={2}
                  placeholder="输入你的回答..."
                  class="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600
                         bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm
                         focus:ring-2 focus:ring-indigo-500 focus:border-transparent
                         placeholder-gray-400 resize-none"
                />
              </div>
            )}
          </For>
        </div>

        <div class="flex justify-end gap-3 mt-6">
          <button
            onClick={handleSubmit}
            class="px-5 py-2 rounded-lg bg-indigo-600 text-white text-sm font-medium
                   hover:bg-indigo-700 transition-colors"
          >
            提交回答
          </button>
        </div>
      </div>
    </div>
  )
}

export default HumanInput
