<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import AgentTimeline from '../components/AgentTimeline.vue'
import AppIcon from '../components/AppIcon.vue'
import StatusPill from '../components/StatusPill.vue'
import { refreshComputer } from '../lib/agentsStore'
import { baseName, relativeTime } from '../lib/format'
import { presetById } from '../lib/presets'
import { errorMessage } from '../lib/http'
import { showToast } from '../lib/toast'
import type { Where } from '../lib/types'
import { useAgentDetail } from '../lib/useAgentDetail'

const props = defineProps<{ where: Where; id: string }>()
const router = useRouter()
const { agent, events, error, connection, dropped, isLive, stop, sendFollowUp, remove } = useAgentDetail(
  props.where,
  props.id,
)

const followUp = ref('')
const busy = ref<'' | 'stop' | 'send' | 'remove'>('')

const isActive = computed(() => agent.value !== null && ['running', 'queued'].includes(agent.value.status))
const locationLabel = computed(() => {
  if (agent.value === null) return ''
  if (props.where === 'computer') return agent.value.location
  return agent.value.location || 'Empty workspace'
})
const connectionLabel = computed(
  () =>
    ({
      connecting: 'Connecting…',
      live: 'Live',
      reconnecting: 'Reconnecting…',
      polling: 'Updates every few seconds',
      ended: '',
    })[connection.value],
)

async function run(kind: 'stop' | 'send' | 'remove', action: () => Promise<void>, done: string): Promise<boolean> {
  busy.value = kind
  const ok = await action()
    .then(() => true)
    .catch((failure: unknown) => {
      showToast(errorMessage(failure), 'error')
      return false
    })
  busy.value = ''
  if (ok && done) showToast(done, 'success')
  return ok
}

function onStop(): void {
  void run('stop', stop, props.where === 'cloud' ? 'Asked GitHub to cancel the run' : 'Agent stopped')
}

async function onSend(): Promise<void> {
  const text = followUp.value.trim()
  if (!text) return
  const ok = await run('send', () => sendFollowUp(text), '')
  if (ok) followUp.value = ''
}

async function onRemove(): Promise<void> {
  if (!window.confirm('Remove this agent and its history from your computer?')) return
  const ok = await run('remove', remove, 'Agent removed')
  if (ok) {
    void refreshComputer()
    await router.replace({ name: 'home' })
  }
}

function onFollowUpKey(event: KeyboardEvent): void {
  if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) void onSend()
}

function back(): void {
  if (window.history.state?.back) router.back()
  else void router.push({ name: 'home' })
}
</script>

<template>
  <header class="topbar">
    <button type="button" class="btn btn-ghost btn-icon" aria-label="Back to agents" @click="back">
      <AppIcon name="back" />
    </button>
    <h1 class="title">{{ agent?.title ?? 'Agent' }}</h1>
    <StatusPill v-if="agent" :status="agent.status" />
  </header>

  <main class="page">
    <section v-if="agent" class="meta" aria-label="Details">
      <span class="meta-item">
        <AppIcon :name="props.where === 'computer' ? 'computer' : 'cloud'" :size="15" />
        <span class="mono" :title="locationLabel">{{ props.where === 'computer' ? baseName(locationLabel) : locationLabel }}</span>
      </span>
      <span class="meta-item">Started {{ relativeTime(agent.createdAt) }}</span>
      <span v-if="agent.preset" class="meta-item">{{ presetById(agent.preset).name }}</span>
      <span v-if="agent.turns" class="meta-item">{{ agent.turns }} turns</span>
      <span v-if="connectionLabel" class="meta-item connection" :class="connection">
        <span class="conn-dot" aria-hidden="true" />{{ connectionLabel }}
      </span>
      <a v-if="agent.runUrl" class="meta-item" :href="agent.runUrl" target="_blank" rel="noopener">
        GitHub run <AppIcon name="external" :size="13" />
      </a>
      <button
        v-if="props.where === 'computer' && !isActive"
        type="button"
        class="meta-item linkish danger"
        :disabled="busy !== ''"
        @click="onRemove"
      >
        <AppIcon name="trash" :size="14" /> Remove
      </button>
    </section>

    <div v-if="error" class="banner" role="alert">
      <AppIcon name="alert" :size="16" /><span>{{ error }}</span>
    </div>
    <div v-else-if="agent?.error && agent.status === 'failed'" class="banner" role="status">
      <AppIcon name="alert" :size="16" /><span>{{ agent.error }}</span>
    </div>

    <div v-if="agent === null && !error" class="loading">
      <div v-for="n in 4" :key="n" class="skeleton" :style="{ height: `${40 + n * 10}px` }" />
    </div>

    <AgentTimeline v-else :events="events" :running="isLive" :dropped="dropped" />
  </main>

  <footer v-if="agent" class="composer">
    <template v-if="isActive">
      <p class="hint">{{ agent.status === 'queued' ? 'Waiting for GitHub to start the run…' : 'The agent is working.' }}</p>
      <button type="button" class="btn btn-danger" :disabled="busy !== ''" @click="onStop">
        <span v-if="busy === 'stop'" class="spinner" aria-hidden="true" />
        <AppIcon v-else name="stop" :size="16" />
        Stop
      </button>
    </template>

    <form v-else-if="agent.canFollowUp" class="follow-up" @submit.prevent="onSend">
      <label class="visually-hidden" for="follow-up">Message for the agent</label>
      <textarea
        id="follow-up"
        v-model="followUp"
        class="input"
        rows="1"
        placeholder="Tell it what to do next…"
        @keydown="onFollowUpKey"
      />
      <button type="submit" class="btn btn-primary btn-icon" :disabled="!followUp.trim() || busy !== ''" aria-label="Send">
        <span v-if="busy === 'send'" class="spinner" aria-hidden="true" />
        <AppIcon v-else name="send" :size="18" />
      </button>
    </form>

    <p v-else class="hint">
      {{ props.where === 'cloud' ? 'Cloud agents run once. Start a new agent to continue the work.' : 'This agent can’t take more messages.' }}
    </p>
  </footer>
</template>

<style scoped>
.topbar {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  gap: var(--s2);
  padding: calc(var(--s2) + var(--safe-top)) calc(var(--s4) + var(--safe-right)) var(--s2) calc(var(--s2) + var(--safe-left));
  background: color-mix(in srgb, var(--bg) 85%, transparent);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--border);
}

.title {
  flex: 1;
  min-width: 0;
  font-size: var(--text-body);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.page {
  width: 100%;
  max-width: var(--content-width);
  margin: 0 auto;
  padding: var(--s3) calc(var(--s4) + var(--safe-right)) calc(120px + var(--safe-bottom)) calc(var(--s4) + var(--safe-left));
  display: grid;
  gap: var(--s4);
}

.meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s2) var(--s4);
  font-size: var(--text-caption);
  color: var(--text-2);
}

.meta-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--text-2);
  text-decoration: none;
}

a.meta-item {
  color: var(--primary);
}

.linkish {
  border: 0;
  padding: 0;
  background: none;
  font-size: inherit;
  cursor: pointer;
}

.linkish.danger {
  color: var(--danger);
}

.conn-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--text-2);
}

.connection.live .conn-dot,
.connection.polling .conn-dot {
  background: var(--live);
}

.connection.reconnecting .conn-dot {
  background: var(--warning);
}

.banner {
  display: flex;
  align-items: flex-start;
  gap: var(--s2);
  padding: var(--s3);
  border-radius: var(--radius-sm);
  background: color-mix(in srgb, var(--danger) 10%, var(--surface));
  border: 1px solid color-mix(in srgb, var(--danger) 35%, var(--border));
  font-size: var(--text-small);
}

.banner svg {
  flex: none;
  margin-top: 2px;
  color: var(--danger);
}

.loading {
  display: grid;
  gap: var(--s3);
}

.composer {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--s3);
  max-width: var(--content-width);
  margin: 0 auto;
  padding: var(--s3) calc(var(--s4) + var(--safe-right)) calc(var(--s3) + var(--safe-bottom)) calc(var(--s4) + var(--safe-left));
  background: color-mix(in srgb, var(--bg) 90%, transparent);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-top: 1px solid var(--border);
}

.hint {
  font-size: var(--text-small);
  color: var(--text-2);
}

.follow-up {
  display: flex;
  align-items: flex-end;
  gap: var(--s2);
  width: 100%;
}

.follow-up textarea {
  flex: 1;
  max-height: 160px;
  field-sizing: content;
}
</style>
