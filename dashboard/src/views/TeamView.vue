<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import AppIcon from '../components/AppIcon.vue'
import PageBar from '../components/PageBar.vue'
import UpdateRunner from '../components/UpdateRunner.vue'
import { agentsState, refreshComputer } from '../lib/agentsStore'
import { errorMessage } from '../lib/http'
import { addRule, missesFor, scoresFor, type Score } from '../lib/jobs'
import { PRESETS } from '../lib/presets'
import { runnerJobs } from '../lib/runnerApi'
import { showToast } from '../lib/toast'
import type { Playbook } from '../lib/types'

const agents = PRESETS.filter((preset) => preset.id !== '')
const playbook = ref<Playbook>({})
/** What is typed in each rules box, by ready agent id. */
const drafts = reactive<Record<string, string>>(Object.fromEntries(agents.map((agent) => [agent.id, ''])))
const loaded = ref(false)
const saving = ref('')
const error = ref('')

const savedRules = (id: string) => playbook.value[id]?.rules ?? ''
const latestVersion = (id: string) => playbook.value[id]?.versions.length ?? 0

function scoreText(score: Score): string {
  return `${score.firstTime} of ${score.judged} right the first time`
}

async function load(): Promise<void> {
  await refreshComputer()
  if (agentsState.runnerOutdated) return
  await runnerJobs
    .playbook()
    .then((entries) => {
      playbook.value = entries
      for (const agent of agents) drafts[agent.id] = savedRules(agent.id)
      loaded.value = true
    })
    .catch((failure: unknown) => {
      error.value = errorMessage(failure)
    })
}

async function save(id: string): Promise<void> {
  saving.value = id
  await runnerJobs
    .setRules(id, drafts[id])
    .then((entry) => {
      playbook.value = { ...playbook.value, [id]: entry }
      drafts[id] = entry.rules
      showToast('Saved. The next run uses these rules.', 'success')
    })
    .catch((failure: unknown) => showToast(errorMessage(failure), 'error'))
  saving.value = ''
}

onMounted(load)
</script>

<template>
  <PageBar title="Your agents" />

  <main class="page">
    <p class="lead">
      When you send work back, turn the reason into a house rule. Each change makes a new version, so you can see whether it
      helped. Rules apply to agents on your computer.
    </p>

    <UpdateRunner v-if="agentsState.runnerOutdated" />
    <div v-else-if="error" class="banner tone-danger" role="alert">
      <AppIcon name="alert" :size="16" /><span>{{ error }}</span>
    </div>
    <template v-else-if="!loaded">
      <div v-for="n in 4" :key="n" class="skeleton" style="height: 76px" />
    </template>

    <template v-else>
      <details v-for="agent in agents" :key="agent.id" class="card agent">
        <summary>
          <span class="icon"><AppIcon :name="agent.icon" :size="20" /></span>
          <span class="who">
            <strong>{{ agent.name }}</strong>
            <span class="sub">
              <template v-if="latestVersion(agent.id)">Version {{ latestVersion(agent.id) }} · </template>
              <template v-if="agent.line === 'never'">Answers questions, so there is nothing to score</template>
              <template v-else-if="scoresFor(agent.id, agentsState.jobs).length">
                {{ scoreText(scoresFor(agent.id, agentsState.jobs)[0]) }}
              </template>
              <template v-else>No finished jobs yet</template>
            </span>
          </span>
          <AppIcon class="chevron" name="chevron-down" :size="18" />
        </summary>

        <div class="body">
          <section v-if="scoresFor(agent.id, agentsState.jobs).length">
            <h3>Score by version</h3>
            <ul class="scores">
              <li v-for="score in scoresFor(agent.id, agentsState.jobs)" :key="score.version">
                <span class="version">v{{ score.version }}</span>
                <span class="track" aria-hidden="true">
                  <span :style="{ width: `${(100 * score.firstTime) / score.judged}%` }" />
                </span>
                <span class="sub">{{ scoreText(score) }}</span>
              </li>
            </ul>
          </section>

          <section v-if="missesFor(agent.id, agentsState.jobs).length">
            <h3>Why you sent work back</h3>
            <ul class="misses">
              <li v-for="(miss, index) in missesFor(agent.id, agentsState.jobs)" :key="index">
                <span>
                  {{ miss.note }}
                  <RouterLink class="sub" :to="{ name: 'job', params: { id: miss.jobId } }">{{ miss.title }}, v{{ miss.version }}</RouterLink>
                </span>
                <button type="button" class="btn" @click="drafts[agent.id] = addRule(drafts[agent.id], miss.note)">Add as rule</button>
              </li>
            </ul>
          </section>

          <label class="field">
            <span class="field-label">House rules</span>
            <textarea
              v-model="drafts[agent.id]"
              class="input"
              rows="4"
              maxlength="10000"
              placeholder="One per line, like:&#10;- Run the whole test suite, not only the new test"
            />
            <span class="field-help">Look for the reason behind several misses, not only the last one.</span>
          </label>
          <button
            type="button"
            class="btn btn-primary"
            :disabled="saving !== '' || drafts[agent.id].trim() === savedRules(agent.id)"
            @click="save(agent.id)"
          >
            <span v-if="saving === agent.id" class="spinner" aria-hidden="true" />
            Save rules
          </button>
        </div>
      </details>
    </template>
  </main>
</template>

<style scoped>
.lead,
.sub {
  font-size: var(--text-small);
  color: var(--text-2);
}

.agent {
  padding: 0;
}

summary {
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: center;
  gap: var(--s3);
  padding: var(--s4);
  border-radius: var(--radius-md);
  cursor: pointer;
  list-style: none;
}

summary::-webkit-details-marker {
  display: none;
}

.icon {
  color: var(--primary);
  line-height: 0;
}

.who strong,
.who .sub {
  display: block;
}

.chevron {
  color: var(--text-2);
  transition: transform var(--normal) var(--ease);
}

.agent[open] .chevron {
  transform: rotate(180deg);
}

.body {
  display: grid;
  gap: var(--s4);
  padding: 0 var(--s4) var(--s4);
}

h3 {
  margin: 0 0 var(--s2);
  font-size: var(--text-small);
  font-weight: 500;
}

ul {
  display: grid;
  gap: var(--s3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.scores li {
  display: grid;
  grid-template-columns: 28px 1fr auto;
  align-items: center;
  gap: var(--s2);
}

.version {
  font-size: var(--text-small);
  font-weight: 650;
}

.track {
  height: 6px;
  border-radius: 3px;
  background: var(--surface-3);
  overflow: hidden;
}

.track span {
  display: block;
  height: 100%;
  background: var(--success);
}

.misses li {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--s3);
  font-size: var(--text-small);
  overflow-wrap: anywhere;
}

.misses .sub {
  display: block;
}

.misses .btn {
  flex: none;
}
</style>
