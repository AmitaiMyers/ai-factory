import type { PendingCloudAgent } from './settings'
import type { AgentStatus, AgentSummary, FeedEvent } from './types'

/**
 * Pure helpers for cloud agents (no network, no browser state), so they are easy to test.
 * Cloud agents are runs of .github/workflows/agent.yml. Each run's live feed is one comment
 * on the repo's "AI Factory agent feed" issue, written by cloud/run_agent.py.
 */
export const FEED_MARKER = '<!-- ai-factory:'
const RUN_TITLE = /\[([A-Za-z0-9_-]+)\]\s*$/
const TITLE_LENGTH = 80

export interface WorkflowRun {
  id: number
  display_title: string
  status: string
  conclusion: string | null
  created_at: string
  updated_at: string
  html_url: string
}

/** The JSON inside a feed comment (see Feed in cloud/run_agent.py). */
export interface CloudFeed {
  commentId: number
  id: string
  title: string
  prompt: string
  repo: string
  mode: string
  model: string
  preset: string
  status: 'running' | 'done' | 'failed'
  run_id: number
  run_url: string
  started_at: number
  updated_at: number
  session_id: string
  cost_usd: number
  turns: number
  result: string
  dropped: number
  events: FeedEvent[]
}

export interface IssueComment {
  id: number
  body: string
}

export interface StartCloudAgent {
  prompt: string
  repo: string
  mode: string
  model: string
  preset: string
  systemPrompt: string
  disallowedTools: string[]
}

export function newAgentId(): string {
  return crypto.randomUUID().replace(/-/g, '').slice(0, 12)
}

export function titleFrom(prompt: string): string {
  const firstLine = prompt.split('\n').find((line) => line.trim() !== '') ?? prompt
  const flat = firstLine.trim().replace(/\s+/g, ' ')
  return flat.length <= TITLE_LENGTH ? flat : `${flat.slice(0, TITLE_LENGTH - 1)}…`
}

export function agentIdFromRunTitle(title: string): string | null {
  const match = RUN_TITLE.exec(title)
  return match === null ? null : match[1]
}

export function runTitleText(title: string): string {
  return title.replace(RUN_TITLE, '').trim()
}

export function parseFeedComment(comment: IssueComment): CloudFeed | null {
  if (!comment.body.startsWith(FEED_MARKER)) return null
  const start = comment.body.indexOf('```json\n')
  const end = comment.body.lastIndexOf('\n```')
  if (start === -1 || end <= start) return null
  const feed = JSON.parse(comment.body.slice(start + '```json\n'.length, end)) as Omit<CloudFeed, 'commentId'>
  return { ...feed, commentId: comment.id }
}

export function cloudStatus(run: WorkflowRun | undefined, feed: CloudFeed | undefined): AgentStatus {
  if (run !== undefined && run.status === 'completed') {
    if (run.conclusion === 'cancelled') return 'stopped'
    if (run.conclusion === 'success') return 'done'
    if (feed !== undefined && feed.status === 'done') return 'done'
    return 'failed'
  }
  if (feed !== undefined) return feed.status
  if (run !== undefined && run.status === 'in_progress') return 'running'
  return 'queued'
}

function lastActivityOf(feed: CloudFeed | undefined, status: AgentStatus): string {
  if (feed !== undefined && feed.result) return feed.result
  if (feed !== undefined) {
    for (let index = feed.events.length - 1; index >= 0; index--) {
      const line = describeForCard(feed.events[index])
      if (line) return line
    }
  }
  return status === 'queued' ? 'Waiting for a GitHub runner…' : ''
}

/** Same idea as describe_event in runner/agents.py, for cloud cards. */
function describeForCard(event: FeedEvent): string {
  if (event.data.type !== 'assistant') return ''
  const message = event.data.message as { content: Array<Record<string, unknown>> }
  const last = message.content[message.content.length - 1]
  if (last === undefined) return ''
  if (last.type === 'text') return String(last.text).replace(/\s+/g, ' ').slice(0, 140)
  if (last.type === 'tool_use') return `${String(last.name)}`
  return ''
}

/** Merge what we know about one cloud agent into the shared summary shape. */
export function cloudSummary(
  id: string,
  run: WorkflowRun | undefined,
  feed: CloudFeed | undefined,
  pending: PendingCloudAgent | undefined,
): AgentSummary {
  const status = cloudStatus(run, feed)
  const prompt = feed?.prompt ?? pending?.prompt ?? ''
  const title = feed?.title ?? (prompt ? titleFrom(prompt) : run ? runTitleText(run.display_title) : 'Cloud agent')
  const createdAt = feed ? feed.started_at * 1000 : run ? Date.parse(run.created_at) : (pending?.createdAt ?? Date.now())
  const updatedAt = feed ? feed.updated_at * 1000 : run ? Date.parse(run.updated_at) : createdAt
  return {
    key: `cloud:${id}`,
    id,
    where: 'cloud',
    title,
    prompt,
    status,
    createdAt,
    updatedAt,
    lastActivity: lastActivityOf(feed, status),
    costUsd: feed?.cost_usd ?? 0,
    turns: feed?.turns ?? 0,
    location: feed?.repo ?? pending?.repo ?? '',
    error: status === 'failed' && !feed?.result ? 'The run failed. Open it on GitHub to see why.' : '',
    runUrl: run?.html_url ?? feed?.run_url ?? '',
    preset: feed?.preset ?? pending?.preset ?? '',
    jobId: '',
    canFollowUp: false,
  }
}
