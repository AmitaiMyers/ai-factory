<script setup lang="ts">
import { computed } from 'vue'
import { LINE_STEPS, stepStates, type StepState } from '../lib/jobs'
import type { Job } from '../lib/types'
import AppIcon from './AppIcon.vue'

/** Where a job is on the line: Plan → Build → Check → Your call. */
const props = defineProps<{ job: Job }>()

const WORDS: Record<StepState, string> = {
  done: 'done',
  working: 'working now',
  waiting: 'waiting for you',
  problem: 'has a problem',
  skipped: 'skipped',
  todo: 'not yet',
}

const steps = computed(() => stepStates(props.job).map((state, index) => ({ state, label: LINE_STEPS[index] })))
</script>

<template>
  <ol class="line" aria-label="Progress">
    <li v-for="step in steps" :key="step.label" :class="step.state" :aria-current="step.state === 'working' || step.state === 'waiting' ? 'step' : undefined">
      <span class="bar" aria-hidden="true" />
      <span class="name">
        <AppIcon v-if="step.state === 'done'" name="check" :size="12" />
        <AppIcon v-else-if="step.state === 'problem'" name="alert" :size="12" />
        {{ step.label }}<span class="visually-hidden">, {{ WORDS[step.state] }}</span>
      </span>
    </li>
  </ol>
</template>

<style scoped>
.line {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  --tone: var(--border);
  display: grid;
  gap: 5px;
}

.bar {
  height: 4px;
  border-radius: 2px;
  background: var(--tone);
  transition: background var(--slow) var(--ease);
}

.name {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: var(--text-caption);
  line-height: 16px;
  color: var(--text-2);
  white-space: nowrap;
}

.done {
  --tone: var(--success);
}

.working {
  --tone: var(--live);
}

.waiting {
  --tone: var(--warning);
}

.problem {
  --tone: var(--danger);
}

.working .name,
.waiting .name,
.problem .name {
  color: var(--tone);
  font-weight: 600;
}

.skipped .name {
  text-decoration: line-through;
}
</style>
