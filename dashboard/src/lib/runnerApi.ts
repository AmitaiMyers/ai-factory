import { requestJson } from './http'
import { normalizeUrl, settings } from './settings'
import type { AgentDetail, AgentStatus, AgentSummary, FeedEvent, Job, JobSetup, Playbook, PlaybookEntry } from './types'

/** The agent as the runner on your computer reports it (runner/agents.py → Agent). */
export interface RunnerAgent {
  id: string
  title: string
  prompt: string
  cwd: string
  permission_mode: string
  model: string
  status: 'running' | 'done' | 'failed' | 'stopped'
  created_at: number
  updated_at: number
  session_id: string
  cost_usd: number
  turns: number
  last_activity: string
  error: string
  preset: string
  /** Missing from runners older than 1.1. */
  job_id?: string
}

export interface RunnerHealth {
  ok: boolean
  version: string
  hostname: string
  platform: string
  root: string
  claude_version: string
  running: number
  permission_modes: string[]
}

export interface FolderEntry {
  name: string
  path: string
  is_git: boolean
}

export interface FolderListing {
  path: string
  parent: string | null
  root: string
  is_git: boolean
  dirs: FolderEntry[]
}

export interface StartComputerAgent {
  prompt: string
  cwd: string
  permission_mode: string
  model: string
  preset: string
  append_system_prompt: string
  disallowed_tools: string[]
}

const OFFLINE =
  "Can't reach your computer. Check that the runner is running and that Tailscale is on on both devices."

function explain(status: number, detail: string): string {
  if (status === 401) return 'Your computer rejected the token. Pair this device again from the runner.'
  if (status === 404 && !detail) return 'That address answered, but no AI Factory runner is there. Check the address in Settings.'
  return detail || `Your computer answered with an error (HTTP ${status}).`
}

export function runnerHeaders(): Record<string, string> {
  return { Authorization: `Bearer ${settings.runnerToken}`, 'Content-Type': 'application/json' }
}

export function runnerUrl(path: string): string {
  return `${normalizeUrl(settings.runnerUrl)}${path}`
}

function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  return requestJson<T>(runnerUrl(path), { ...init, headers: runnerHeaders() }, explain, OFFLINE)
}

export function toSummary(raw: RunnerAgent): AgentSummary {
  return {
    key: `computer:${raw.id}`,
    id: raw.id,
    where: 'computer',
    title: raw.title,
    prompt: raw.prompt,
    status: raw.status satisfies AgentStatus,
    createdAt: raw.created_at * 1000,
    updatedAt: raw.updated_at * 1000,
    lastActivity: raw.last_activity,
    costUsd: raw.cost_usd,
    turns: raw.turns,
    location: raw.cwd,
    error: raw.error,
    runUrl: '',
    preset: raw.preset,
    jobId: raw.job_id ?? '',
    canFollowUp: raw.status !== 'running' && raw.session_id !== '' && !raw.job_id,
  }
}

function send<T>(method: 'POST' | 'PUT', path: string, body?: unknown): Promise<T> {
  return call<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) })
}

export type JobAction = 'plan' | 'build' | 'accept' | 'retry' | 'stop'

export const runnerJobs = {
  list: () => call<Job[]>('/api/jobs'),
  get: (id: string) => call<Job>(`/api/jobs/${id}`),
  add: (setup: JobSetup) => send<Job>('POST', '/api/jobs', setup),
  update: (id: string, setup: JobSetup) => send<Job>('PUT', `/api/jobs/${id}`, setup),
  act: (id: string, action: JobAction) => send<Job>('POST', `/api/jobs/${id}/${action}`),
  sendBack: (id: string, note: string) => send<Job>('POST', `/api/jobs/${id}/send-back`, { note }),
  remove: (id: string) => call<void>(`/api/jobs/${id}`, { method: 'DELETE' }),
  playbook: () => call<Playbook>('/api/playbook'),
  setRules: (preset: string, rules: string) => send<PlaybookEntry>('PUT', `/api/playbook/${preset}`, { rules }),
}

export const runner = {
  health: () => call<RunnerHealth>('/api/health'),
  folders: (path: string) => call<FolderListing>(`/api/folders?path=${encodeURIComponent(path)}`),
  list: async () => (await call<RunnerAgent[]>('/api/agents')).map(toSummary),
  start: async (body: StartComputerAgent) =>
    toSummary(await call<RunnerAgent>('/api/agents', { method: 'POST', body: JSON.stringify(body) })),
  get: async (id: string): Promise<AgentDetail> => {
    const detail = await call<{ agent: RunnerAgent; events: FeedEvent[] }>(`/api/agents/${id}`)
    return { agent: toSummary(detail.agent), events: detail.events }
  },
  send: async (id: string, prompt: string) =>
    toSummary(
      await call<RunnerAgent>(`/api/agents/${id}/messages`, { method: 'POST', body: JSON.stringify({ prompt }) }),
    ),
  stop: async (id: string) => toSummary(await call<RunnerAgent>(`/api/agents/${id}/stop`, { method: 'POST' })),
  remove: (id: string) => call<void>(`/api/agents/${id}`, { method: 'DELETE' }),
  streamUrl: (id: string, after: number) => runnerUrl(`/api/agents/${id}/stream?after=${after}`),
}
