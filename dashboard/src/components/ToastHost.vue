<script setup lang="ts">
import { toasts } from '../lib/toast'
import AppIcon from './AppIcon.vue'
</script>

<template>
  <div class="toasts" aria-live="polite" aria-atomic="false">
    <TransitionGroup name="toast">
      <div v-for="toast in toasts" :key="toast.id" class="toast" :class="toast.tone" role="status">
        <AppIcon :name="toast.tone === 'success' ? 'check' : toast.tone === 'error' ? 'alert' : 'spark'" :size="16" />
        <span>{{ toast.text }}</span>
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.toasts {
  position: fixed;
  top: calc(var(--s3) + var(--safe-top));
  left: 50%;
  transform: translateX(-50%);
  z-index: 100;
  display: grid;
  gap: var(--s2);
  width: min(92vw, 420px);
  pointer-events: none;
}

.toast {
  display: flex;
  align-items: flex-start;
  gap: var(--s2);
  padding: var(--s3) var(--s4);
  border-radius: var(--radius-md);
  background: var(--surface-3);
  border: 1px solid var(--border);
  box-shadow: 0 8px 24px rgb(0 0 0 / 0.3);
  font-size: var(--text-small);
}

.toast svg {
  flex: none;
  margin-top: 2px;
}

.toast.success svg { color: var(--success); }
.toast.error svg { color: var(--danger); }
.toast.info svg { color: var(--primary); }

.toast-enter-active,
.toast-leave-active {
  transition: opacity var(--slow) var(--ease), transform var(--slow) var(--ease);
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(-12px);
}
</style>
