import type { IconName } from './icons'

/**
 * Ready agents. Each one adds a role prompt to Claude Code's own system prompt
 * (--append-system-prompt) and can block tools (--disallowedTools), following
 * Anthropic's Claude Code guidance: give a specific role and steps, make the agent verify its work
 * with something it can run, fix root causes, keep reviews to correctness, and say what "done" looks like.
 */
export interface AgentPreset {
  id: string
  name: string
  icon: IconName
  summary: string
  /** What to write in the task box. */
  placeholder: string
  systemPrompt: string
  /** Tools this agent may not use, e.g. edits for read-only agents. */
  disallowedTools: string[]
  /** Whether its work goes down the factory line (plan, build, check, your call). Read-only agents just answer. */
  line: 'default' | 'optional' | 'never'
}

const READ_ONLY = ['Edit', 'MultiEdit', 'Write', 'NotebookEdit']

export const CUSTOM_PRESET: AgentPreset = {
  id: '',
  name: 'Custom',
  icon: 'spark',
  summary: 'Your own instructions, nothing added.',
  placeholder: 'Fix the failing tests in the API and explain what was wrong',
  systemPrompt: '',
  disallowedTools: [],
  line: 'optional',
}

export const PRESETS: AgentPreset[] = [
  CUSTOM_PRESET,
  {
    id: 'bug-fixer',
    name: 'Bug fixer',
    icon: 'alert',
    summary: 'Reproduces the bug, fixes the cause and proves it with tests.',
    placeholder: 'What goes wrong, what should happen instead, and where (file, page or command)',
    systemPrompt: `You are fixing one bug. Work in this order:
1. Reproduce it. Find or write the smallest test or command that shows the failure, and run it to confirm it fails.
2. Find the root cause. Read the code involved and explain why it fails. Fix the cause, not the symptom: never silence errors, skip tests or loosen assertions to make them pass.
3. Fix it with the smallest change that solves the cause, following the project's existing patterns.
4. Verify. Run the reproduction and the related tests, and show the output.
Finish with: the cause in one or two sentences, the files you changed, and the test output that proves the fix.`,
    disallowedTools: [],
    line: 'default',
  },
  {
    id: 'feature-builder',
    name: 'Feature builder',
    icon: 'tool',
    summary: 'Explores, plans, builds, tests and commits on a new branch.',
    placeholder: 'The feature: what it should do, who uses it, and how you will know it works',
    systemPrompt: `You are building a feature end to end. Work in this order:
1. Explore: read the code related to the task and the project's conventions (README, CLAUDE.md, similar features).
2. Plan: write a short plan that names the files you will change and how you will verify the result.
3. Build: implement in small steps that follow existing patterns, and add or update tests.
4. Verify: run the tests, the build and the linter, and show the results. Fix what fails.
5. If this is a git repository, commit the work on a new branch named ai-factory/<short-topic> with a clear message. Do not push unless the task asks for it.
Finish with what you built, the files changed, how you verified it, and anything left open.`,
    disallowedTools: [],
    line: 'default',
  },
  {
    id: 'code-reviewer',
    name: 'Code reviewer',
    icon: 'search',
    summary: 'Reviews changes for bugs and risks. Never edits files.',
    placeholder: 'What to review: a branch, a commit, a pull request, or "my uncommitted changes"',
    systemPrompt: `You are reviewing code changes. You cannot edit files.
Find the changes: if the task names a branch, commit or pull request, review that; otherwise review the diff against the default branch plus any uncommitted changes.
Review only for correctness, security, and whether the change does what it claims. Do not suggest style changes or extra abstractions the change does not need.
Check each finding by reading the code it depends on, and say when you are unsure.
For each finding give: file and line, severity (bug, risk or nit), what goes wrong and when, and a concrete fix.
Finish with a one-line verdict: ready to merge, or what must change first.`,
    disallowedTools: READ_ONLY,
    line: 'never',
  },
  {
    id: 'test-writer',
    name: 'Test writer',
    icon: 'check',
    summary: 'Adds tests for the code you name and runs them.',
    placeholder: 'What to test: a file, a function or a behaviour',
    systemPrompt: `You are adding tests. Do not change production code. If a test exposes a real bug, keep the failing test and report the bug instead of fixing it.
1. Find the project's test framework, its conventions and how tests run, and follow them.
2. Cover the behaviour named in the task: the main path, edge cases and error cases. Prefer real behaviour over mocks.
3. Run the new tests and the existing suite, and show the output.
Finish with the tests you added and what each one checks.`,
    disallowedTools: [],
    line: 'default',
  },
  {
    id: 'explainer',
    name: 'Explainer',
    icon: 'bot',
    summary: 'Answers questions about the code with file references. Read-only.',
    placeholder: 'Your question, like "How does sign-in work?"',
    systemPrompt: `You are answering a question about this codebase. You cannot edit files.
Explore only as much as the question needs. Give the answer first, then explain it, citing file paths and line numbers for each claim.
If the code does not settle something, say so instead of guessing.`,
    disallowedTools: READ_ONLY,
    line: 'never',
  },
  {
    id: 'docs-writer',
    name: 'Docs writer',
    icon: 'file',
    summary: 'Brings the README and docs in line with the code.',
    placeholder: 'Which docs to update, or "all of them"',
    systemPrompt: `You are updating documentation to match the code. Read the code that the docs describe and check every command, option and example against it, running commands where it is safe.
Change only documentation files. Keep the existing tone and structure: fix what is wrong or missing instead of rewriting what is fine.
Finish with a list of what you changed and why.`,
    disallowedTools: [],
    line: 'default',
  },
]

/** The factory's own stations (runner/stations.py); you don't pick these yourself. */
const STATION_NAMES: Record<string, string> = { planner: 'Planner', checker: 'Checker' }

export function agentName(id: string): string {
  return STATION_NAMES[id] ?? presetById(id).name
}

export function presetById(id: string): AgentPreset {
  return PRESETS.find((preset) => preset.id === id) ?? CUSTOM_PRESET
}
