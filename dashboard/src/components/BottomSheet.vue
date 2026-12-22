<script setup lang="ts">
import { onMounted, ref } from 'vue'
import AppIcon from './AppIcon.vue'

/** A native <dialog>: traps focus, closes on Esc, and returns focus to the opener. */
const props = defineProps<{ title: string }>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement | null>(null)

onMounted(() => dialog.value!.showModal())

function close(): void {
  dialog.value!.close()
}

function onBackdrop(event: MouseEvent): void {
  if (event.target === dialog.value) close()
}

defineExpose({ close })
</script>

<template>
  <dialog ref="dialog" class="sheet" :aria-label="props.title" @close="emit('close')" @click="onBackdrop">
    <div class="sheet-body">
      <header class="sheet-header">
        <h1>{{ props.title }}</h1>
        <button type="button" class="btn btn-ghost btn-icon" aria-label="Close" @click="close">
          <AppIcon name="x" />
        </button>
      </header>
      <slot />
    </div>
  </dialog>
</template>

<style scoped>
.sheet {
  width: 100%;
  max-width: 640px;
  max-height: calc(100dvh - var(--safe-top) - var(--s5));
  overflow-y: auto;
  overscroll-behavior: contain;
  margin: auto auto 0;
  padding: 0;
  border: 1px solid var(--border);
  border-bottom: none;
  border-radius: var(--radius-lg) var(--radius-lg) 0 0;
  background: var(--surface);
  color: var(--text);
  box-shadow: var(--shadow-sheet);
  animation: rise var(--slow) var(--ease);
}

.sheet::backdrop {
  background: var(--overlay);
  animation: fade var(--slow) var(--ease);
}

@media (min-width: 700px) {
  .sheet {
    margin: auto;
    border-bottom: 1px solid var(--border);
    border-radius: var(--radius-lg);
  }
}

.sheet-body {
  display: grid;
  gap: var(--s4);
  padding: var(--s4) var(--s4) calc(var(--s4) + var(--safe-bottom));
}

.sheet-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-right: calc(var(--s2) * -1);
}

@keyframes rise {
  from { transform: translateY(24px); opacity: 0; }
}

@keyframes fade {
  from { opacity: 0; }
}
</style>
