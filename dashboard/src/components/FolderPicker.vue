<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { baseName } from '../lib/format'
import { errorMessage } from '../lib/http'
import { runner, type FolderListing } from '../lib/runnerApi'
import { settings } from '../lib/settings'
import AppIcon from './AppIcon.vue'

/** Browse folders on your computer (inside the runner's root) and pick where the agent works. */
const model = defineModel<string>({ required: true })

const listing = ref<FolderListing | null>(null)
const loading = ref(false)
const error = ref('')

async function open(path: string): Promise<void> {
  loading.value = true
  error.value = ''
  await runner
    .folders(path)
    .then((result) => {
      listing.value = result
      model.value = result.path
    })
    .catch((failure: unknown) => {
      error.value = errorMessage(failure)
    })
  loading.value = false
}

onMounted(() => open(model.value))
</script>

<template>
  <div class="picker">
    <div v-if="settings.recentFolders.length" class="recent" aria-label="Recent folders">
      <button
        v-for="folder in settings.recentFolders"
        :key="folder"
        type="button"
        class="chip"
        :aria-pressed="folder === model"
        @click="open(folder)"
      >
        <AppIcon name="clock" :size="14" />{{ baseName(folder) }}
      </button>
    </div>

    <div class="current">
      <button
        type="button"
        class="btn btn-ghost btn-icon"
        :disabled="!listing || listing.parent === null || loading"
        aria-label="Up one folder"
        @click="listing && listing.parent !== null && open(listing.parent)"
      >
        <AppIcon name="up" />
      </button>
      <div class="path mono" :title="model">
        <AppIcon :name="listing?.is_git ? 'git' : 'folder'" :size="16" />
        <span v-if="model" class="path-text"><bdi>{{ model }}</bdi></span>
        <span v-else class="path-placeholder">{{ error ? 'No folder' : 'Loading…' }}</span>
      </div>
      <span v-if="loading" class="spinner" aria-label="Loading" />
    </div>

    <p v-if="error" class="field-error" role="alert">{{ error }}</p>

    <ul v-else-if="listing" class="dirs" aria-label="Folders">
      <li v-if="listing.dirs.length === 0" class="empty">No folders inside. The agent will work here.</li>
      <li v-for="dir in listing.dirs" :key="dir.path">
        <button type="button" class="dir" @click="open(dir.path)">
          <AppIcon :name="dir.is_git ? 'git' : 'folder'" :size="16" />
          <span class="name">{{ dir.name }}</span>
          <AppIcon name="chevron-right" :size="16" />
        </button>
      </li>
    </ul>
    <div v-else class="dirs">
      <div v-for="n in 4" :key="n" class="skeleton" style="height: 40px; margin: 4px" />
    </div>
  </div>
</template>

<style scoped>
.picker {
  display: grid;
  gap: var(--s2);
}

.recent {
  display: flex;
  gap: var(--s2);
  overflow-x: auto;
  padding-bottom: 2px;
}

.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 36px;
  padding: 0 var(--s3);
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--surface-2);
  font-size: var(--text-small);
  white-space: nowrap;
  cursor: pointer;
}

.chip[aria-pressed='true'] {
  border-color: var(--primary);
  color: var(--primary);
}

.current {
  display: flex;
  align-items: center;
  gap: var(--s2);
  padding: 0 var(--s2) 0 0;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface-2);
}

.path {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 1;
  min-width: 0;
}

.path-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  /* Cut long paths at the start, so the folder name stays visible. */
  direction: rtl;
  text-align: left;
}

.path-placeholder {
  color: var(--text-2);
}

.dirs {
  list-style: none;
  margin: 0;
  padding: var(--s1);
  max-height: 220px;
  overflow-y: auto;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
}

.dir {
  display: flex;
  align-items: center;
  gap: var(--s2);
  width: 100%;
  min-height: 40px;
  padding: 0 var(--s2);
  border: 0;
  border-radius: 6px;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.dir .name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (hover: hover) {
  .dir:hover {
    background: var(--surface-2);
  }
}

.empty {
  padding: var(--s3);
  color: var(--text-2);
  font-size: var(--text-small);
}
</style>
