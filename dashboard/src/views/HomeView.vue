<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import AgentCard from '../components/AgentCard.vue'
import AppIcon from '../components/AppIcon.vue'
import JobCard from '../components/JobCard.vue'
import NewAgentSheet from '../components/NewAgentSheet.vue'
import UpdateRunner from '../components/UpdateRunner.vue'
import { agentsState, soloAgents, startPolling } from '../lib/agentsStore'
import { workItems, type WorkItem } from '../lib/jobs'
import { hasCloud, hasComputer } from '../lib/settings'

type Filter = 'all' | WorkItem['group'] | WorkItem['where']

interface FilterOption {
  value: Filter
  label: string
  empty: string
  match: (item: WorkItem) => boolean
}

const filter = ref<Filter>('all')
const creating = ref(false)
const now = ref(Date.now())

const GROUP_FILTERS: FilterOption[] = [
  { value: 'all', label: 'All', empty: 'Nothing here yet. Start your first job with the button below.', match: () => true },
  { value: 'needs-you', label: 'Needs you', empty: 'Nothing is waiting for you.', match: (item) => item.group === 'needs-you' },
  { value: 'working', label: 'Working', empty: 'No agent is working right now.', match: (item) => item.group === 'working' },
  { value: 'idea', label: 'Ideas', empty: 'No ideas saved. Tap New work, then Save as idea.', match: (item) => item.group === 'idea' },
  { value: 'done', label: 'Done', empty: 'Nothing finished yet.', match: (item) => item.group === 'done' },
]
const PLACE_FILTERS: FilterOption[] = [
  { value: 'computer', label: 'Computer', empty: 'Nothing on your computer.', match: (item) => item.where === 'computer' },
  { value: 'cloud', label: 'Cloud', empty: 'Nothing in the cloud.', match: (item) => item.where === 'cloud' },
]

const connectedAny = computed(() => hasComputer.value || hasCloud.value)
const loaded = computed(() => agentsState.computerLoaded && agentsState.cloudLoaded)
const items = computed(() => workItems(agentsState.jobs, soloAgents.value))
const filters = computed(() =>
  [...GROUP_FILTERS, ...(hasComputer.value && hasCloud.value ? PLACE_FILTERS : [])].map((option) => ({
    ...option,
    count: items.value.filter(option.match).length,
  })),
)
const active = computed(() => filters.value.find((option) => option.value === filter.value)!)
const visible = computed(() => items.value.filter(active.value.match))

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
    <nav class="places" aria-label="Pages">
      <RouterLink v-if="hasComputer" class="btn btn-ghost btn-icon" :to="{ name: 'team' }" aria-label="Your agents: scores and house rules">
        <AppIcon name="users" />
      </RouterLink>
      <RouterLink class="btn btn-ghost btn-icon" :to="{ name: 'settings' }" aria-label="Settings">
        <AppIcon name="settings" />
      </RouterLink>
    </nav>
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
      <div v-if="agentsState.computerError" class="banner tone-warning" role="status">
        <AppIcon name="computer" :size="16" />
        <span>{{ agentsState.computerError }}</span>
      </div>
      <div v-if="agentsState.cloudError" class="banner tone-warning" role="status">
        <AppIcon name="cloud" :size="16" />
        <span>{{ agentsState.cloudError }}</span>
      </div>

      <UpdateRunner v-if="agentsState.runnerOutdated" />

      <nav class="filters" aria-label="Filter">
        <button
          v-for="option in filters"
          :key="option.value"
          type="button"
          class="filter"
          :aria-pressed="filter === option.value"
          @click="filter = option.value"
        >
          {{ option.label }}<span class="count">{{ option.count }}</span>
        </button>
      </nav>

      <div v-if="!loaded && items.length === 0" class="list" aria-busy="true">
        <div v-for="n in 3" :key="n" class="skeleton" style="height: 112px" />
      </div>

      <p v-else-if="visible.length === 0" class="empty">
        {{ active.empty }}
      </p>

      <TransitionGroup v-else name="list" tag="div" class="list">
        <template v-for="item in visible" :key="item.key">
          <JobCard v-if="item.kind === 'job'" :job="item.job" :now="now" />
          <AgentCard v-else :agent="item.agent" :now="now" />
        </template>
      </TransitionGroup>
    </template>
  </main>

  <button v-if="connectedAny" type="button" class="fab btn btn-primary" @click="creating = true">
    <AppIcon name="plus" :size="22" /> New work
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

.places {
  display: flex;
}

.filters {
  display: flex;
  gap: var(--s2);
  /* Scrolls edge to edge, so a cut-off chip shows there is more. */
  margin: 0 calc(var(--s4) * -1);
  padding: 0 var(--s4);
  overflow-x: auto;
  scrollbar-width: none;
}

.filter {
  display: inline-flex;
  align-items: center;
  flex: none;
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
