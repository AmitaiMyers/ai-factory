import { requestJson } from './http'
import { settings } from './settings'
import {
  FEED_MARKER,
  parseFeedComment,
  titleFrom,
  type CloudFeed,
  type IssueComment,
  type StartCloudAgent,
  type WorkflowRun,
} from './cloudFeed'

export * from './cloudFeed'

const WORKFLOW = 'agent.yml'
const API = 'https://api.github.com'

const OFFLINE = "Can't reach GitHub. Check your internet connection."

function explain(status: number, detail: string): string {
  if (status === 401) return 'GitHub rejected the token. Make a new one and paste it in Settings.'
  if (status === 403) return `GitHub refused: ${detail || 'the token is missing a permission'}. See the setup guide for the permissions it needs.`
  if (status === 404) return 'GitHub can\'t find the repository or its agent workflow with this token. Check the repo name and the token\'s repository access.'
  if (status === 422) return `GitHub didn't accept the request: ${detail}`
  return detail || `GitHub answered with an error (HTTP ${status}).`
}

function gh<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = {
    Authorization: `Bearer ${settings.githubToken}`,
    Accept: 'application/vnd.github+json',
    'X-GitHub-Api-Version': '2022-11-28',
    'Content-Type': 'application/json',
  }
  return requestJson<T>(`${API}${path}`, { ...init, headers }, explain, OFFLINE)
}

function repoPath(path: string): string {
  return `/repos/${settings.githubRepo}${path}`
}

export const github = {
  /** Checks the token can see the repo and its agent workflow. */
  async test(): Promise<string> {
    const repo = await gh<{ full_name: string; private: boolean }>(repoPath(''))
    await gh<{ id: number }>(repoPath(`/actions/workflows/${WORKFLOW}`))
    return repo.full_name
  },

  async dispatch(agentId: string, body: StartCloudAgent): Promise<void> {
    await gh<void>(repoPath(`/actions/workflows/${WORKFLOW}/dispatches`), {
      method: 'POST',
      body: JSON.stringify({
        ref: 'main',
        inputs: {
          agent_id: agentId,
          title: titleFrom(body.prompt),
          prompt: body.prompt,
          repo: body.repo,
          mode: body.mode,
          model: body.model,
          preset: body.preset,
          system_prompt: body.systemPrompt,
          disallowed_tools: body.disallowedTools.join(','),
        },
      }),
    })
  },

  async runs(): Promise<WorkflowRun[]> {
    const page = await gh<{ workflow_runs: WorkflowRun[] }>(
      repoPath(`/actions/workflows/${WORKFLOW}/runs?per_page=30&event=workflow_dispatch`),
    )
    return page.workflow_runs
  },

  /** Feed comments updated since a moment, newest first. Running agents update every few seconds. */
  async feedsSince(since: Date): Promise<CloudFeed[]> {
    const comments = await gh<IssueComment[]>(
      repoPath(`/issues/comments?sort=updated&direction=desc&per_page=30&since=${since.toISOString()}`),
    )
    return comments.map(parseFeedComment).filter((feed): feed is CloudFeed => feed !== null)
  },

  /** Finds one agent's feed comment; it was created when its run started. */
  async findFeed(agentId: string, runStarted: Date): Promise<CloudFeed | null> {
    const since = new Date(runStarted.getTime() - 60_000).toISOString()
    const comments = await gh<IssueComment[]>(
      repoPath(`/issues/comments?sort=created&direction=asc&per_page=100&since=${since}`),
    )
    const match = comments.find((comment) => comment.body.startsWith(`${FEED_MARKER}${agentId} -->`))
    return match === undefined ? null : parseFeedComment(match)
  },

  async feed(commentId: number): Promise<CloudFeed | null> {
    return parseFeedComment(await gh<IssueComment>(repoPath(`/issues/comments/${commentId}`)))
  },

  cancel: (runId: number) => gh<void>(repoPath(`/actions/runs/${runId}/cancel`), { method: 'POST' }),
}
