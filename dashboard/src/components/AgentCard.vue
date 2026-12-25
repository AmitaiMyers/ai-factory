<script setup lang="ts">
import { computed } from 'vue'
import { baseName, duration, relativeTime } from '../lib/format'
import { STATUS_LOOKS } from '../lib/jobs'
import { agentName } from '../lib/presets'
import type { AgentSummary } from '../lib/types'
import WorkCard from './WorkCard.vue'

const props = defineProps<{ agent: AgentSummary; now: number }>()

const place = computed(() =>
  props.agent.where === 'computer' ? baseName(props.agent.location) : props.agent.location || 'Cloud',
)
const time = computed(() =>
  props.agent.status === 'running'
    ? `for ${duration(props.now - props.agent.createdAt)}`
    : relativeTime(props.agent.updatedAt, props.now),
)
const showsError = computed(() => props.agent.status === 'failed' && props.agent.error !== '')
</script>

<template>
  <WorkCard
    :to="{ name: 'agent', params: { where: props.agent.where, id: props.agent.id } }"
    :look="STATUS_LOOKS[props.agent.status]"
    :place-icon="props.agent.where"
    :place="place"
    :time="time"
    :kicker="props.agent.preset ? agentName(props.agent.preset) : ''"
    :title="props.agent.title"
    :detail="showsError ? props.agent.error : props.agent.lastActivity"
    :detail-is-error="showsError"
  />
</template>
