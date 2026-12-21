<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import AgentCard from '../components/AgentCard.vue'
import AppIcon from '../components/AppIcon.vue'
import NewAgentSheet from '../components/NewAgentSheet.vue'
import { agentsState, allAgents, startPolling } from '../lib/agentsStore'
import { hasCloud, hasComputer } from '../lib/settings'
import type { AgentSummary } from '../lib/types'

type Filter = 'all' | 'running' | 'computer' | 'cloud'

const filter = ref<Filter>('all')
const creating = ref(false)
const now = ref(Date.now())

const filters: Array<{ value: Filter; label: string; match: (agent: AgentSummary) => boolean }> = [
  { value: 'all', label: 'All', match: () => true },
  { value: 'running', label: 'Running', match: (agent) => agent.status === 'running' || agent.status === 'queued' },
  { value: 'computer', label: 'Computer', match: (agent) => agent.where === 'computer' },
  { value: 'cloud', label: 'Cloud', match: (agent) => agent.where === 'cloud' },
]

const counts = computed(() =>
  Object.fromEntries(filters.map((option) => [option.value, allAgents.value.filter(option.match).length])),
)
const visible = computed(() => allAgents.value.filter(filters.find((option) => option.value === filter.value)!.match))
const connectedAny = computed(() => hasComputer.value || hasCloud.value)
const loaded = computed(() => agentsState.computerLoaded && agentsState.cloudLoaded)

let stopPolling = () => {}
let clock = 0
onMounted(() => {
  stopPolling = startPolling()
  clock = window.setInterval(() => (now.value = Date.now()), 5000)
})
onBeforeUnmount(() => {
  stopPolling()
  window.clearInterval(clock)
})
</script>

<template>
  <header class="topbar">
    <div class="brand">
      <span class="logo" aria-hidden="true"><AppIcon name="spark" :size="18" /></span>
      <h1>AI Factory</h1>
    </div>
    <RouterLink class="btn btn-ghost btn-icon" :to="{ name: 'settings' }" aria-label="Settings">
      <AppIcon name="settings" />
    </RouterLink>
  </header>

  <main class="page">
    <section v-if="!connectedAny" class="onboarding" aria-labelledby="welcome">
      <h2 id="welcome" class="display">Your agents, from anywhere.</h2>
      <p class="lead">Connect at least one place for agents to run. You can add the other any time.</p>
      <RouterLink class="card connect" :to="{ name: 'settings', hash: '#computer' }">
        <AppIcon name="computer" :size="24" />
        <span>
          <strong>Connect your computer</strong>
          <span class="sub">Run <code>python3 runner/start.py</code> and scan the QR code it shows.</span>
        </span>
        <AppIcon name="chevron-right" />
      </RouterLink>
      <RouterLink class="card connect" :to="{ name: 'settings', hash: '#cloud' }">
        <AppIcon name="cloud" :size="24" />
        <span>
          <strong>Connect the cloud</strong>
          <span class="sub">Paste a GitHub token so agents can run on GitHub Actions.</span>
        </span>
        <AppIcon name="chevron-right" />
      </RouterLink>
    </section>

    <template v-else>
      <div v-if="agentsState.computerError" class="banner" role="status">
        <AppIcon name="computer" :size="16" />
        <span>{{ agentsState.computerError }}</span>
      </div>
      <div v-if="agentsState.cloudError" class="banner" role="status">
        <AppIcon name="cloud" :size="16" />
        <span>{{ agentsState.cloudError }}</span>
      </div>

      <nav class="filters" aria-label="Filter agents">
        <button
          v-for="option in filters"
          :key="option.value"
          type="button"
          class="filter"
          :aria-pressed="filter === option.value"
          @click="filter = option.value"
        >
          {{ option.label }}<span class="count">{{ counts[option.value] }}</span>
        </button>
      </nav>

      <div v-if="!loaded && allAgents.length === 0" class="list" aria-busy="true">
        <div v-for="n in 3" :key="n" class="skeleton" style="height: 112px" />
      </div>

      <p v-else-if="visible.length === 0" class="empty">
        {{ filter === 'all' ? 'No agents yet. Start your first one with the button below.' : 'Nothing here right now.' }}
      </p>

      <TransitionGroup v-else name="list" tag="div" class="list">
        <AgentCard v-for="agent in visible" :key="agent.key" :agent="agent" :now="now" />
      </TransitionGroup>
    </template>
  </main>

  <button v-if="connectedAny" type="button" class="fab btn btn-primary" @click="creating = true">
    <AppIcon name="plus" :size="22" /> New agent
  </button>

  <NewAgentSheet v-if="creating" @close="creating = false" />
</template>

<style scoped>
.topbar {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: calc(var(--s2) + var(--safe-top)) calc(var(--s4) + var(--safe-right)) var(--s2) calc(var(--s4) + var(--safe-left));
  background: color-mix(in srgb, var(--bg) 85%, transparent);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}

.brand {
  display: flex;
  align-items: center;
  gap: var(--s2);
}

.logo {
  display: inline-grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 9px;
  background: var(--primary);
  color: var(--on-primary);
}

.page {
  width: 100%;
  max-width: var(--content-width);
  margin: 0 auto;
  padding: var(--s2) calc(var(--s4) + var(--safe-right)) calc(110px + var(--safe-bottom)) calc(var(--s4) + var(--safe-left));
  display: grid;
  gap: var(--s4);
}

.onboarding {
  display: grid;
  gap: var(--s3);
  padding-top: var(--s5);
}

.display {
  font-size: var(--text-display);
  line-height: 34px;
}

.lead {
  color: var(--text-2);
  margin-bottom: var(--s2);
}

.connect {
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: center;
  gap: var(--s3);
  color: inherit;
  text-decoration: none;
  transition: transform var(--fast) var(--ease);
}

.connect:active {
  transform: scale(0.985);
}

.connect strong {
  display: block;
}

.sub {
  display: block;
  font-size: var(--text-small);
  color: var(--text-2);
}

.banner {
  display: flex;
  align-items: flex-start;
  gap: var(--s2);
  padding: var(--s3);
  border-radius: var(--radius-sm);
  background: color-mix(in srgb, var(--warning) 12%, var(--surface));
  border: 1px solid color-mix(in srgb, var(--warning) 35%, var(--border));
  font-size: var(--text-small);
}

.banner svg {
  flex: none;
  margin-top: 2px;
  color: var(--warning);
}

.filters {
  display: flex;
  gap: var(--s2);
  overflow-x: auto;
}

.filter {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 36px;
  padding: 0 var(--s3);
  border: 1px solid var(--border);
  border-radius: 999px;
  background: transparent;
  font-size: var(--text-small);
  color: var(--text-2);
  cursor: pointer;
  transition: background var(--normal), color var(--normal), border-color var(--normal);
}

.filter[aria-pressed='true'] {
  background: var(--text);
  border-color: var(--text);
  color: var(--bg);
}

.count {
  font-size: var(--text-caption);
  opacity: 0.7;
}

.list {
  display: grid;
  gap: var(--s3);
}

.list-enter-active,
.list-leave-active {
  transition: opacity var(--normal) var(--ease), transform var(--normal) var(--ease);
}

.list-enter-from,
.list-leave-to {
  opacity: 0;
  transform: translateY(6px);
}

.empty {
  padding: var(--s6) var(--s4);
  text-align: center;
  color: var(--text-2);
}

.fab {
  position: fixed;
  right: calc(var(--s4) + var(--safe-right));
  bottom: calc(var(--s4) + var(--safe-bottom));
  min-height: 56px;
  padding: 0 var(--s5) 0 var(--s4);
  border-radius: var(--radius-lg);
  font-size: var(--text-body);
  box-shadow: 0 8px 24px color-mix(in srgb, var(--primary) 35%, transparent);
  z-index: 20;
}
</style>
