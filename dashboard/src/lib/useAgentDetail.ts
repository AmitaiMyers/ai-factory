import { computed, onBeforeUnmount, ref, shallowRef } from 'vue'
import { cachedFeed, rememberFeed } from './agentsStore'
import { agentIdFromRunTitle, cloudSummary, github, type CloudFeed, type WorkflowRun } from './githubApi'
import { ApiError, errorMessage } from './http'
import { runner, runnerHeaders, toSummary, type RunnerAgent } from './runnerApi'
import { settings } from './settings'
import { readEventStream } from './sse'
import type { AgentSummary, FeedEvent, Where } from './types'

export type Connection = 'connecting' | 'live' | 'reconnecting' | 'polling' | 'ended'

const RECONNECT_MS = 2000
const CLOUD_FEED_POLL_MS = 4000
const CLOUD_RUN_POLL_MS = 8000

/** Loads one agent and keeps its feed live until the view closes. */
export function useAgentDetail(where: Where, id: string) {
  const agent = shallowRef<AgentSummary | null>(null)
  const events = ref<FeedEvent[]>([])
  const error = ref('')
  const connection = ref<Connection>('connecting')
  const dropped = ref(0)
  let closed = false
  const cleanups: Array<() => void> = []

  // ---- computer: initial load, then a live stream that resumes where it left off --------

  function appendEvent(event: FeedEvent): void {
    const last = events.value[events.value.length - 1]
    if (last === undefined || event.seq > last.seq) events.value.push(event)
  }

  async function streamComputer(): Promise<void> {
    while (!closed) {
      const controller = new AbortController()
      cleanups.push(() => controller.abort())
      const after = events.value.length ? events.value[events.value.length - 1].seq + 1 : 0
      connection.value = connection.value === 'connecting' ? 'connecting' : 'reconnecting'
      const stream = await readEventStream(runner.streamUrl(id, after), runnerHeaders(), controller.signal, (name, data) => {
        connection.value = 'live'
        error.value = ''
        if (name === 'agent-event') appendEvent(JSON.parse(data) as FeedEvent)
        if (name === 'agent') agent.value = toSummary(JSON.parse(data) as RunnerAgent)
      }).catch((failure: unknown) => {
        if (!closed) error.value = errorMessage(failure)
        return failure
      })
      if (closed) return
      if (stream instanceof ApiError && (stream.status === 401 || stream.status === 404)) {
        connection.value = 'ended'
        return
      }
      connection.value = 'reconnecting'
      await new Promise((resolve) => window.setTimeout(resolve, RECONNECT_MS))
    }
  }

  async function loadComputer(): Promise<void> {
    const detail = await runner.get(id).catch((failure: unknown) => {
      error.value = errorMessage(failure)
      return null
    })
    if (detail !== null) {
      agent.value = detail.agent
      events.value = detail.events
    }
    void streamComputer()
  }

  // ---- cloud: poll the run and its feed comment --------------------------------------

  let run: WorkflowRun | undefined
  let feed: CloudFeed | undefined = cachedFeed(id)

  function updateCloudSummary(): void {
    const pending = settings.pendingCloud.find((item) => item.id === id)
    agent.value = cloudSummary(id, run, feed, pending)
    if (feed !== undefined) {
      events.value = feed.events
      dropped.value = feed.dropped
    }
    connection.value = agent.value.status === 'running' || agent.value.status === 'queued' ? 'polling' : 'ended'
  }

  async function pollRun(): Promise<void> {
    const runs = await github.runs()
    run = runs.find((item) => agentIdFromRunTitle(item.display_title) === id) ?? run
  }

  async function pollFeed(): Promise<void> {
    if (feed !== undefined) {
      feed = (await github.feed(feed.commentId)) ?? feed
    } else if (run !== undefined) {
      feed = (await github.findFeed(id, new Date(run.created_at))) ?? undefined
    }
    if (feed !== undefined) rememberFeed(feed)
  }

  function isActive(): boolean {
    return agent.value === null || agent.value.status === 'running' || agent.value.status === 'queued'
  }

  async function cloudTick(withRun: boolean): Promise<void> {
    if (closed) return
    await (withRun ? pollRun() : Promise.resolve())
      .then(pollFeed)
      .then(() => {
        error.value = ''
        updateCloudSummary()
      })
      .catch((failure: unknown) => {
        error.value = errorMessage(failure)
      })
  }

  async function loadCloud(): Promise<void> {
    await cloudTick(true)
    const feedTimer = window.setInterval(() => {
      if (isActive()) void cloudTick(false)
    }, CLOUD_FEED_POLL_MS)
    const runTimer = window.setInterval(() => {
      if (isActive()) void cloudTick(true)
    }, CLOUD_RUN_POLL_MS)
    cleanups.push(() => window.clearInterval(feedTimer), () => window.clearInterval(runTimer))
  }

  // ---- actions -------------------------------------------------------------------------

  async function stop(): Promise<void> {
    if (where === 'computer') {
      agent.value = await runner.stop(id)
      return
    }
    if (run === undefined) throw new Error('GitHub has not started this run yet, so it cannot be stopped yet.')
    await github.cancel(run.id)
    await cloudTick(true)
  }

  async function sendFollowUp(prompt: string): Promise<void> {
    agent.value = await runner.send(id, prompt)
  }

  async function remove(): Promise<void> {
    await runner.remove(id)
  }

  const isLive = computed(() => agent.value !== null && agent.value.status === 'running')

  void (where === 'computer' ? loadComputer() : loadCloud())

  onBeforeUnmount(() => {
    closed = true
    cleanups.forEach((cleanup) => cleanup())
  })

  return { agent, events, error, connection, dropped, isLive, stop, sendFollowUp, remove }
}
