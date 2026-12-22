<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { clock, duration } from '../lib/format'
import { buildTimeline } from '../lib/timeline'
import type { FeedEvent } from '../lib/types'
import AppIcon from './AppIcon.vue'
import ToolRow from './ToolRow.vue'

const props = defineProps<{ events: FeedEvent[]; running: boolean; dropped: number }>()

const items = computed(() => buildTimeline(props.events))
const following = ref(true)
const FOLLOW_SLACK_PX = 120

function nearBottom(): boolean {
  const scroller = document.scrollingElement!
  return scroller.scrollHeight - scroller.scrollTop - window.innerHeight < FOLLOW_SLACK_PX
}

function onScroll(): void {
  following.value = nearBottom()
}

function jumpToLatest(): void {
  window.scrollTo({ top: document.scrollingElement!.scrollHeight, behavior: 'smooth' })
  following.value = true
}

watch(
  () => items.value.length,
  async () => {
    if (!following.value) return
    await nextTick()
    window.scrollTo({ top: document.scrollingElement!.scrollHeight })
  },
)

onMounted(() => {
  window.addEventListener('scroll', onScroll, { passive: true })
  void nextTick(() => window.scrollTo({ top: document.scrollingElement!.scrollHeight }))
})
onBeforeUnmount(() => window.removeEventListener('scroll', onScroll))

const exitText: Record<string, string> = {
  done: 'Finished',
  failed: 'Stopped with an error',
  stopped: 'Stopped by you',
}
</script>

<template>
  <section class="timeline" role="log" aria-live="polite" aria-label="Agent activity">
    <p v-if="props.dropped > 0" class="notice">
      {{ props.dropped }} older events aren't shown here. The full log is saved with the GitHub run.
    </p>
    <p v-if="items.length === 0" class="notice">Waiting for the first event…</p>

    <template v-for="item in items" :key="item.key">
      <div v-if="item.kind === 'prompt'" class="row prompt">
        <span class="who"><AppIcon name="user" :size="14" /> You · {{ clock(item.at) }}</span>
        <p class="text">{{ item.text }}</p>
      </div>

      <p v-else-if="item.kind === 'start'" class="row system mono">{{ item.text }}</p>

      <p v-else-if="item.kind === 'notice'" class="row notice-row" :class="item.tone">
        <AppIcon :name="item.tone === 'warning' ? 'alert' : 'clock'" :size="14" /> {{ item.text }}
      </p>

      <div v-else-if="item.kind === 'text'" class="row claude">
        <p class="text">{{ item.text }}</p>
      </div>

      <details v-else-if="item.kind === 'thinking'" class="row thinking">
        <summary>Thinking</summary>
        <p class="text">{{ item.text }}</p>
      </details>

      <ToolRow v-else-if="item.kind === 'tool'" class="row" :item="item" :running="props.running" />

      <div v-else-if="item.kind === 'result'" class="row result" :class="{ error: item.isError }">
        <span class="who">
          <AppIcon :name="item.isError ? 'alert' : 'check'" :size="14" />
          {{ item.isError ? 'Ended with an error' : 'Result' }}
          <template v-if="item.durationMs"> · {{ duration(item.durationMs) }}</template>
          <template v-if="item.turns"> · {{ item.turns }} turns</template>
        </span>
        <p v-if="item.text" class="text">{{ item.text }}</p>
        <p v-if="item.blocked" class="blocked">
          {{ item.blocked }} {{ item.blocked === 1 ? 'action was' : 'actions were' }} blocked by the permission setting.
          Pick Auto or Full access under Options to allow more.
        </p>
      </div>

      <details v-else-if="item.kind === 'log'" class="row log">
        <summary>{{ item.lines.length }} log {{ item.lines.length === 1 ? 'line' : 'lines' }}</summary>
        <pre>{{ item.lines.join('\n') }}</pre>
      </details>

      <p v-else-if="item.kind === 'exit'" class="row exit" :class="`exit-${item.status}`">
        {{ exitText[item.status] ?? item.status }}<template v-if="item.status === 'failed'"> (code {{ item.code }})</template>
      </p>
    </template>

    <div v-if="props.running" class="row working" aria-hidden="true">
      <span class="dots"><span /><span /><span /></span> Working
    </div>

    <button v-if="!following" type="button" class="jump btn" @click="jumpToLatest">
      <AppIcon name="arrow-down" :size="16" /> Jump to latest
    </button>
  </section>
</template>

<style scoped>
.timeline {
  display: grid;
  gap: var(--s3);
  padding-bottom: var(--s4);
}

.row {
  animation: enter var(--normal) var(--ease);
}

@keyframes enter {
  from { opacity: 0; transform: translateY(6px); }
}

.notice,
.system {
  font-size: var(--text-caption);
  color: var(--text-2);
  text-align: center;
}

.text {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.who {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-bottom: var(--s1);
  font-size: var(--text-caption);
  color: var(--text-2);
}

.prompt {
  justify-self: end;
  max-width: 88%;
  padding: var(--s3) var(--s4);
  border-radius: var(--radius-md) var(--radius-md) 4px var(--radius-md);
  background: color-mix(in srgb, var(--primary) 14%, var(--surface));
  border: 1px solid color-mix(in srgb, var(--primary) 30%, var(--border));
}

.claude .text {
  line-height: 1.55;
}

.thinking,
.log {
  font-size: var(--text-small);
  color: var(--text-2);
}

.thinking summary,
.log summary {
  cursor: pointer;
  min-height: 32px;
  display: flex;
  align-items: center;
}

.thinking .text {
  padding-left: var(--s3);
  border-left: 2px solid var(--border);
  font-style: italic;
}

.log pre {
  margin: 0;
  padding: var(--s2) var(--s3);
  max-height: 240px;
  overflow: auto;
  border-radius: 6px;
  background: var(--surface-2);
  white-space: pre-wrap;
}

.notice-row {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-small);
  color: var(--text-2);
}

.notice-row.warning {
  color: var(--warning);
}

.blocked {
  margin-top: var(--s2);
  font-size: var(--text-small);
  color: var(--warning);
}

.result {
  padding: var(--s3) var(--s4);
  border-radius: var(--radius-md);
  border: 1px solid color-mix(in srgb, var(--success) 40%, var(--border));
  background: color-mix(in srgb, var(--success) 8%, var(--surface));
}

.result .who {
  color: var(--success);
  font-weight: 600;
}

.result.error {
  border-color: color-mix(in srgb, var(--danger) 45%, var(--border));
  background: color-mix(in srgb, var(--danger) 8%, var(--surface));
}

.result.error .who {
  color: var(--danger);
}

.exit {
  justify-self: center;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: var(--text-caption);
  color: var(--text-2);
  background: var(--surface-2);
}

.exit-failed {
  color: var(--danger);
}

.working {
  display: inline-flex;
  align-items: center;
  gap: var(--s2);
  font-size: var(--text-small);
  color: var(--live);
}

.dots {
  display: inline-flex;
  gap: 3px;
}

.dots span {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
  animation: blink 1.2s infinite ease-in-out;
}

.dots span:nth-child(2) { animation-delay: 0.2s; }
.dots span:nth-child(3) { animation-delay: 0.4s; }

@keyframes blink {
  0%, 80%, 100% { opacity: 0.25; }
  40% { opacity: 1; }
}

.jump {
  position: fixed;
  left: 50%;
  bottom: calc(120px + var(--safe-bottom));
  transform: translateX(-50%);
  border-radius: 999px;
  box-shadow: 0 4px 16px rgb(0 0 0 / 0.3);
  z-index: 5;
}
</style>
