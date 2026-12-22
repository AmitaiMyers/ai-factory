<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { refreshCloud, refreshComputer } from '../lib/agentsStore'
import { github, newAgentId } from '../lib/githubApi'
import { errorMessage } from '../lib/http'
import { PRESETS, presetById } from '../lib/presets'
import { runner } from '../lib/runnerApi'
import { hasCloud, hasComputer, rememberFolder, settings } from '../lib/settings'
import { showToast } from '../lib/toast'
import type { Where } from '../lib/types'
import AppIcon from './AppIcon.vue'
import BottomSheet from './BottomSheet.vue'
import FolderPicker from './FolderPicker.vue'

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

const where = ref<Where>(hasComputer.value ? 'computer' : 'cloud')
const presetId = ref('')
const preset = computed(() => presetById(presetId.value))
const prompt = ref('')
const folder = ref(settings.recentFolders[0] ?? '')
const repo = ref('')
const mode = ref(MODES[where.value][0].value)
const model = ref('')
const starting = ref(false)
const error = ref('')

watch(where, (value) => {
  mode.value = MODES[value][0].value
  error.value = ''
})

const modeHelp = computed(() => MODES[where.value].find((option) => option.value === mode.value)!.help)
const repoValid = computed(() => repo.value.trim() === '' || /^[\w.-]+\/[\w.-]+$/.test(repo.value.trim()))
const canStart = computed(
  () =>
    prompt.value.trim() !== '' &&
    !starting.value &&
    (where.value === 'computer' ? hasComputer.value && folder.value !== '' : hasCloud.value && repoValid.value),
)

async function startComputer(): Promise<{ where: Where; id: string }> {
  const agent = await runner.start({
    prompt: prompt.value,
    cwd: folder.value,
    permission_mode: mode.value,
    model: model.value.trim(),
    preset: preset.value.id,
    append_system_prompt: preset.value.systemPrompt,
    disallowed_tools: preset.value.disallowedTools,
  })
  rememberFolder(folder.value)
  void refreshComputer()
  return { where: 'computer', id: agent.id }
}

async function startCloud(): Promise<{ where: Where; id: string }> {
  const id = newAgentId()
  await github.dispatch(id, {
    prompt: prompt.value,
    repo: repo.value.trim(),
    mode: mode.value,
    model: model.value.trim(),
    preset: preset.value.id,
    systemPrompt: preset.value.systemPrompt,
    disallowedTools: preset.value.disallowedTools,
  })
  settings.pendingCloud = [
    { id, prompt: prompt.value, repo: repo.value.trim(), preset: preset.value.id, createdAt: Date.now() },
    ...settings.pendingCloud,
  ]
  void refreshCloud()
  return { where: 'cloud', id }
}

async function start(): Promise<void> {
  if (!canStart.value) return
  starting.value = true
  error.value = ''
  const started = await (where.value === 'computer' ? startComputer() : startCloud()).catch((failure: unknown) => {
    error.value = errorMessage(failure)
    return null
  })
  starting.value = false
  if (started === null) return
  showToast(where.value === 'computer' ? 'Agent started on your computer' : 'Cloud agent queued on GitHub', 'success')
  sheet.value!.close()
  await router.push({ name: 'agent', params: started })
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) void start()
}
</script>

<template>
  <BottomSheet ref="sheet" title="New agent" @close="emit('close')">
    <form class="form" @submit.prevent="start" @keydown="onKeydown">
      <fieldset class="field">
        <legend class="field-label">Agent</legend>
        <div class="presets" role="radiogroup" aria-label="Ready agents">
          <label v-for="option in PRESETS" :key="option.id" class="preset" :class="{ active: presetId === option.id }">
            <input v-model="presetId" type="radio" :value="option.id" class="visually-hidden" />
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

      <fieldset class="field">
        <legend class="field-label">Where should it run?</legend>
        <div class="segmented" role="radiogroup">
          <label :class="{ active: where === 'computer', disabled: !hasComputer }">
            <input v-model="where" type="radio" value="computer" :disabled="!hasComputer" class="visually-hidden" />
            <AppIcon name="computer" :size="18" /> Computer
          </label>
          <label :class="{ active: where === 'cloud', disabled: !hasCloud }">
            <input v-model="where" type="radio" value="cloud" :disabled="!hasCloud" class="visually-hidden" />
            <AppIcon name="cloud" :size="18" /> Cloud
          </label>
        </div>
        <span v-if="!hasComputer || !hasCloud" class="field-help">
          {{ !hasComputer ? 'Connect your computer' : 'Connect the cloud' }} in Settings to use both.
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
          <label class="field">
            <span class="field-label">Permissions</span>
            <select v-model="mode" class="input">
              <option v-for="option in MODES[where]" :key="option.value" :value="option.value">{{ option.label }}</option>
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

      <button type="submit" class="btn btn-primary start" :disabled="!canStart">
        <span v-if="starting" class="spinner" aria-hidden="true" />
        <AppIcon v-else name="spark" :size="18" />
        {{ starting ? 'Starting…' : 'Start agent' }}
      </button>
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

.segmented {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--s1);
  padding: var(--s1);
  border-radius: var(--radius-sm);
  background: var(--surface-2);
}

.segmented label {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--s2);
  min-height: 40px;
  border-radius: 6px;
  font-size: var(--text-small);
  font-weight: 500;
  color: var(--text-2);
  cursor: pointer;
  transition: background var(--normal) var(--ease), color var(--normal);
}

.segmented label.active {
  background: var(--surface);
  color: var(--text);
  box-shadow: 0 1px 3px rgb(0 0 0 / 0.2);
}

.segmented label.disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.segmented label:has(input:focus-visible) {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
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

.start {
  min-height: 52px;
  font-size: var(--text-body);
}
</style>
