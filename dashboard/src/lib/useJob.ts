import { onBeforeUnmount, shallowRef, ref } from 'vue'
import { errorMessage } from './http'
import { runnerJobs } from './runnerApi'
import type { Job } from './types'

const POLL_MS = 2000

/** Loads one job and keeps it fresh until the view closes. */
export function useJob(id: string) {
  const job = shallowRef<Job | null>(null)
  const error = ref('')

  async function refresh(): Promise<void> {
    await runnerJobs
      .get(id)
      .then((latest) => {
        job.value = latest
        error.value = ''
      })
      .catch((failure: unknown) => {
        error.value = errorMessage(failure)
      })
  }

  const timer = window.setInterval(() => {
    if (document.visibilityState === 'visible') void refresh()
  }, POLL_MS)
  void refresh()
  onBeforeUnmount(() => window.clearInterval(timer))

  return { job, error }
}
