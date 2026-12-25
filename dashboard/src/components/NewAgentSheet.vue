<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter, type RouteLocationRaw } from 'vue-router'
import { agentsState, refreshCloud, refreshComputer } from '../lib/agentsStore'
import { github, newAgentId } from '../lib/githubApi'
import { errorMessage } from '../lib/http'
import { parseCriteria, promptWithCriteria } from '../lib/jobs'
import { PRESETS, presetById } from '../lib/presets'
import { runner, runnerJobs } from '../lib/runnerApi'
import { hasCloud, hasComputer, rememberFolder, settings } from '../lib/settings'
import { showToast } from '../lib/toast'
import type { Job, JobSetup, Where } from '../lib/types'
import AppIcon from './AppIcon.vue'
import BottomSheet from './BottomSheet.vue'
import FolderPicker from './FolderPicker.vue'
import SegmentedChoice from './SegmentedChoice.vue'

/** Starts new work, or finishes setting up a saved idea when `job` is given. */
const props = defineProps<{ job?: Job }>()
const emit = defineEmits<{ close: [] }>()
const router = useRouter()
const sheet = ref<InstanceType<typeof BottomSheet> | null>(null)

interface ModeOption {
  value: string
  label: string
  help: string
}

const MODES: Record<Where, ModeOption[]> = {
  computer: [
    { value: 'auto', label: 'Auto', help: 'Claude Code checks each action and blocks risky ones. Anthropic recommends it for unattended runs.' },
    { value: 'acceptEdits', label: 'Edit files', help: 'Reads and edits files in the folder. Other commands, like running tests, are skipped.' },
    { value: 'bypassPermissions', label: 'Full access', help: 'Runs any command on your computer without asking. Use with care.' },
    { value: 'plan', label: 'Plan only', help: 'Reads and plans, changes nothing.' },
  ],
  cloud: [
    { value: 'bypassPermissions', label: 'Full access', help: 'Safe here: it runs on a throwaway GitHub machine.' },
    { value: 'acceptEdits', label: 'Edit files', help: 'Edits files but skips commands that need approval.' },
    { value: 'plan', label: 'Plan only', help: 'Reads and plans, changes nothing.' },
  ],
}

type Way = 'line' | 'solo'
type Action = 'idea' | 'plan' | 'build' | 'solo'

const saved = props.job?.setup
const where = ref<Where>(hasComputer.value ? 'computer' : 'cloud')
const presetId = ref(saved?.preset ?? '')
const preset = computed(() => presetById(presetId.value))
const prompt = ref(saved?.prompt ?? '')
const criteriaText = ref(saved?.criteria.join('\n') ?? '')
const folder = ref(saved?.cwd || (settings.recentFolders[0] ?? ''))
const checkCommand = ref(saved?.check_command || (settings.checkCommands[folder.value] ?? ''))
const autoFixes = ref(saved?.auto_fixes ?? 1)
const repo = ref('')
const mode = ref(saved?.permission_mode ?? MODES[where.value][0].value)
const model = ref(saved?.model ?? '')
const way = ref<Way>(props.job || preset.value.line === 'default' ? 'line' : 'solo')
/** The job this sheet already saved, so trying again after an error never adds it twice. */
const jobId = ref(props.job?.id ?? '')
const busy = ref<Action | ''>('')
const error = ref('')

const lineAvailable = computed(
  () => where.value === 'computer' && !agentsState.runnerOutdated && preset.value.line !== 'never',
)
const onLine = computed(() => lineAvailable.value && way.value === 'line')
const criteria = computed(() => parseCriteria(criteriaText.value))

watch(where, (value) => {
  mode.value = MODES[value][0].value
  error.value = ''
})
watch(preset, (value) => {
  if (!props.job) way.value = value.line === 'default' ? 'line' : 'solo'
})
watch(folder, (value, previous) => {
  const typed = checkCommand.value !== (settings.checkCommands[previous] ?? '')
  if (!typed) checkCommand.value = settings.checkCommands[value] ?? ''
})

const modeOptions = computed(() => MODES[where.value].filter((option) => !(onLine.value && option.value === 'plan')))
const modeHelp = computed(() => MODES[where.value].find((option) => option.value === mode.value)!.help)
const repoValid = computed(() => repo.value.trim() === '' || /^[\w.-]+\/[\w.-]+$/.test(repo.value.trim()))
const hasTask = computed(() => prompt.value.trim() !== '' && busy.value === '')
const canStart = computed(
  () =>
    hasTask.value &&
    (where.value === 'computer' ? hasComputer.value && folder.value !== '' : hasCloud.value && repoValid.value),
)
/** Without a list there is nothing to build towards, so the planner drafts it first. */
const mainAction = computed<Action>(() => (!onLine.value ? 'solo' : criteria.value.length ? 'build' : 'plan'))

const ACTIONS: Record<Action, { label: string; busy: string; done: string }> = {
  idea: { label: 'Save as idea', busy: 'Saving…', done: 'Idea saved' },
  plan: { label: 'Draft a plan', busy: 'Starting…', done: 'The planner is on it' },
  build: { label: 'Start building', busy: 'Starting…', done: 'The builder is on it' },
  solo: { label: 'Start agent', busy: 'Starting…', done: 'Agent started' },
}

async function startOnComputer(): Promise<RouteLocationRaw> {
  const agent = await runner.start({
    prompt: promptWithCriteria(prompt.value, criteria.value),
    cwd: folder.value,
    permission_mode: mode.value,
    model: model.value.trim(),
    preset: preset.value.id,
    append_system_prompt: preset.value.systemPrompt,
    disallowed_tools: preset.value.disallowedTools,
  })
  rememberFolder(folder.value)
  return { name: 'agent', params: { where: 'computer', id: agent.id } }
}

async function startInCloud(): Promise<RouteLocationRaw> {
  const id = newAgentId()
  const task = promptWithCriteria(prompt.value, criteria.value)
  await github.dispatch(id, {
    prompt: task,
    repo: repo.value.trim(),
    mode: mode.value,
    model: model.value.trim(),
    preset: preset.value.id,
    systemPrompt: preset.value.systemPrompt,
    disallowedTools: preset.value.disallowedTools,
  })
  settings.pendingCloud = [
    { id, prompt: task, repo: repo.value.trim(), preset: preset.value.id, createdAt: Date.now() },
    ...settings.pendingCloud,
  ]
  return { name: 'agent', params: { where: 'cloud', id } }
}

function jobSetup(): JobSetup {
  return {
    prompt: prompt.value,
    cwd: folder.value,
    preset: preset.value.id,
    role_prompt: preset.value.systemPrompt,
    disallowed_tools: preset.value.disallowedTools,
    permission_mode: mode.value,
    model: model.value.trim(),
    criteria: criteria.value,
    check_command: checkCommand.value.trim(),
    auto_fixes: autoFixes.value,
    needs_judgment: props.job?.setup.needs_judgment ?? null,
    is_ready: props.job?.setup.is_ready ?? null,
  }
}

async function saveJob(action: 'idea' | 'plan' | 'build'): Promise<RouteLocationRaw> {
  const job = jobId.value ? await runnerJobs.update(jobId.value, jobSetup()) : await runnerJobs.add(jobSetup())
  jobId.value = job.id
  if (action !== 'idea') {
    await runnerJobs.act(job.id, action)
    rememberFolder(folder.value)
    settings.checkCommands[folder.value] = checkCommand.value.trim()
  }
  return { name: 'job', params: { id: job.id } }
}

async function perform(action: Action): Promise<void> {
  if (action === 'idea' ? !hasTask.value : !canStart.value) return
  busy.value = action
  error.value = ''
  const start =
    action !== 'solo' ? () => saveJob(action) : where.value === 'computer' ? startOnComputer : startInCloud
  const target = await start().catch((failure: unknown) => {
    error.value = errorMessage(failure)
    return null
  })
  busy.value = ''
  if (target === null) return
  void (where.value === 'computer' ? refreshComputer() : refreshCloud())
  showToast(ACTIONS[action].done, 'success')
  sheet.value!.close()
  if (action !== 'idea') await router.push(target)
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) void perform(mainAction.value)
}
</script>

<template>
  <BottomSheet ref="sheet" :title="props.job ? 'Set up this idea' : 'New work'" @close="emit('close')">
    <form class="form" @submit.prevent="perform(mainAction)" @keydown="onKeydown">
      <fieldset class="field">
        <legend class="field-label">Agent</legend>
        <div class="presets" role="radiogroup" aria-label="Ready agents">
          <label v-for="option in PRESETS" :key="option.id" class="preset" :class="{ active: presetId === option.id }">
            <input v-model="presetId" type="radio" name="preset" :value="option.id" class="visually-hidden" />
            <AppIcon :name="option.icon" :size="18" />
            <span>{{ option.name }}</span>
          </label>
        </div>
        <span class="field-help">{{ preset.summary }}</span>
      </fieldset>

      <label class="field">
        <span class="field-label">What should it do?</span>
        <textarea v-model="prompt" class="input" rows="4" autofocus :placeholder="preset.placeholder" />
      </label>

      <label v-if="preset.line !== 'never'" class="field">
        <span class="field-label">Done when</span>
        <textarea
          v-model="criteriaText"
          class="input"
          rows="3"
          placeholder="One per line, like:&#10;The login test passes&#10;An empty password shows an error"
        />
        <span class="field-help">
          {{
            onLine
              ? 'The work is checked against this list. Leave it empty and the planner drafts one for you to approve.'
              : 'Optional. The agent checks its own work against this list.'
          }}
        </span>
      </label>

      <fieldset v-if="!props.job" class="field">
        <legend class="field-label">Where should it run?</legend>
        <SegmentedChoice
          v-model="where"
          label="Where should it run?"
          :options="[
            { value: 'computer', label: 'Computer', icon: 'computer', disabled: !hasComputer },
            { value: 'cloud', label: 'Cloud', icon: 'cloud', disabled: !hasCloud },
          ]"
        />
        <span v-if="!hasComputer || !hasCloud" class="field-help">
          {{ !hasComputer ? 'Connect your computer' : 'Connect the cloud' }} in Settings to use both.
        </span>
      </fieldset>

      <fieldset v-if="lineAvailable && !props.job" class="field">
        <legend class="field-label">How should it run?</legend>
        <SegmentedChoice
          v-model="way"
          label="How should it run?"
          :options="[
            { value: 'line', label: 'Factory line', icon: 'list' },
            { value: 'solo', label: 'One agent', icon: 'bot' },
          ]"
        />
        <span class="field-help">
          {{
            onLine
              ? 'Plan, build, a separate check against your list, then your call. It runs Claude two or three times or more.'
              : 'One agent works until it stops. Nobody checks it afterwards.'
          }}
        </span>
      </fieldset>

      <div v-if="where === 'computer'" class="field">
        <span class="field-label">Folder to work in</span>
        <FolderPicker v-model="folder" />
      </div>

      <label v-else class="field">
        <span class="field-label">Repository (optional)</span>
        <input
          v-model="repo"
          class="input mono"
          autocapitalize="off"
          autocomplete="off"
          spellcheck="false"
          placeholder="owner/name"
          :aria-invalid="!repoValid"
        />
        <span v-if="!repoValid" class="field-error">Write it as owner/name, like AmitaiMyers/YMT.</span>
        <span v-else class="field-help">Empty starts in a blank folder. Other private repos need the AGENT_GH_TOKEN secret.</span>
      </label>

      <details class="advanced">
        <summary><AppIcon name="chevron-down" :size="16" /> Options</summary>
        <div class="advanced-body">
          <template v-if="onLine">
            <label class="field">
              <span class="field-label">Check command</span>
              <input
                v-model="checkCommand"
                class="input mono"
                autocapitalize="off"
                autocomplete="off"
                spellcheck="false"
                placeholder="npm test"
              />
              <span class="field-help">
                Runs on your computer before the checker and uses no Claude. If it fails, the work goes straight back.
              </span>
            </label>
            <label class="field">
              <span class="field-label">Automatic fixes</span>
              <select v-model.number="autoFixes" class="input">
                <option :value="0">None, ask me first</option>
                <option :value="1">Once, then ask me</option>
                <option :value="2">Twice, then ask me</option>
                <option :value="3">Three times, then ask me</option>
              </select>
              <span class="field-help">How often a failed check goes back to the builder before it's your call.</span>
            </label>
          </template>
          <label class="field">
            <span class="field-label">Permissions</span>
            <select v-model="mode" class="input">
              <option v-for="option in modeOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
            </select>
            <span class="field-help">{{ modeHelp }}</span>
          </label>
          <label class="field">
            <span class="field-label">Model</span>
            <input v-model="model" class="input" autocapitalize="off" spellcheck="false" placeholder="Default (or opus, sonnet…)" />
          </label>
        </div>
      </details>

      <p v-if="error" class="field-error" role="alert">{{ error }}</p>

      <div class="finish">
        <button type="submit" class="btn btn-primary start" :disabled="!canStart">
          <span v-if="busy === mainAction" class="spinner" aria-hidden="true" />
          <AppIcon v-else name="send" :size="18" />
          {{ busy === mainAction ? ACTIONS[mainAction].busy : ACTIONS[mainAction].label }}
        </button>
        <div v-if="onLine" class="others">
          <button v-if="mainAction === 'build'" type="button" class="btn" :disabled="!canStart" @click="perform('plan')">
            {{ ACTIONS.plan.label }}
          </button>
          <button type="button" class="btn" :disabled="!hasTask" @click="perform('idea')">{{ ACTIONS.idea.label }}</button>
        </div>
      </div>
    </form>
  </BottomSheet>
</template>

<style scoped>
.form {
  display: grid;
  gap: var(--s4);
  overflow-y: auto;
}

fieldset {
  border: 0;
  margin: 0;
  padding: 0;
  min-width: 0;
}

legend {
  padding: 0;
  margin-bottom: var(--s2);
}

.advanced summary {
  display: inline-flex;
  align-items: center;
  gap: var(--s1);
  min-height: var(--tap);
  font-size: var(--text-small);
  color: var(--text-2);
  cursor: pointer;
  list-style: none;
}

.advanced summary::-webkit-details-marker {
  display: none;
}

.advanced[open] summary svg {
  transform: rotate(180deg);
}

.advanced-body {
  display: grid;
  gap: var(--s4);
}

.presets {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(108px, 1fr));
  gap: var(--s2);
}

.preset {
  display: grid;
  justify-items: start;
  align-content: start;
  gap: 6px;
  min-height: 64px;
  padding: var(--s2) var(--s3);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface-2);
  font-size: var(--text-small);
  font-weight: 500;
  cursor: pointer;
  transition: border-color var(--normal), background var(--normal), transform var(--fast) var(--ease);
}

.preset svg {
  color: var(--text-2);
}

.preset:active {
  transform: scale(0.97);
}

.preset.active {
  border-color: var(--primary);
  background: color-mix(in srgb, var(--primary) 10%, var(--surface-2));
}

.preset.active svg {
  color: var(--primary);
}

.preset:has(input:focus-visible) {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
}

.finish {
  display: grid;
  gap: var(--s2);
}

.start {
  min-height: 52px;
  font-size: var(--text-body);
}

.others {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: 1fr;
  gap: var(--s2);
}
</style>
