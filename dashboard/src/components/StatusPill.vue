<script setup lang="ts">
import { STATUS_LOOKS } from '../lib/jobs'
import type { AgentStatus } from '../lib/types'
import TonePill from './TonePill.vue'

const props = defineProps<{ status: AgentStatus }>()
</script>

<template>
  <TonePill v-bind="STATUS_LOOKS[props.status]" />
</template>
