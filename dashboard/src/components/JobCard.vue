<script setup lang="ts">
import { computed } from 'vue'
import { baseName, relativeTime } from '../lib/format'
import { jobHeadline, STAGE_LOOKS } from '../lib/jobs'
import { agentName } from '../lib/presets'
import type { Job } from '../lib/types'
import LineSteps from './LineSteps.vue'
import WorkCard from './WorkCard.vue'

const props = defineProps<{ job: Job; now: number }>()

const kicker = computed(() => (props.job.setup.preset ? agentName(props.job.setup.preset) : ''))
</script>

<template>
  <WorkCard
    :to="{ name: 'job', params: { id: props.job.id } }"
    :look="STAGE_LOOKS[props.job.stage]"
    place-icon="computer"
    :place="props.job.setup.cwd ? baseName(props.job.setup.cwd) : ''"
    :time="relativeTime(props.job.updated_at * 1000, props.now)"
    :kicker="kicker"
    :title="props.job.title"
    :detail="jobHeadline(props.job)"
    :detail-is-error="props.job.stage === 'stuck'"
  >
    <LineSteps v-if="props.job.stage !== 'idea' && props.job.stage !== 'accepted'" :job="props.job" />
  </WorkCard>
</template>
