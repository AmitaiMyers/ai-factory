<script setup lang="ts">
import { ref } from 'vue'
import AppIcon from '../components/AppIcon.vue'
import { github } from '../lib/githubApi'
import { errorMessage } from '../lib/http'
import { runner } from '../lib/runnerApi'
import { normalizeUrl, settings } from '../lib/settings'

type Check = { state: 'idle' | 'testing' | 'ok' | 'error'; text: string }

const SETUP_GUIDE = 'https://github.com/AmitaiMyers/ai-factory/blob/main/docs/SETUP.md'

const computerCheck = ref<Check>({ state: 'idle', text: '' })
const cloudCheck = ref<Check>({ state: 'idle', text: '' })
const showRunnerToken = ref(false)
const showGithubToken = ref(false)

async function test(check: typeof computerCheck, probe: () => Promise<string>): Promise<void> {
  check.value = { state: 'testing', text: '' }
  check.value = await probe()
    .then((text): Check => ({ state: 'ok', text }))
    .catch((failure: unknown): Check => ({ state: 'error', text: errorMessage(failure) }))
}

function testComputer(): Promise<void> {
  settings.runnerUrl = normalizeUrl(settings.runnerUrl)
  return test(computerCheck, async () => {
    const health = await runner.health()
    return `Connected to ${health.hostname} (${health.claude_version}). Agents can work under ${health.root}.`
  })
}

function testCloud(): Promise<void> {
  settings.githubRepo = settings.githubRepo.trim()
  return test(cloudCheck, async () => `Connected to ${await github.test()}. Cloud agents are ready.`)
}

function forgetComputer(): void {
  settings.runnerToken = ''
  computerCheck.value = { state: 'idle', text: '' }
}

function forgetCloud(): void {
  settings.githubToken = ''
  cloudCheck.value = { state: 'idle', text: '' }
}
</script>

<template>
  <header class="topbar">
    <RouterLink class="btn btn-ghost btn-icon" :to="{ name: 'home' }" aria-label="Back to agents">
      <AppIcon name="back" />
    </RouterLink>
    <h1>Settings</h1>
  </header>

  <main class="page">
    <section id="computer" class="card section" aria-labelledby="computer-title">
      <div class="section-head">
        <AppIcon name="computer" :size="22" />
        <h2 id="computer-title">Your computer</h2>
      </div>
      <p class="help">
        In the ai-factory folder on your computer, run <code>py runner\start.py</code> on Windows or
        <code>python3 runner/start.py</code> on Mac and Linux. To use this computer, open the
        <strong>On this computer</strong> link it prints. For your phone, scan the QR code. Either one fills in both
        fields for you.
      </p>
      <label class="field">
        <span class="field-label">Runner address</span>
        <input
          v-model="settings.runnerUrl"
          class="input mono"
          inputmode="url"
          autocapitalize="off"
          spellcheck="false"
          placeholder="https://your-computer.tailnet.ts.net"
        />
      </label>
      <label class="field">
        <span class="field-label">Runner token</span>
        <span class="secret">
          <input
            v-model="settings.runnerToken"
            class="input mono"
            :type="showRunnerToken ? 'text' : 'password'"
            autocapitalize="off"
            autocomplete="off"
            spellcheck="false"
          />
          <button type="button" class="btn btn-ghost" @click="showRunnerToken = !showRunnerToken">
            {{ showRunnerToken ? 'Hide' : 'Show' }}
          </button>
        </span>
      </label>
      <div class="actions">
        <button
          type="button"
          class="btn btn-primary"
          :disabled="!settings.runnerUrl || !settings.runnerToken || computerCheck.state === 'testing'"
          @click="testComputer"
        >
          <span v-if="computerCheck.state === 'testing'" class="spinner" aria-hidden="true" />
          Test connection
        </button>
        <button v-if="settings.runnerToken" type="button" class="btn btn-ghost" @click="forgetComputer">Forget</button>
      </div>
      <p v-if="computerCheck.text" class="result" :class="computerCheck.state" role="status">
        <AppIcon :name="computerCheck.state === 'ok' ? 'check' : 'alert'" :size="16" />
        {{ computerCheck.text }}
      </p>
    </section>

    <section id="cloud" class="card section" aria-labelledby="cloud-title">
      <div class="section-head">
        <AppIcon name="cloud" :size="22" />
        <h2 id="cloud-title">Cloud (GitHub Actions)</h2>
      </div>
      <p class="help">
        Cloud agents run in your private <code>ai-factory-agents</code> repo, so their work stays private. Paste a
        fine-grained GitHub token that can only see that repo, with <strong>Actions: read and write</strong> and
        <strong>Issues: read</strong>. It stays on this device.
      </p>
      <label class="field">
        <span class="field-label">Repository</span>
        <input v-model="settings.githubRepo" class="input mono" autocapitalize="off" spellcheck="false" placeholder="owner/name" />
      </label>
      <label class="field">
        <span class="field-label">GitHub token</span>
        <span class="secret">
          <input
            v-model="settings.githubToken"
            class="input mono"
            :type="showGithubToken ? 'text' : 'password'"
            autocapitalize="off"
            autocomplete="off"
            spellcheck="false"
            placeholder="github_pat_…"
          />
          <button type="button" class="btn btn-ghost" @click="showGithubToken = !showGithubToken">
            {{ showGithubToken ? 'Hide' : 'Show' }}
          </button>
        </span>
      </label>
      <div class="actions">
        <button
          type="button"
          class="btn btn-primary"
          :disabled="!settings.githubRepo || !settings.githubToken || cloudCheck.state === 'testing'"
          @click="testCloud"
        >
          <span v-if="cloudCheck.state === 'testing'" class="spinner" aria-hidden="true" />
          Test connection
        </button>
        <button v-if="settings.githubToken" type="button" class="btn btn-ghost" @click="forgetCloud">Forget</button>
      </div>
      <p v-if="cloudCheck.text" class="result" :class="cloudCheck.state" role="status">
        <AppIcon :name="cloudCheck.state === 'ok' ? 'check' : 'alert'" :size="16" />
        {{ cloudCheck.text }}
      </p>
    </section>

    <p class="footnote">
      Step-by-step help: <a :href="SETUP_GUIDE" target="_blank" rel="noopener">setup guide</a>.
    </p>
  </main>
</template>

<style scoped>
.topbar {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  gap: var(--s2);
  padding: calc(var(--s2) + var(--safe-top)) var(--s4) var(--s2) calc(var(--s2) + var(--safe-left));
  background: color-mix(in srgb, var(--bg) 85%, transparent);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}

.page {
  width: 100%;
  max-width: var(--content-width);
  margin: 0 auto;
  padding: var(--s2) calc(var(--s4) + var(--safe-right)) calc(var(--s6) + var(--safe-bottom)) calc(var(--s4) + var(--safe-left));
  display: grid;
  gap: var(--s4);
}

.section {
  display: grid;
  gap: var(--s4);
  scroll-margin-top: 72px;
}

.section-head {
  display: flex;
  align-items: center;
  gap: var(--s2);
}

.help,
.footnote {
  font-size: var(--text-small);
  color: var(--text-2);
}

.secret {
  display: flex;
  gap: var(--s2);
}

.actions {
  display: flex;
  gap: var(--s2);
}

.result {
  display: flex;
  align-items: flex-start;
  gap: var(--s2);
  font-size: var(--text-small);
}

.result svg {
  flex: none;
  margin-top: 2px;
}

.result.ok {
  color: var(--success);
}

.result.error {
  color: var(--danger);
}
</style>
