<script setup lang="ts">
import { computed } from 'vue'
import type { AgentStatus } from '../lib/types'
import type { IconName } from '../lib/icons'
import AppIcon from './AppIcon.vue'

const props = defineProps<{ status: AgentStatus }>()

const looks: Record<AgentStatus, { label: string; icon: IconName | null }> = {
  queued: { label: 'Queued', icon: 'clock' },
  running: { label: 'Running', icon: null },
  done: { label: 'Done', icon: 'check' },
  failed: { label: 'Failed', icon: 'alert' },
  stopped: { label: 'Stopped', icon: 'stop' },
}

const look = computed(() => looks[props.status])
</script>

<template>
  <span class="pill" :class="`pill-${props.status}`">
    <span v-if="look.icon === null" class="dot" aria-hidden="true" />
    <AppIcon v-else :name="look.icon" :size="13" />
    {{ look.label }}
  </span>
</template>

<style scoped>
.pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px 2px 7px;
  border-radius: 999px;
  font-size: var(--text-caption);
  font-weight: 600;
  line-height: 18px;
  white-space: nowrap;
  background: color-mix(in srgb, var(--tone) 14%, transparent);
  color: var(--tone);
}

.pill-queued { --tone: var(--warning); }
.pill-running { --tone: var(--live); }
.pill-done { --tone: var(--success); }
.pill-failed { --tone: var(--danger); }
.pill-stopped { --tone: var(--text-2); }

.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
  box-shadow: 0 0 0 0 color-mix(in srgb, var(--live) 60%, transparent);
  animation: pulse 1.6s ease-out infinite;
}

@keyframes pulse {
  0% { box-shadow: 0 0 0 0 color-mix(in srgb, var(--live) 60%, transparent); }
  80%, 100% { box-shadow: 0 0 0 6px transparent; }
}
</style>
