export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
  }
}

/**
 * fetch + JSON with errors a person can act on.
 * `explain` turns an HTTP error into a sentence; `offline` is used when the request never arrived.
 */
export async function requestJson<T>(
  url: string,
  init: RequestInit,
  explain: (status: number, detail: string) => string,
  offline: string,
): Promise<T> {
  const response = await fetch(url, { cache: 'no-store', ...init }).catch(() => {
    throw new ApiError(offline, 0)
  })
  if (response.status === 204) return undefined as T
  const isJson = (response.headers.get('content-type') ?? '').includes('json')
  const text = await response.text()
  const body: unknown = isJson && text ? JSON.parse(text) : null
  if (!response.ok) {
    throw new ApiError(explain(response.status, detailOf(body)), response.status)
  }
  if (!isJson) {
    throw new ApiError(
      `${new URL(url).host} answered, but not like an AI Factory runner. Check the address in Settings.`,
      response.status,
    )
  }
  return body as T
}

function detailOf(body: unknown): string {
  if (body !== null && typeof body === 'object') {
    if ('detail' in body && typeof body.detail === 'string') return body.detail
    if ('message' in body && typeof body.message === 'string') return body.message
  }
  return ''
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}
