<script setup lang="ts">
import { computed, ref } from 'vue'
import { toolIcon, type ToolItem } from '../lib/timeline'
import AppIcon from './AppIcon.vue'

const props = defineProps<{ item: ToolItem; running: boolean }>()
const open = ref(false)
const PREVIEW_CHARS = 3000
const showAll = ref(false)

const inputText = computed(() => {
  const input = props.item.input as Record<string, unknown> | null
  if (input !== null && typeof input === 'object' && typeof input.command === 'string') return input.command
  return JSON.stringify(input, null, 2)
})

const outputText = computed(() => {
  const output = props.item.output ?? ''
  return showAll.value || output.length <= PREVIEW_CHARS ? output : `${output.slice(0, PREVIEW_CHARS)}…`
})

const state = computed(() => {
  if (props.item.output === null) return props.running ? 'working' : 'no-result'
  return props.item.isError ? 'error' : 'ok'
})
</script>

<template>
  <div class="tool" :class="`tool-${state}`">
    <button type="button" class="tool-head" :aria-expanded="open" @click="open = !open">
      <span class="tool-icon"><AppIcon :name="toolIcon(props.item.name)" :size="15" /></span>
      <span class="tool-name">{{ props.item.name }}</span>
      <span class="tool-target mono">{{ props.item.target }}</span>
      <span v-if="state === 'working'" class="spinner small" aria-label="Working" />
      <AppIcon v-else-if="state === 'error'" name="alert" :size="15" label="Failed" class="tool-error-icon" />
      <AppIcon name="chevron-down" :size="16" class="caret" />
    </button>
    <div v-if="open" class="tool-body">
      <p class="label">Input</p>
      <pre>{{ inputText }}</pre>
      <template v-if="props.item.output !== null">
        <p class="label">{{ props.item.isError ? 'Error' : 'Result' }}</p>
        <pre>{{ outputText || '(empty)' }}</pre>
        <button
          v-if="!showAll && (props.item.output ?? '').length > PREVIEW_CHARS"
          type="button"
          class="btn btn-ghost more"
          @click="showAll = true"
        >
          Show all {{ (props.item.output ?? '').length.toLocaleString() }} characters
        </button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.tool {
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface);
  overflow: hidden;
}

.tool-head {
  display: flex;
  align-items: center;
  gap: var(--s2);
  width: 100%;
  min-height: 40px;
  padding: 0 var(--s3);
  border: 0;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.tool-icon {
  display: inline-flex;
  color: var(--info);
}

.tool-name {
  font-size: var(--text-small);
  font-weight: 600;
}

.tool-target {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text-2);
}

.tool-error .tool-icon,
.tool-error-icon {
  color: var(--danger);
}

.caret {
  color: var(--text-2);
  transition: transform var(--normal) var(--ease);
}

.tool-head[aria-expanded='true'] .caret {
  transform: rotate(180deg);
}

.spinner.small {
  width: 12px;
  height: 12px;
  color: var(--live);
}

.tool-body {
  padding: 0 var(--s3) var(--s3);
  border-top: 1px solid var(--border);
}

.label {
  margin: var(--s3) 0 var(--s1);
  font-size: var(--text-caption);
  color: var(--text-2);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

pre {
  margin: 0;
  padding: var(--s2) var(--s3);
  max-height: 360px;
  overflow: auto;
  border-radius: 6px;
  background: var(--surface-2);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.more {
  margin-top: var(--s1);
  min-height: 36px;
}
</style>
