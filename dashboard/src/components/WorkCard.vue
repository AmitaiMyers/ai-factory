<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'
import type { IconName } from '../lib/icons'
import type { StageLook } from '../lib/jobs'
import AppIcon from './AppIcon.vue'
import TonePill from './TonePill.vue'

/** The shared card on the home list, for a job or for an agent on its own. */
const props = defineProps<{
  to: RouteLocationRaw
  look: StageLook
  placeIcon: IconName
  place: string
  time: string
  kicker: string
  title: string
  detail: string
  detailIsError: boolean
}>()
</script>

<template>
  <RouterLink class="work-card" :class="`tone-${props.look.tone}`" :to="props.to">
    <div class="top">
      <TonePill v-bind="props.look" />
      <span class="meta">
        <template v-if="props.place">
          <AppIcon :name="props.placeIcon" :size="14" />
          <span class="where">{{ props.place }}</span>
          <span aria-hidden="true">·</span>
        </template>
        <span>{{ props.time }}</span>
      </span>
    </div>
    <p v-if="props.kicker" class="kicker">{{ props.kicker }}</p>
    <h2 class="title">{{ props.title }}</h2>
    <slot />
    <p v-if="props.detail" class="detail" :class="{ error: props.detailIsError }">{{ props.detail }}</p>
    <AppIcon class="chevron" name="chevron-right" :size="18" />
  </RouterLink>
</template>

<style scoped>
.work-card {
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

.work-card.tone-live,
.work-card.tone-warning {
  border-color: color-mix(in srgb, var(--tone) 40%, var(--border));
}

.work-card:active {
  transform: scale(0.985);
}

@media (hover: hover) {
  .work-card:hover {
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
  white-space: nowrap;
}

.where {
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 14ch;
}

.kicker {
  margin-bottom: -6px;
  font-size: var(--text-caption);
  font-weight: 600;
  color: var(--primary);
}

.title {
  font-size: var(--text-body);
  line-height: 22px;
  overflow-wrap: anywhere;
}

.detail {
  font-size: var(--text-small);
  color: var(--text-2);
  overflow-wrap: anywhere;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.detail.error {
  color: var(--danger);
}

.chevron {
  position: absolute;
  right: var(--s3);
  top: 50%;
  transform: translateY(-50%);
  color: var(--text-2);
}
</style>
