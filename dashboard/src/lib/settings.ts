import { computed, reactive, watch } from 'vue'

export interface PendingCloudAgent {
  id: string
  prompt: string
  repo: string
  preset: string
  createdAt: number
}

export interface Settings {
  runnerUrl: string
  runnerToken: string
  githubRepo: string
  githubToken: string
  recentFolders: string[]
  /** The check command you last used in each folder. */
  checkCommands: Record<string, string>
  /** Cloud agents you started that GitHub hasn't listed yet. */
  pendingCloud: PendingCloudAgent[]
}

const STORAGE_KEY = 'ai-factory.settings.v2'
// Private, so cloud agents' prompts and output stay private.
const DEFAULT_REPO = 'AmitaiMyers/ai-factory-agents'
const MAX_RECENT_FOLDERS = 6

/** When the runner serves this page itself, it is its own runner. */
function defaultRunnerUrl(): string {
  const { hostname, origin, port } = window.location
  if (hostname.endsWith('github.io')) return ''
  if (port === '5173') return 'http://127.0.0.1:8787'
  return origin
}

function defaults(): Settings {
  return {
    runnerUrl: defaultRunnerUrl(),
    runnerToken: '',
    githubRepo: DEFAULT_REPO,
    githubToken: '',
    recentFolders: [],
    checkCommands: {},
    pendingCloud: [],
  }
}

function load(): Settings {
  const raw = localStorage.getItem(STORAGE_KEY)
  return raw === null ? defaults() : { ...defaults(), ...(JSON.parse(raw) as Partial<Settings>) }
}

export const settings = reactive<Settings>(load())

watch(settings, (value) => localStorage.setItem(STORAGE_KEY, JSON.stringify(value)), { deep: true })

export const hasComputer = computed(() => settings.runnerUrl !== '' && settings.runnerToken !== '')
export const hasCloud = computed(() => settings.githubRepo !== '' && settings.githubToken !== '')

export function rememberFolder(path: string): void {
  settings.recentFolders = [path, ...settings.recentFolders.filter((folder) => folder !== path)].slice(
    0,
    MAX_RECENT_FOLDERS,
  )
}

export function normalizeUrl(url: string): string {
  return url.trim().replace(/\/+$/, '')
}
