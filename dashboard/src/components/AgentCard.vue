<script setup lang="ts">
import { computed } from 'vue'
import { baseName, duration, relativeTime } from '../lib/format'
import { presetById } from '../lib/presets'
import type { AgentSummary } from '../lib/types'
import AppIcon from './AppIcon.vue'
import StatusPill from './StatusPill.vue'

const props = defineProps<{ agent: AgentSummary; now: number }>()

const where = computed(() => {
  if (props.agent.where === 'computer') return baseName(props.agent.location)
  return props.agent.location || 'Cloud'
})

const presetName = computed(() => (props.agent.preset ? presetById(props.agent.preset).name : ''))

const time = computed(() =>
  props.agent.status === 'running'
    ? `for ${duration(props.now - props.agent.createdAt)}`
    : relativeTime(props.agent.updatedAt, props.now),
)
</script>

<template>
  <RouterLink
    class="agent-card"
    :class="{ running: props.agent.status === 'running' }"
    :to="{ name: 'agent', params: { where: props.agent.where, id: props.agent.id } }"
  >
    <div class="top">
      <StatusPill :status="props.agent.status" />
      <span class="meta">
        <AppIcon :name="props.agent.where === 'computer' ? 'computer' : 'cloud'" :size="14" />
        <span class="where">{{ where }}</span>
        <span aria-hidden="true">·</span>
        <span>{{ time }}</span>
      </span>
    </div>
    <p v-if="presetName" class="preset">{{ presetName }}</p>
    <h2 class="title">{{ props.agent.title }}</h2>
    <p v-if="props.agent.error && props.agent.status === 'failed'" class="activity error">{{ props.agent.error }}</p>
    <p v-else-if="props.agent.lastActivity" class="activity">{{ props.agent.lastActivity }}</p>
    <AppIcon class="chevron" name="chevron-right" :size="18" />
  </RouterLink>
</template>

<style scoped>
.agent-card {
  position: relative;
  display: grid;
  gap: var(--s2);
  padding: var(--s4) calc(var(--s4) + 20px) var(--s4) var(--s4);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  color: inherit;
  text-decoration: none;
  transition: transform var(--fast) var(--ease), border-color var(--normal), background var(--normal);
}

.agent-card.running {
  border-color: color-mix(in srgb, var(--live) 40%, var(--border));
}

.agent-card:active {
  transform: scale(0.985);
}

@media (hover: hover) {
  .agent-card:hover {
    background: var(--surface-2);
  }
}

.top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--s2);
}

.meta {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-size: var(--text-caption);
  color: var(--text-2);
}

.where {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 14ch;
}

.title {
  font-size: var(--text-body);
  line-height: 22px;
  overflow-wrap: anywhere;
}

.activity {
  font-size: var(--text-small);
  color: var(--text-2);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.activity.error {
  color: var(--danger);
}

.preset {
  margin-bottom: -6px;
  font-size: var(--text-caption);
  font-weight: 600;
  color: var(--primary);
}

.chevron {
  position: absolute;
  right: var(--s3);
  top: 50%;
  transform: translateY(-50%);
  color: var(--text-2);
}
</style>
