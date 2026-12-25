<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { runner } from '../lib/runnerApi'
import AppIcon from './AppIcon.vue'

/** Shown while the runner on the computer is older than this dashboard. */
const command = ref('')

onMounted(() => {
  void runner
    .health()
    .then((health) => {
      command.value = `git pull\n${health.platform === 'Windows' ? 'py runner\\start.py' : 'python3 runner/start.py'}`
    })
    .catch(() => {
      command.value = '' // the "can't reach your computer" banner covers this
    })
})
</script>

<template>
  <div v-if="command" class="banner tone-warning" role="status">
    <AppIcon name="refresh" :size="16" />
    <div class="body">
      <p>
        <strong>Update your computer to use the factory line.</strong> In the runner's window press Ctrl+C, then run:
      </p>
      <pre>{{ command }}</pre>
      <p class="after">This device stays paired. Until then, agents run on their own as before.</p>
    </div>
  </div>
</template>

<style scoped>
.body {
  display: grid;
  gap: var(--s2);
  min-width: 0;
}

pre {
  margin: 0;
  padding: var(--s2) var(--s3);
  border-radius: var(--radius-sm);
  background: var(--surface-2);
  overflow-x: auto;
  user-select: all;
}

.after {
  color: var(--text-2);
}
</style>
