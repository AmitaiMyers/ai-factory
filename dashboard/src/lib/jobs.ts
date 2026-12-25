import type { IconName } from './icons'
import type { AgentStatus, AgentSummary, Job, JobCheck, JobStage } from './types'

/** Pure helpers for the factory line (no network, no browser state), so they are easy to test. */

// ---- how a stage looks ---------------------------------------------------------------

export type Tone = 'quiet' | 'live' | 'warning' | 'success' | 'danger'

export interface StageLook {
  label: string
  tone: Tone
  /** null shows the pulsing "working" dot. */
  icon: IconName | null
}

export const STAGE_LOOKS: Record<JobStage, StageLook> = {
  idea: { label: 'Idea', tone: 'quiet', icon: 'bulb' },
  planning: { label: 'Planning', tone: 'live', icon: null },
  plan_ready: { label: 'Approve the plan', tone: 'warning', icon: 'user' },
  building: { label: 'Building', tone: 'live', icon: null },
  checking: { label: 'Checking', tone: 'live', icon: null },
  decide: { label: 'Your call', tone: 'warning', icon: 'user' },
  accepted: { label: 'Accepted', tone: 'success', icon: 'check' },
  stuck: { label: 'Stuck', tone: 'danger', icon: 'alert' },
}

export const STATUS_LOOKS: Record<AgentStatus, StageLook> = {
  queued: { label: 'Queued', tone: 'warning', icon: 'clock' },
  running: { label: 'Running', tone: 'live', icon: null },
  done: { label: 'Done', tone: 'success', icon: 'check' },
  failed: { label: 'Failed', tone: 'danger', icon: 'alert' },
  stopped: { label: 'Stopped', tone: 'quiet', icon: 'stop' },
}

export const LINE_STEPS = ['Plan', 'Build', 'Check', 'Your call'] as const
export type StepState = 'done' | 'working' | 'waiting' | 'problem' | 'skipped' | 'todo'

const STEP_OF_STAGE: Record<Exclude<JobStage, 'stuck'>, number> = {
  idea: -1,
  planning: 0,
  plan_ready: 0,
  building: 1,
  checking: 2,
  decide: 3,
  accepted: LINE_STEPS.length,
}

/** Something is clearly wrong. An item the checker wasn't sure about is for you to judge. */
export function checkFailed(job: Job): boolean {
  return job.problems.length > 0 || job.checks.some((check) => check.result === 'not_met')
}

export function stepStates(job: Job): StepState[] {
  const isStuck = job.stage === 'stuck'
  const waitsForYou = job.stage === 'plan_ready' || job.stage === 'decide'
  const stage = (isStuck ? job.stuck_stage : job.stage) as Exclude<JobStage, 'stuck'>
  const current = STEP_OF_STAGE[stage]
  return LINE_STEPS.map((_, index) => {
    if (index === current) return isStuck ? 'problem' : waitsForYou ? 'waiting' : 'working'
    if (index > current) return 'todo'
    if (LINE_STEPS[index] === 'Check' && checkFailed(job)) return 'problem'
    return index === 0 && job.planner_id === '' ? 'skipped' : 'done'
  })
}

export function checksSummary(checks: JobCheck[], problems: string[]): string {
  const met = checks.filter((check) => check.result === 'met').length
  const base = `${met} of ${checks.length} met`
  return problems.length ? `${base}, ${problems.length} other ${problems.length === 1 ? 'problem' : 'problems'}` : base
}

/** The one line a job card shows under its title. */
export function jobHeadline(job: Job): string {
  if (job.stage === 'stuck') return job.error
  if (job.stage === 'idea') return ROUTES[routeOf(job.setup.needs_judgment, job.setup.is_ready)].label
  if (job.stage === 'plan_ready') return 'Read the plan and agree what "done" means.'
  if (job.stage === 'decide' || job.stage === 'accepted') return job.checks.length ? checksSummary(job.checks, job.problems) : ''
  return job.activity
}

// ---- the home list ---------------------------------------------------------------------

export type WorkGroup = 'needs-you' | 'working' | 'idea' | 'done'

export type WorkItem = { key: string; createdAt: number; group: WorkGroup } & (
  | { kind: 'job'; where: 'computer'; job: Job }
  | { kind: 'agent'; where: AgentSummary['where']; agent: AgentSummary }
)

const GROUP_OF_STAGE: Record<JobStage, WorkGroup> = {
  idea: 'idea',
  planning: 'working',
  plan_ready: 'needs-you',
  building: 'working',
  checking: 'working',
  decide: 'needs-you',
  accepted: 'done',
  stuck: 'needs-you',
}

/** Everything in the factory: what needs you first, then newest first. */
export function workItems(jobs: Job[], agents: AgentSummary[]): WorkItem[] {
  const items: WorkItem[] = [
    ...jobs.map((job): WorkItem => ({
      kind: 'job',
      key: `job:${job.id}`,
      where: 'computer',
      createdAt: job.created_at * 1000,
      group: GROUP_OF_STAGE[job.stage],
      job,
    })),
    ...agents.map((agent): WorkItem => ({
      kind: 'agent',
      key: agent.key,
      where: agent.where,
      createdAt: agent.createdAt,
      group: agent.status === 'running' || agent.status === 'queued' ? 'working' : 'done',
      agent,
    })),
  ]
  const needsYou = (item: WorkItem) => Number(item.group === 'needs-you')
  return items.sort((a, b) => needsYou(b) - needsYou(a) || b.createdAt - a.createdAt)
}

// ---- the two checkpoints for an idea ------------------------------------------------------

export type Route = 'unsorted' | 'build' | 'later' | 'script' | 'backlog'

export const ROUTES: Record<Route, { label: string; help: string }> = {
  unsorted: { label: 'Not sorted yet', help: 'Answer both questions to see where this idea belongs.' },
  build: { label: 'Build it', help: 'It needs judgment and you can say when it is done. Send it down the line.' },
  later: { label: 'Later', help: 'A good job for an agent, but something is missing. Sort that out first.' },
  script: { label: 'Make it a script', help: 'The steps never change, so have an agent write a script once instead of running an agent every time.' },
  backlog: { label: 'Backlog', help: 'Not a job for an agent yet, and not ready. Look at it again another day.' },
}

export function routeOf(needsJudgment: boolean | null, isReady: boolean | null): Route {
  if (needsJudgment === null || isReady === null) return 'unsorted'
  if (needsJudgment) return isReady ? 'build' : 'later'
  return isReady ? 'script' : 'backlog'
}

// ---- the "done when" list ------------------------------------------------------------------

/** One item per line; list markers people type or paste are dropped. */
export function parseCriteria(text: string): string[] {
  return text
    .split('\n')
    .map((line) => line.replace(/^\s*(?:[-*•]|\d+[.)])\s+/, '').trim())
    .filter((line) => line !== '')
}

/** For an agent that runs on its own: the list travels in the prompt, and the agent checks itself. */
export function promptWithCriteria(prompt: string, criteria: string[]): string {
  if (criteria.length === 0) return prompt
  const list = criteria.map((item, index) => `${index + 1}. ${item}`).join('\n')
  return `${prompt}\n\nDone when:\n${list}\n\nVerify each item before you finish, and end with one line per item saying whether it is met and what proves it.`
}

// ---- how each ready agent is doing ------------------------------------------------------------

export interface Score {
  version: number
  /** Jobs you accepted or sent back at least once. */
  judged: number
  /** Accepted without ever being sent back. */
  firstTime: number
}

/** Newest version first. */
export function scoresFor(preset: string, jobs: Job[]): Score[] {
  const scores = new Map<number, Score>()
  for (const job of jobs) {
    const sentBack = job.send_backs.length > 0
    if (job.setup.preset !== preset || !(job.stage === 'accepted' || sentBack)) continue
    const score = scores.get(job.agent_version) ?? { version: job.agent_version, judged: 0, firstTime: 0 }
    score.judged += 1
    if (!sentBack) score.firstTime += 1
    scores.set(job.agent_version, score)
  }
  return [...scores.values()].sort((a, b) => b.version - a.version)
}

export interface Miss {
  jobId: string
  title: string
  version: number
  note: string
}

export function missesFor(preset: string, jobs: Job[]): Miss[] {
  return jobs
    .filter((job) => job.setup.preset === preset)
    .flatMap((job) => job.send_backs.map((note) => ({ jobId: job.id, title: job.title, version: job.agent_version, note })))
}

export function addRule(rules: string, rule: string): string {
  const line = `- ${rule.replace(/\s+/g, ' ').trim()}`
  return rules.trim() ? `${rules.trim()}\n${line}` : line
}
