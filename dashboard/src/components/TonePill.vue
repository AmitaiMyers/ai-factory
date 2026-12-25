<script setup lang="ts">
import type { IconName } from '../lib/icons'
import type { Tone } from '../lib/jobs'
import AppIcon from './AppIcon.vue'

/** A status in colour, icon and word together. A null icon shows the pulsing "working" dot. */
const props = defineProps<{ label: string; tone: Tone; icon: IconName | null }>()
</script>

<template>
  <span class="pill" :class="`tone-${props.tone}`">
    <span v-if="props.icon === null" class="dot" aria-hidden="true" />
    <AppIcon v-else :name="props.icon" :size="13" />
    {{ props.label }}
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
