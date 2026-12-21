import { ApiError } from './http'

/**
 * Reads a Server-Sent Events stream with fetch (EventSource can't send an Authorization header).
 * Resolves when the server closes the stream; rejects on network errors or when aborted.
 */
export async function readEventStream(
  url: string,
  headers: Record<string, string>,
  signal: AbortSignal,
  onMessage: (event: string, data: string) => void,
): Promise<void> {
  const response = await fetch(url, { headers, signal, cache: 'no-store' })
  if (!response.ok || response.body === null) {
    throw new ApiError(`The live stream failed (HTTP ${response.status}).`, response.status)
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) return
    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split(/\r?\n\r?\n/)
    buffer = blocks.pop() ?? ''
    for (const block of blocks) {
      const message = parseBlock(block)
      if (message !== null) onMessage(message.event, message.data)
    }
  }
}

export function parseBlock(block: string): { event: string; data: string } | null {
  let event = 'message'
  const data: string[] = []
  for (const line of block.split(/\r?\n/)) {
    if (line.startsWith(':')) continue
    if (line.startsWith('event:')) event = line.slice(6).trim()
    if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''))
  }
  return data.length ? { event, data: data.join('\n') } : null
}
