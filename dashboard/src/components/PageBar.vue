<script setup lang="ts">
import { useRouter } from 'vue-router'
import AppIcon from './AppIcon.vue'

/** The bar on every page below home: back, title, and an optional status on the right. */
const props = defineProps<{ title: string }>()
const router = useRouter()

function back(): void {
  if (window.history.state?.back) router.back()
  else void router.push({ name: 'home' })
}
</script>

<template>
  <header class="page-bar">
    <button type="button" class="btn btn-ghost btn-icon" aria-label="Back" @click="back">
      <AppIcon name="back" />
    </button>
    <h1 class="title">{{ props.title }}</h1>
    <slot />
  </header>
</template>

<style scoped>
.page-bar {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  gap: var(--s2);
  padding: calc(var(--s2) + var(--safe-top)) calc(var(--s4) + var(--safe-right)) var(--s2) calc(var(--s2) + var(--safe-left));
  background: color-mix(in srgb, var(--bg) 85%, transparent);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--border);
}

.title {
  flex: 1;
  min-width: 0;
  font-size: var(--text-body);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
