import type { FeedEvent, StreamEvent } from './types'

/**
 * Turns Claude Code's stream-json events into rows a person can read.
 * The same code renders computer agents (from the runner) and cloud agents (from the feed comment),
 * because both pass Claude's events through unchanged.
 */

export type TimelineItem =
  | { kind: 'prompt'; key: string; at: number; text: string }
  | { kind: 'start'; key: string; at: number; text: string }
  | { kind: 'text'; key: string; at: number; text: string }
  | { kind: 'thinking'; key: string; at: number; text: string }
  | {
      kind: 'tool'
      key: string
      at: number
      toolId: string
      name: string
      target: string
      input: unknown
      output: string | null
      isError: boolean
    }
  | {
      kind: 'result'
      key: string
      at: number
      text: string
      isError: boolean
      turns: number
      durationMs: number
      /** Tool calls the permission setting denied. */
      blocked: number
    }
  | { kind: 'notice'; key: string; at: number; text: string; tone: 'info' | 'warning' }
  | { kind: 'log'; key: string; at: number; lines: string[] }
  | { kind: 'exit'; key: string; at: number; status: string; code: number }

export type ToolItem = Extract<TimelineItem, { kind: 'tool' }>

const TARGET_KEYS = ['file_path', 'path', 'command', 'pattern', 'url', 'query', 'description', 'prompt']

interface ContentBlock {
  type: string
  [field: string]: unknown
}

export function toolTarget(input: unknown): string {
  if (input === null || typeof input !== 'object') return ''
  const record = input as Record<string, unknown>
  for (const key of TARGET_KEYS) {
    const value = record[key]
    if (typeof value === 'string') return value
  }
  return ''
}

/** Tool results arrive as a string or as blocks of text and images. */
export function resultText(content: unknown): string {
  if (typeof content === 'string') return content
  if (Array.isArray(content)) {
    return content
      .map((block: ContentBlock) => (block.type === 'text' ? String(block.text) : `[${block.type}]`))
      .join('\n')
  }
  return content === undefined || content === null ? '' : JSON.stringify(content, null, 2)
}

function blocksOf(event: StreamEvent): ContentBlock[] {
  const message = event.message as { content: unknown } | undefined
  if (message === undefined) return []
  if (typeof message.content === 'string') return [{ type: 'text', text: message.content }]
  return Array.isArray(message.content) ? (message.content as ContentBlock[]) : []
}

function num(value: unknown): number {
  return typeof value === 'number' ? value : 0
}

export function buildTimeline(events: FeedEvent[]): TimelineItem[] {
  const items: TimelineItem[] = []
  const tools = new Map<string, ToolItem>()

  const pushLog = (event: FeedEvent, line: string) => {
    const previous = items[items.length - 1]
    if (previous !== undefined && previous.kind === 'log') previous.lines.push(line)
    else items.push({ kind: 'log', key: `log-${event.seq}`, at: event.at, lines: [line] })
  }

  for (const event of events) {
    const data = event.data
    const at = event.at * 1000
    const base = `${event.seq}`

    if (data.type === 'factory') {
      if (data.subtype === 'prompt') items.push({ kind: 'prompt', key: base, at, text: String(data.text) })
      if (data.subtype === 'stderr' || data.subtype === 'output') pushLog(event, String(data.text))
      if (data.subtype === 'exit') {
        items.push({ kind: 'exit', key: base, at, status: String(data.status), code: num(data.code) })
      }
      continue
    }

    if (data.type === 'system' && data.subtype === 'api_retry') {
      const attempt = num(data.attempt)
      const max = num(data.max_retries)
      items.push({ kind: 'notice', key: base, at, tone: 'info', text: `Claude's servers are busy, retrying (attempt ${attempt} of ${max})` })
      continue
    }

    if (data.type === 'system' && data.subtype === 'permission_denied') {
      const tool = typeof data.tool_name === 'string' ? data.tool_name : 'a tool'
      items.push({ kind: 'notice', key: base, at, tone: 'warning', text: `Not allowed to use ${tool} with this permission setting` })
      continue
    }

    if (data.type === 'system' && data.subtype === 'init') {
      const model = typeof data.model === 'string' ? ` with ${data.model}` : ''
      const cwd = typeof data.cwd === 'string' ? ` in ${data.cwd}` : ''
      items.push({ kind: 'start', key: base, at, text: `Claude Code started${cwd}${model}` })
      continue
    }

    if (data.type === 'assistant') {
      blocksOf(data).forEach((block, index) => {
        const key = `${base}-${index}`
        if (block.type === 'text' && String(block.text).trim()) {
          items.push({ kind: 'text', key, at, text: String(block.text) })
        }
        if (block.type === 'thinking' && String(block.thinking ?? '').trim()) {
          items.push({ kind: 'thinking', key, at, text: String(block.thinking) })
        }
        if (block.type === 'tool_use') {
          const tool: ToolItem = {
            kind: 'tool',
            key,
            at,
            toolId: String(block.id),
            name: String(block.name),
            target: toolTarget(block.input),
            input: block.input,
            output: null,
            isError: false,
          }
          tools.set(tool.toolId, tool)
          items.push(tool)
        }
      })
      continue
    }

    if (data.type === 'user') {
      for (const block of blocksOf(data)) {
        if (block.type !== 'tool_result') continue
        const tool = tools.get(String(block.tool_use_id))
        if (tool === undefined) continue
        tool.output = resultText(block.content)
        tool.isError = block.is_error === true
      }
      continue
    }

    if (data.type === 'result') {
      items.push({
        kind: 'result',
        key: base,
        at,
        text: typeof data.result === 'string' ? data.result : '',
        isError: data.is_error === true,
        turns: num(data.num_turns),
        durationMs: num(data.duration_ms),
        blocked: Array.isArray(data.permission_denials) ? data.permission_denials.length : 0,
      })
    }
  }
  return items
}

export type ToolIcon = 'terminal' | 'file' | 'pencil' | 'search' | 'globe' | 'bot' | 'list' | 'tool'

export function toolIcon(name: string): ToolIcon {
  if (name === 'Bash' || name === 'BashOutput' || name === 'KillShell') return 'terminal'
  if (name === 'Read' || name === 'NotebookRead') return 'file'
  if (['Edit', 'MultiEdit', 'Write', 'NotebookEdit'].includes(name)) return 'pencil'
  if (name === 'Grep' || name === 'Glob' || name === 'LS') return 'search'
  if (name === 'WebFetch' || name === 'WebSearch') return 'globe'
  if (name === 'Task' || name === 'Agent') return 'bot'
  if (name === 'TodoWrite') return 'list'
  return 'tool'
}
