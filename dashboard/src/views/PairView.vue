<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import { errorMessage } from '../lib/http'
import { runner } from '../lib/runnerApi'
import { normalizeUrl, settings } from '../lib/settings'

/** Opened from the QR code the runner prints: saves the runner address and token, then checks them. */
const route = useRoute()
const router = useRouter()
const state = ref<'checking' | 'ok' | 'error'>('checking')
const message = ref('')

onMounted(async () => {
  const runnerParam = route.query.runner
  const tokenParam = route.query.token
  if (typeof runnerParam !== 'string' || typeof tokenParam !== 'string') {
    state.value = 'error'
    message.value = 'This pairing link is incomplete. Scan the QR code from the runner again.'
    return
  }
  settings.runnerUrl = normalizeUrl(runnerParam)
  settings.runnerToken = tokenParam
  // Take the token out of the address bar and history.
  await router.replace({ name: 'pair' })
  await runner
    .health()
    .then((health) => {
      state.value = 'ok'
      message.value = `This device is paired with ${health.hostname}.`
    })
    .catch((failure: unknown) => {
      state.value = 'error'
      message.value = `Saved, but the check failed: ${errorMessage(failure)}`
    })
})
</script>

<template>
  <main class="pair">
    <div class="badge" :class="state">
      <span v-if="state === 'checking'" class="spinner" aria-hidden="true" />
      <AppIcon v-else :name="state === 'ok' ? 'check' : 'alert'" :size="28" />
    </div>
    <h1>{{ state === 'checking' ? 'Pairing with your computer…' : state === 'ok' ? 'Paired' : 'Not paired yet' }}</h1>
    <p role="status">{{ message }}</p>
    <RouterLink v-if="state === 'ok'" class="btn btn-primary" :to="{ name: 'home' }">Go to my agents</RouterLink>
    <RouterLink v-else-if="state === 'error'" class="btn" :to="{ name: 'settings', hash: '#computer' }">Open settings</RouterLink>
  </main>
</template>

<style scoped>
.pair {
  min-height: 100dvh;
  display: grid;
  place-content: center;
  justify-items: center;
  gap: var(--s4);
  padding: var(--s5);
  text-align: center;
}

.badge {
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  border-radius: 50%;
  background: var(--surface-2);
}

.badge.ok {
  background: color-mix(in srgb, var(--success) 18%, transparent);
  color: var(--success);
}

.badge.error {
  background: color-mix(in srgb, var(--danger) 18%, transparent);
  color: var(--danger);
}

p {
  max-width: 36ch;
  color: var(--text-2);
}

.btn {
  text-decoration: none;
  min-width: 200px;
}
</style>
