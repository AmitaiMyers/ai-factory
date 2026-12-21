<script setup lang="ts">
/** Decorative unless a label is given. */
import { iconPaths as paths, type IconName } from '../lib/icons'

const props = defineProps<{ name: IconName; size?: number; label?: string }>()

</script>

<template>
  <svg
    :width="props.size ?? 20"
    :height="props.size ?? 20"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="2"
    stroke-linecap="round"
    stroke-linejoin="round"
    :role="props.label ? 'img' : undefined"
    :aria-label="props.label"
    :aria-hidden="props.label ? undefined : 'true'"
    focusable="false"
  >
    <path v-for="d in paths[props.name]" :key="d" :d="d" />
  </svg>
</template>
