import { describe, expect, it } from 'vitest'
import { addRule, missesFor, parseCriteria, promptWithCriteria, routeOf, scoresFor, stepStates, workItems } from './jobs'
import type { AgentSummary, Job, JobStage } from './types'

function job(stage: JobStage, fields: Partial<Job> = {}, preset = 'bug-fixer'): Job {
  return {
    id: stage,
    title: stage,
    setup: {
      prompt: 'x', cwd: '/w', preset, role_prompt: '', disallowed_tools: [], permission_mode: 'auto', model: '',
      criteria: [], check_command: '', auto_fixes: 1, needs_judgment: null, is_ready: null,
    },
    stage,
    created_at: 1,
    updated_at: 1,
    plan: '',
    agent_version: 1,
    planner_id: 'p',
    builder_id: '',
    checker_id: '',
    checks: [],
    problems: [],
    fixes_used: 0,
    send_backs: [],
    stuck_stage: '',
    error: '',
    history: [],
    agent_id: '',
    activity: '',
    ...fields,
  }
}

describe('the factory line', () => {
  it('shows where a job is, including where it got stuck', () => {
    expect(stepStates(job('idea'))).toEqual(['todo', 'todo', 'todo', 'todo'])
    expect(stepStates(job('building'))).toEqual(['done', 'working', 'todo', 'todo'])
    expect(stepStates(job('plan_ready'))).toEqual(['waiting', 'todo', 'todo', 'todo'])
    expect(stepStates(job('building', { planner_id: '' }))).toEqual(['skipped', 'working', 'todo', 'todo'])
    expect(stepStates(job('stuck', { stuck_stage: 'checking' }))).toEqual(['done', 'done', 'problem', 'todo'])
    const failed = job('decide', { checks: [{ text: 'a', result: 'not_met', evidence: '' }] })
    expect(stepStates(failed)).toEqual(['done', 'done', 'problem', 'waiting'])
    expect(stepStates(job('accepted'))).toEqual(['done', 'done', 'done', 'done'])
  })

  it('puts what needs you first, then the newest', () => {
    const agent = { key: 'cloud:a', where: 'cloud', status: 'running', createdAt: 9000 } as AgentSummary
    const items = workItems([job('accepted', { created_at: 8 }), job('decide', { created_at: 2 })], [agent])
    expect(items.map((item) => [item.key, item.group])).toEqual([
      ['job:decide', 'needs-you'],
      ['cloud:a', 'working'],
      ['job:accepted', 'done'],
    ])
  })

  it('routes an idea by the two checkpoints', () => {
    expect(routeOf(null, true)).toBe('unsorted')
    expect(routeOf(true, true)).toBe('build')
    expect(routeOf(true, false)).toBe('later')
    expect(routeOf(false, true)).toBe('script')
    expect(routeOf(false, false)).toBe('backlog')
  })
})

describe('the done-when list', () => {
  it('reads one item per line, with or without list markers', () => {
    expect(parseCriteria('- a\n\n2. b\n  * c \nd-e')).toEqual(['a', 'b', 'c', 'd-e'])
  })

  it('leaves a prompt without a list alone', () => {
    expect(promptWithCriteria('do it', [])).toBe('do it')
    expect(promptWithCriteria('do it', ['a', 'b'])).toContain('Done when:\n1. a\n2. b')
  })
})

describe('scores', () => {
  it('counts first-time accepts per version and keeps what you sent back', () => {
    const jobs = [
      job('accepted'),
      job('accepted', { send_backs: ['no tests'] }),
      job('building', { send_backs: ['wrong file'], agent_version: 2 }),
      job('building'),
      job('accepted', {}, 'docs-writer'),
    ]
    expect(scoresFor('bug-fixer', jobs)).toEqual([
      { version: 2, judged: 1, firstTime: 0 },
      { version: 1, judged: 2, firstTime: 1 },
    ])
    expect(missesFor('bug-fixer', jobs).map((miss) => miss.note)).toEqual(['no tests', 'wrong file'])
  })

  it('adds a rule as one line', () => {
    expect(addRule('', 'run\n the tests ')).toBe('- run the tests')
    expect(addRule('- a\n', 'b')).toBe('- a\n- b')
  })
})
