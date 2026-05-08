import type {
  AgentInfo,
  Preset,
  Discussion,
  CreateDiscussionRequest,
  SSEEvent,
} from './types'

const BASE = '/api'

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, options)
  const data = await res.json()
  if (!res.ok) {
    throw new Error(data.error || `HTTP ${res.status}`)
  }
  return data as T
}

export async function getAgents(): Promise<{ agents: AgentInfo[] }> {
  return request('/agents')
}

export async function getPresets(): Promise<{ presets: Preset[] }> {
  return request('/presets')
}

export async function createDiscussion(
  body: CreateDiscussionRequest,
): Promise<{ id: string; status: string; agents: string[] }> {
  return request('/discussion', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function getDiscussion(id: string): Promise<Discussion> {
  return request('/discussion/' + id)
}

export async function submitInput(
  id: string,
  answers: string[],
): Promise<{ status: string }> {
  return request('/discussion/' + id + '/input', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ answers }),
  })
}

export async function getBrief(id: string): Promise<{ summary: object }> {
  return request('/discussion/' + id + '/brief')
}

export function streamEvents(
  id: string,
  onEvent: (event: SSEEvent) => void,
  onError?: (err: Error) => void,
): EventSource {
  const es = new EventSource(BASE + '/discussion/' + id + '/events')

  es.onmessage = (e) => {
    try {
      const event = JSON.parse(e.data) as SSEEvent
      onEvent(event)
    } catch {
      // ignore parse errors
    }
  }

  es.onerror = () => {
    onError?.(new Error('SSE connection error'))
    es.close()
  }

  return es
}
