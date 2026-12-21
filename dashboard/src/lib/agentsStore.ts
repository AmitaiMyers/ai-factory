import { computed, reactive } from 'vue'
import { cloudSummary, github, agentIdFromRunTitle, type CloudFeed } from './githubApi'
import { errorMessage } from './http'
import { runner } from './runnerApi'
import { hasCloud, hasComputer, settings } from './settings'
import type { AgentSummary } from './types'

const COMPUTER_POLL_MS = 4000
const CLOUD_POLL_MS = 8000
const RECENT_FEED_WINDOW_MS = 3 * 60_000
const PENDING_TTL_MS = 15 * 60_000

interface State {
  computer: AgentSummary[]
  cloud: AgentSummary[]
  computerError: string
  cloudError: string
  computerLoaded: boolean
  cloudLoaded: boolean
}

export const agentsState = reactive<State>({
  computer: [],
  cloud: [],
  computerError: '',
  cloudError: '',
  computerLoaded: false,
  cloudLoaded: false,
})

/** Latest feed we've seen per cloud agent id; feeds stop updating once an agent ends. */
const feedCache = new Map<string, CloudFeed>()

export const allAgents = computed(() =>
  [...agentsState.computer, ...agentsState.cloud].sort((a, b) => b.createdAt - a.createdAt),
)

export async function refreshComputer(): Promise<void> {
  if (!hasComputer.value) {
    agentsState.computer = []
    agentsState.computerLoaded = true
    return
  }
  await runner
    .list()
    .then((agents) => {
      agentsState.computer = agents
      agentsState.computerError = ''
    })
    .catch((error: unknown) => {
      agentsState.computerError = errorMessage(error)
    })
  agentsState.computerLoaded = true
}

export async function refreshCloud(): Promise<void> {
  if (!hasCloud.value) {
    agentsState.cloud = []
    agentsState.cloudLoaded = true
    return
  }
  await Promise.all([github.runs(), github.feedsSince(new Date(Date.now() - RECENT_FEED_WINDOW_MS))])
    .then(([runs, feeds]) => {
      for (const feed of feeds) feedCache.set(feed.id, feed)
      const runsById = new Map(
        runs.flatMap((run) => {
          const id = agentIdFromRunTitle(run.display_title)
          return id === null ? [] : [[id, run] as const]
        }),
      )
      const now = Date.now()
      settings.pendingCloud = settings.pendingCloud.filter(
        (pending) => !runsById.has(pending.id) && now - pending.createdAt < PENDING_TTL_MS,
      )
      const pendingById = new Map(settings.pendingCloud.map((pending) => [pending.id, pending]))
      const ids = new Set([...runsById.keys(), ...pendingById.keys()])
      agentsState.cloud = [...ids].map((id) =>
        cloudSummary(id, runsById.get(id), feedCache.get(id), pendingById.get(id)),
      )
      agentsState.cloudError = ''
    })
    .catch((error: unknown) => {
      agentsState.cloudError = errorMessage(error)
    })
  agentsState.cloudLoaded = true
}

export function rememberFeed(feed: CloudFeed): void {
  feedCache.set(feed.id, feed)
}

export function cachedFeed(id: string): CloudFeed | undefined {
  return feedCache.get(id)
}

export function refreshAll(): Promise<void> {
  return Promise.all([refreshComputer(), refreshCloud()]).then(() => undefined)
}

/** Polls both places while the page is visible. Returns a function that stops polling. */
export function startPolling(): () => void {
  const tick = (refresh: () => Promise<void>) => () => {
    if (document.visibilityState === 'visible') void refresh()
  }
  const computerTimer = window.setInterval(tick(refreshComputer), COMPUTER_POLL_MS)
  const cloudTimer = window.setInterval(tick(refreshCloud), CLOUD_POLL_MS)
  const onVisible = () => {
    if (document.visibilityState === 'visible') void refreshAll()
  }
  document.addEventListener('visibilitychange', onVisible)
  void refreshAll()
  return () => {
    window.clearInterval(computerTimer)
    window.clearInterval(cloudTimer)
    document.removeEventListener('visibilitychange', onVisible)
  }
}
