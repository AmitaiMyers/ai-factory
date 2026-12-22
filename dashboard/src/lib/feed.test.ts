import { describe, expect, it } from 'vitest'
import { agentIdFromRunTitle, cloudStatus, cloudSummary, parseFeedComment, titleFrom, type WorkflowRun } from './cloudFeed'
import { parseBlock } from './sse'
import { PRESETS, presetById } from './presets'
import { buildTimeline, resultText, toolIcon } from './timeline'
import type { FeedEvent, StreamEvent } from './types'

let seq = 0
function event(data: StreamEvent): FeedEvent {
  return { seq: seq++, at: 1_700_000_000 + seq, data }
}

describe('buildTimeline', () => {
  it('pairs tool calls with their results and keeps the order', () => {
    const items = buildTimeline([
      event({ type: 'factory', subtype: 'prompt', text: 'fix it' }),
      event({ type: 'system', subtype: 'init', cwd: '/repo', model: 'opus' }),
      event({
        type: 'assistant',
        message: {
          content: [
            { type: 'text', text: 'Looking.' },
            { type: 'tool_use', id: 't1', name: 'Bash', input: { command: 'npm test' } },
          ],
        },
      }),
      event({
        type: 'user',
        message: { content: [{ type: 'tool_result', tool_use_id: 't1', content: [{ type: 'text', text: '2 failed' }], is_error: true }] },
      }),
      event({ type: 'factory', subtype: 'stderr', text: 'warn 1' }),
      event({ type: 'factory', subtype: 'stderr', text: 'warn 2' }),
      event({ type: 'result', subtype: 'success', result: 'Fixed.', total_cost_usd: 0.02, num_turns: 3, duration_ms: 4000 }),
      event({ type: 'factory', subtype: 'exit', code: 0, status: 'done' }),
    ])
    expect(items.map((item) => item.kind)).toEqual(['prompt', 'start', 'text', 'tool', 'log', 'result', 'exit'])
    const tool = items[3]
    expect(tool.kind === 'tool' && tool.target).toBe('npm test')
    expect(tool.kind === 'tool' && tool.output).toBe('2 failed')
    expect(tool.kind === 'tool' && tool.isError).toBe(true)
    const log = items[4]
    expect(log.kind === 'log' && log.lines).toEqual(['warn 1', 'warn 2'])
    expect(items[1].kind === 'start' && items[1].text).toBe('Claude Code started in /repo with opus')
  })

  it('leaves a tool without a result open', () => {
    const items = buildTimeline([
      event({ type: 'assistant', message: { content: [{ type: 'tool_use', id: 'x', name: 'Read', input: { file_path: 'a.ts' } }] } }),
    ])
    expect(items[0].kind === 'tool' && items[0].output).toBeNull()
  })

  it('shows retries, blocked actions and the blocked count', () => {
    const items = buildTimeline([
      event({ type: 'system', subtype: 'api_retry', attempt: 1, max_retries: 5 }),
      event({ type: 'system', subtype: 'permission_denied', tool_name: 'Bash' }),
      event({ type: 'result', subtype: 'success', result: 'ok', permission_denials: [{}, {}] }),
    ])
    expect(items.map((item) => item.kind)).toEqual(['notice', 'notice', 'result'])
    expect(items[1].kind === 'notice' && items[1].text).toContain('Bash')
    expect(items[2].kind === 'result' && items[2].blocked).toBe(2)
  })

  it('ignores event types it does not know', () => {
    expect(buildTimeline([event({ type: 'rate_limit_event' })])).toEqual([])
  })
})

describe('helpers', () => {
  it('turns tool results into text', () => {
    expect(resultText('plain')).toBe('plain')
    expect(resultText([{ type: 'text', text: 'a' }, { type: 'image' }])).toBe('a\n[image]')
  })

  it('picks tool icons', () => {
    expect(toolIcon('Edit')).toBe('pencil')
    expect(toolIcon('mcp__something')).toBe('tool')
  })

  it('parses SSE blocks and skips comments', () => {
    expect(parseBlock('event: agent\ndata: {"a":1}')).toEqual({ event: 'agent', data: '{"a":1}' })
    expect(parseBlock(': keep-alive')).toBeNull()
  })
})

describe('cloud feed', () => {
  const feedJson = {
    id: 'abc123',
    title: 'Fix the API',
    prompt: 'Fix the API',
    repo: 'me/api',
    mode: 'bypassPermissions',
    model: '',
    preset: '',
    status: 'running',
    run_id: 7,
    run_url: 'https://github.com/me/x/actions/runs/7',
    started_at: 1_700_000_000,
    updated_at: 1_700_000_100,
    session_id: 's',
    cost_usd: 0,
    turns: 0,
    result: '',
    dropped: 0,
    events: [],
  }
  const body = `<!-- ai-factory:abc123 -->\n**Fix the API** · running\n\n<details><summary>Live feed</summary>\n\n\`\`\`json\n${JSON.stringify(feedJson)}\n\`\`\`\n</details>\n`

  const run = (status: string, conclusion: string | null): WorkflowRun => ({
    id: 7,
    display_title: 'Fix the API [abc123]',
    status,
    conclusion,
    created_at: '2026-12-21T10:00:00Z',
    updated_at: '2026-12-21T10:05:00Z',
    html_url: 'https://github.com/me/x/actions/runs/7',
  })

  it('reads the JSON inside a feed comment', () => {
    const feed = parseFeedComment({ id: 99, body })
    expect(feed?.commentId).toBe(99)
    expect(feed?.repo).toBe('me/api')
    expect(parseFeedComment({ id: 1, body: 'just a comment' })).toBeNull()
  })

  it('finds the agent id in the run title', () => {
    expect(agentIdFromRunTitle('Fix the API [abc123]')).toBe('abc123')
    expect(agentIdFromRunTitle('Some other run')).toBeNull()
  })

  it('trusts the run once it has completed', () => {
    const feed = parseFeedComment({ id: 99, body })!
    expect(cloudStatus(run('completed', 'cancelled'), feed)).toBe('stopped')
    expect(cloudStatus(run('completed', 'failure'), feed)).toBe('failed')
    expect(cloudStatus(run('in_progress', null), feed)).toBe('running')
    expect(cloudStatus(run('queued', null), undefined)).toBe('queued')
    expect(cloudStatus(undefined, undefined)).toBe('queued')
  })

  it('builds a summary from a pending start before GitHub lists the run', () => {
    const summary = cloudSummary('abc123', undefined, undefined, { id: 'abc123', prompt: 'Write docs\nmore', repo: '', preset: 'docs-writer', createdAt: 5 })
    expect(summary.title).toBe('Write docs')
    expect(summary.status).toBe('queued')
    expect(summary.key).toBe('cloud:abc123')
    expect(summary.canFollowUp).toBe(false)
    expect(summary.preset).toBe('docs-writer')
  })

  it('shortens long titles', () => {
    expect(titleFrom('x'.repeat(200)).length).toBe(80)
  })
})

describe('ready agents', () => {
  it('have unique ids and read-only agents block edits', () => {
    expect(new Set(PRESETS.map((preset) => preset.id)).size).toBe(PRESETS.length)
    expect(presetById('code-reviewer').disallowedTools).toContain('Edit')
    expect(presetById('explainer').disallowedTools).toContain('Write')
    expect(presetById('no-such-agent').id).toBe('')
  })
})
