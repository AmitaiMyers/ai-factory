import { reactive } from 'vue'

export type ToastTone = 'success' | 'error' | 'info'

export interface Toast {
  id: number
  text: string
  tone: ToastTone
}

const DURATION_MS = 2500
let nextId = 1

export const toasts = reactive<Toast[]>([])

export function showToast(text: string, tone: ToastTone = 'info'): void {
  const toast = { id: nextId++, text, tone }
  toasts.push(toast)
  window.setTimeout(
    () => {
      const index = toasts.findIndex((item) => item.id === toast.id)
      if (index !== -1) toasts.splice(index, 1)
    },
    tone === 'error' ? DURATION_MS * 2 : DURATION_MS,
  )
}
