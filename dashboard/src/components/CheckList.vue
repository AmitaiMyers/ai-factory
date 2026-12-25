<script setup lang="ts">
import { computed } from 'vue'
import type { IconName } from '../lib/icons'
import type { Tone } from '../lib/jobs'
import type { JobCheck } from '../lib/types'
import AppIcon from './AppIcon.vue'

/** The "done when" list with the evidence for each item, or just the list before anything was checked. */
const props = defineProps<{ criteria: string[]; checks: JobCheck[]; problems: string[] }>()

interface Row {
  text: string
  evidence: string
  word: string
  tone: Tone
  icon: IconName
}

const RESULTS: Record<JobCheck['result'], Pick<Row, 'word' | 'tone' | 'icon'>> = {
  met: { word: 'Met', tone: 'success', icon: 'check' },
  not_met: { word: 'Not met', tone: 'danger', icon: 'x' },
  unsure: { word: 'Not sure', tone: 'warning', icon: 'help' },
}

const rows = computed<Row[]>(() => [
  ...(props.checks.length
    ? props.checks.map((check) => ({ text: check.text, evidence: check.evidence, ...RESULTS[check.result] }))
    : props.criteria.map((text): Row => ({ text, evidence: '', word: '', tone: 'quiet', icon: 'clock' }))),
  ...props.problems.map((text): Row => ({ text, evidence: '', word: 'Problem', tone: 'danger', icon: 'alert' })),
])
</script>

<template>
  <ul class="checks">
    <li v-for="(row, index) in rows" :key="index" :class="`tone-${row.tone}`">
      <AppIcon :name="row.icon" :size="18" />
      <div>
        <p class="item">{{ row.text }}</p>
        <p v-if="row.word" class="evidence">
          <strong>{{ row.word }}{{ row.evidence ? '.' : '' }}</strong> {{ row.evidence }}
        </p>
      </div>
    </li>
  </ul>
</template>

<style scoped>
.checks {
  display: grid;
  gap: var(--s3);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: var(--s2);
}

li > svg {
  margin-top: 2px;
  color: var(--tone);
}

.item {
  font-size: var(--text-small);
  font-weight: 500;
  overflow-wrap: anywhere;
}

.evidence {
  max-height: 220px;
  overflow: auto;
  font-size: var(--text-small);
  color: var(--text-2);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.evidence strong {
  color: var(--tone);
  font-weight: 600;
}
</style>
