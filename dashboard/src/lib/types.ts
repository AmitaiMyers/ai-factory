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
  /** The factory job this agent works for ('' when you started it on its own). */
  jobId: string
  /** Computer agents can take a follow-up message once they've stopped working. */
  canFollowUp: boolean
}

export type JobStage =
  | 'idea'
  | 'planning'
  | 'plan_ready'
  | 'building'
  | 'checking'
  | 'decide'
  | 'accepted'
  | 'stuck'

/** What you decide about a job (JobSetup in runner/jobs.py). Fixed once the build starts. */
export interface JobSetup {
  prompt: string
  cwd: string
  preset: string
  role_prompt: string
  disallowed_tools: string[]
  permission_mode: string
  model: string
  criteria: string[]
  check_command: string
  auto_fixes: number
  needs_judgment: boolean | null
  is_ready: boolean | null
}

export interface JobCheck {
  text: string
  result: 'met' | 'not_met' | 'unsure'
  evidence: string
}

/** A job on the factory line, exactly as the runner reports it (Job in runner/jobs.py). Times are in seconds. */
export interface Job {
  id: string
  title: string
  setup: JobSetup
  stage: JobStage
  created_at: number
  updated_at: number
  plan: string
  agent_version: number
  planner_id: string
  builder_id: string
  checker_id: string
  checks: JobCheck[]
  problems: string[]
  fixes_used: number
  send_backs: string[]
  stuck_stage: JobStage | ''
  error: string
  history: Array<{ at: number; text: string; detail: string }>
  /** The agent working on it right now ('' when none is). */
  agent_id: string
  activity: string
}

export interface PlaybookEntry {
  rules: string
  versions: Array<{ number: number; rules: string; created_at: number }>
}

/** House rules and versions per ready agent id. */
export type Playbook = Record<string, PlaybookEntry>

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
