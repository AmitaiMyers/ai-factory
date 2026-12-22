export type Where = 'computer' | 'cloud'

export type AgentStatus = 'queued' | 'running' | 'done' | 'failed' | 'stopped'

/** One agent as the dashboard shows it, whether it runs on your computer or in the cloud. */
export interface AgentSummary {
  /** Unique across both places: "computer:<id>" or "cloud:<id>". */
  key: string
  id: string
  where: Where
  title: string
  prompt: string
  status: AgentStatus
  createdAt: number
  updatedAt: number
  lastActivity: string
  costUsd: number
  turns: number
  /** Folder on the computer, or repository in the cloud ('' for an empty workspace). */
  location: string
  error: string
  /** Link to the GitHub Actions run (cloud only). */
  runUrl: string
  /** Ready agent id ('' for custom). */
  preset: string
  /** Computer agents can take a follow-up message once they've stopped working. */
  canFollowUp: boolean
}

/** One line of Claude Code's stream-json output (or one the runner added), with its position. */
export interface FeedEvent {
  seq: number
  /** Seconds since epoch, as Python's time.time(). */
  at: number
  data: StreamEvent
}

/** Claude Code stream-json events are open-ended; we read the fields we know. */
export interface StreamEvent {
  type: string
  subtype?: string
  [field: string]: unknown
}

export interface AgentDetail {
  agent: AgentSummary
  events: FeedEvent[]
}
