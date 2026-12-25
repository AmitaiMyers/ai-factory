<script setup lang="ts" generic="T extends string | boolean">
import { useId } from 'vue'
import type { IconName } from '../lib/icons'
import AppIcon from './AppIcon.vue'

/** Two or three choices side by side; one tap picks. */
const props = defineProps<{
  label: string
  options: Array<{ value: T; label: string; icon?: IconName; disabled?: boolean }>
}>()
const model = defineModel<T | null>({ required: true })
const name = useId()
</script>

<template>
  <div class="segmented" role="radiogroup" :aria-label="props.label">
    <label
      v-for="option in props.options"
      :key="String(option.value)"
      :class="{ active: model === option.value, disabled: option.disabled }"
    >
      <input
        v-model="model"
        type="radio"
        :name="name"
        :value="option.value"
        :disabled="option.disabled"
        class="visually-hidden"
      />
      <AppIcon v-if="option.icon" :name="option.icon" :size="18" /> {{ option.label }}
    </label>
  </div>
</template>

<style scoped>
.segmented {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: 1fr;
  gap: var(--s1);
  padding: var(--s1);
  border-radius: var(--radius-sm);
  background: var(--surface-2);
}

.segmented label {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--s2);
  min-height: var(--tap);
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
</style>
