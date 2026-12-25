<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import CheckList from '../components/CheckList.vue'
import LineSteps from '../components/LineSteps.vue'
import NewAgentSheet from '../components/NewAgentSheet.vue'
import PageBar from '../components/PageBar.vue'
import SegmentedChoice from '../components/SegmentedChoice.vue'
import TonePill from '../components/TonePill.vue'
import { refreshComputer } from '../lib/agentsStore'
import { baseName, relativeTime } from '../lib/format'
import { errorMessage } from '../lib/http'
import { checkFailed, checksSummary, parseCriteria, ROUTES, routeOf, STAGE_LOOKS } from '../lib/jobs'
import { agentName } from '../lib/presets'
import { runnerJobs, type JobAction } from '../lib/runnerApi'
import { showToast } from '../lib/toast'
import type { Job, JobSetup } from '../lib/types'
import { useJob } from '../lib/useJob'

const props = defineProps<{ id: string }>()
const router = useRouter()
const { job, error } = useJob(props.id)

const busy = ref('')
const settingUp = ref(false)
const sendingBack = ref(false)
const note = ref('')
/** The done-when list while you edit it, before the build fixes it. */
const criteriaText = ref('')
const checkCommand = ref('')

const isWorking = computed(() => job.value !== null && job.value.agent_id !== '')
const canAccept = computed(
  () => job.value?.stage === 'decide' || (job.value?.stage === 'stuck' && job.value.stuck_stage === 'checking'),
)
/** The filled button is the sensible choice: send clear failures back, accept the rest. */
const suggestsAccept = computed(() => job.value?.stage === 'decide' && !checkFailed(job.value))
const route = computed(() => ROUTES[routeOf(job.value!.setup.needs_judgment, job.value!.setup.is_ready)])
const runs = computed(() =>
  job.value === null
    ? []
    : [
        { label: 'Planner', id: job.value.planner_id },
        { label: 'Builder', id: job.value.builder_id },
        { label: 'Checker', id: job.value.checker_id },
      ].filter((run) => run.id !== ''),
)

watch(
  () => job.value?.stage,
  (stage) => {
    if (stage !== 'plan_ready') return
    criteriaText.value = job.value!.setup.criteria.join('\n')
    checkCommand.value = job.value!.setup.check_command
  },
)

/** Runs one change on the job; says what went wrong if it fails. */
async function perform(kind: string, change: () => Promise<Job>, done: string): Promise<void> {
  busy.value = kind
  await change()
    .then((latest) => {
      job.value = latest
      if (done) showToast(done, 'success')
    })
    .catch((failure: unknown) => showToast(errorMessage(failure), 'error'))
  busy.value = ''
}

const act = (action: JobAction, done = '') => perform(action, () => runnerJobs.act(props.id, action), done)

const saveSetup = (changes: Partial<JobSetup>) =>
  perform('save', () => runnerJobs.update(props.id, { ...job.value!.setup, ...changes }), '')

function approvePlan(): Promise<void> {
  const setup = { ...job.value!.setup, criteria: parseCriteria(criteriaText.value), check_command: checkCommand.value.trim() }
  return perform('build', () => runnerJobs.update(props.id, setup).then(() => runnerJobs.act(props.id, 'build')), 'The builder is on it')
}

async function sendBack(): Promise<void> {
  await perform('send-back', () => runnerJobs.sendBack(props.id, note.value.trim()), 'Sent back to the builder')
  if (job.value!.stage !== 'building') return
  note.value = ''
  sendingBack.value = false
}

async function remove(): Promise<void> {
  if (!window.confirm('Remove this job and its agents’ history from your computer? Files they changed stay.')) return
  busy.value = 'remove'
  const failure = await runnerJobs.remove(props.id).then(() => '', errorMessage)
  busy.value = ''
  if (failure) {
    showToast(failure, 'error')
    return
  }
  void refreshComputer()
  await router.replace({ name: 'home' })
}

const YES_NO = [
  { value: true, label: 'Yes' },
  { value: false, label: 'No' },
]
</script>

<template>
  <PageBar :title="job?.title ?? 'Job'">
    <TonePill v-if="job" v-bind="STAGE_LOOKS[job.stage]" />
  </PageBar>

  <main class="page">
    <div v-if="error" class="banner tone-danger" role="alert">
      <AppIcon name="alert" :size="16" /><span>{{ error }}</span>
    </div>
    <template v-if="job === null">
      <template v-if="!error">
        <div v-for="n in 3" :key="n" class="skeleton" :style="{ height: `${50 + n * 20}px` }" />
      </template>
    </template>

    <template v-else>
      <LineSteps v-if="job.stage !== 'idea'" :job="job" />

      <section v-if="job.stage === 'idea'" class="card block" aria-labelledby="sort-title">
        <h2 id="sort-title">Is it worth an agent?</h2>
        <div class="question">
          <span>Does it need judgment, or are the steps the same every time?</span>
          <SegmentedChoice
            label="Does it need judgment?"
            :model-value="job.setup.needs_judgment"
            :options="[{ value: true, label: 'Judgment' }, { value: false, label: 'Same steps' }]"
            @update:model-value="saveSetup({ needs_judgment: $event })"
          />
        </div>
        <div class="question">
          <span>Is it ready: could you say when it's done, and is the folder there?</span>
          <SegmentedChoice
            label="Is it ready?"
            :model-value="job.setup.is_ready"
            :options="YES_NO"
            @update:model-value="saveSetup({ is_ready: $event })"
          />
        </div>
        <p class="route" role="status"><strong>{{ route.label }}.</strong> {{ route.help }}</p>
      </section>

      <section v-else-if="STAGE_LOOKS[job.stage].tone === 'live'" class="card working" role="status">
        <span class="activity">{{ job.activity || 'Getting started…' }}</span>
        <RouterLink v-if="isWorking" class="watch" :to="{ name: 'agent', params: { where: 'computer', id: job.agent_id } }">
          Watch live <AppIcon name="chevron-right" :size="14" />
        </RouterLink>
      </section>

      <div v-else-if="job.stage === 'stuck'" class="banner tone-danger" role="status">
        <AppIcon name="alert" :size="16" /><span>{{ job.error }}</span>
      </div>

      <section v-if="job.stage === 'plan_ready'" class="card block" aria-labelledby="bar-title">
        <h2 id="bar-title">Agree what done means</h2>
        <p class="sub">The build is checked against this list. It's fixed once you start.</p>
        <label class="field">
          <span class="field-label">Done when, one per line</span>
          <textarea v-model="criteriaText" class="input bar-text" rows="5" />
        </label>
        <label class="field">
          <span class="field-label">Check command (optional)</span>
          <input v-model="checkCommand" class="input mono" autocapitalize="off" autocomplete="off" spellcheck="false" placeholder="npm test" />
          <span class="field-help">The planner may suggest one. It runs on your computer as written, so read it first.</span>
        </label>
      </section>

      <section v-else-if="job.checks.length || job.setup.criteria.length" class="card block" aria-labelledby="bar-title">
        <h2 id="bar-title">
          Done when<span v-if="job.checks.length" class="sub"> · {{ checksSummary(job.checks, job.problems) }}</span>
        </h2>
        <CheckList :criteria="job.setup.criteria" :checks="job.checks" :problems="job.problems" />
      </section>

      <section v-if="job.plan" class="card block" aria-labelledby="plan-title">
        <h2 id="plan-title">Plan</h2>
        <p class="text">{{ job.plan }}</p>
      </section>

      <section class="card block" aria-labelledby="task-title">
        <h2 id="task-title">Task</h2>
        <p class="text">{{ job.setup.prompt }}</p>
        <p class="sub facts">
          <span v-if="job.setup.preset">{{ agentName(job.setup.preset) }}<template v-if="job.agent_version"> v{{ job.agent_version }}</template></span>
          <span v-if="job.setup.cwd" :title="job.setup.cwd">{{ baseName(job.setup.cwd) }}</span>
          <span v-if="job.setup.check_command && job.stage !== 'plan_ready'" class="mono">{{ job.setup.check_command }}</span>
        </p>
      </section>

      <section v-if="job.stage !== 'idea'" class="card block" aria-labelledby="history-title">
        <h2 id="history-title">What happened</h2>
        <ol class="history">
          <li v-for="(entry, index) in job.history" :key="index">
            <span>{{ entry.text }}<span v-if="entry.detail" class="sub"> · {{ entry.detail }}</span></span>
            <span class="sub when">{{ relativeTime(entry.at * 1000) }}</span>
          </li>
        </ol>
        <p v-if="runs.length" class="runs">
          <RouterLink v-for="run in runs" :key="run.id" class="btn" :to="{ name: 'agent', params: { where: 'computer', id: run.id } }">
            {{ run.label }}'s work
          </RouterLink>
        </p>
      </section>

      <button v-if="STAGE_LOOKS[job.stage].tone !== 'live'" type="button" class="btn btn-ghost remove" :disabled="busy !== ''" @click="remove">
        <AppIcon name="trash" :size="16" /> Remove job
      </button>
    </template>
  </main>

  <footer v-if="job && job.stage !== 'accepted'" class="page-footer">
    <template v-if="job.stage === 'idea'">
      <button type="button" class="btn btn-primary wide" @click="settingUp = true">Set it up</button>
    </template>

    <template v-else-if="STAGE_LOOKS[job.stage].tone === 'live'">
      <p class="sub">You can close this. It carries on by itself.</p>
      <button type="button" class="btn btn-danger" :disabled="busy !== ''" @click="act('stop')">
        <span v-if="busy === 'stop'" class="spinner" aria-hidden="true" /><AppIcon v-else name="stop" :size="16" /> Stop
      </button>
    </template>

    <template v-else-if="job.stage === 'plan_ready'">
      <button type="button" class="btn" :disabled="busy !== ''" @click="act('plan', 'The planner is on it')">Plan again</button>
      <button type="button" class="btn btn-primary wide" :disabled="busy !== '' || !parseCriteria(criteriaText).length" @click="approvePlan">
        <span v-if="busy === 'build'" class="spinner" aria-hidden="true" /><AppIcon v-else name="check" :size="18" /> Approve and build
      </button>
    </template>

    <form v-else-if="sendingBack" class="send-back" @submit.prevent="sendBack">
      <label class="field">
        <span class="field-label">What's wrong?</span>
        <textarea v-model="note" class="input" rows="3" autofocus placeholder="The builder gets this word for word" />
      </label>
      <div class="buttons">
        <button type="button" class="btn" @click="sendingBack = false">Cancel</button>
        <button type="submit" class="btn btn-primary wide" :disabled="!note.trim() || busy !== ''">
          <span v-if="busy === 'send-back'" class="spinner" aria-hidden="true" /> Send back
        </button>
      </div>
    </form>

    <template v-else>
      <button v-if="job.stage === 'stuck'" type="button" class="btn btn-primary wide" :disabled="busy !== ''" @click="act('retry', 'Picking it up again')">
        <span v-if="busy === 'retry'" class="spinner" aria-hidden="true" /><AppIcon v-else name="refresh" :size="16" /> Try again
      </button>
      <button v-else type="button" class="btn wide" :class="{ 'btn-primary': !suggestsAccept }" :disabled="busy !== ''" @click="sendingBack = true">Send back</button>
      <button v-if="canAccept" type="button" class="btn wide" :class="{ 'btn-primary': suggestsAccept }" :disabled="busy !== ''" @click="act('accept', 'Accepted')">
        <span v-if="busy === 'accept'" class="spinner" aria-hidden="true" /><AppIcon v-else name="check" :size="18" />
        {{ job.stage === 'decide' ? 'Accept' : 'Accept unchecked' }}
      </button>
    </template>
  </footer>

  <NewAgentSheet v-if="settingUp && job" :job="job" @close="settingUp = false" />
</template>

<style scoped>
.block {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--s3);
}

.sub {
  font-size: var(--text-small);
  font-weight: 400;
  color: var(--text-2);
}

.text {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: var(--text-small);
}

.question {
  display: grid;
  gap: var(--s2);
  font-size: var(--text-small);
}

.route {
  padding: var(--s3);
  border-radius: var(--radius-sm);
  background: var(--surface-2);
  font-size: var(--text-small);
}

.working {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--s3);
  border-color: color-mix(in srgb, var(--live) 40%, var(--border));
}

.activity {
  min-width: 0;
  font-size: var(--text-small);
  overflow-wrap: anywhere;
}

.watch {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  flex: none;
  min-height: var(--tap);
  font-size: var(--text-small);
}

.bar-text {
  field-sizing: content;
}

.facts,
.runs {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s2) var(--s4);
}

.runs {
  gap: var(--s2);
}

.history {
  display: grid;
  gap: var(--s2);
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: var(--text-small);
}

.history li {
  display: flex;
  justify-content: space-between;
  gap: var(--s3);
  overflow-wrap: anywhere;
}

.when {
  flex: none;
}

.remove {
  justify-self: start;
  color: var(--danger);
}

.wide {
  flex: 1;
}

.send-back {
  display: grid;
  gap: var(--s3);
  width: 100%;
}

.buttons {
  display: flex;
  gap: var(--s3);
}
</style>
