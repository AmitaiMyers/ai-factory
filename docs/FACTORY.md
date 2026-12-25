# The factory line

The structure follows Anthropic's guide
[How Anthropic's engineers turn ideas into AI agents](https://claude.com/blog/how-anthropics-engineers-turn-ideas-into-ai-agents),
cut down from a company process to one person with one Claude subscription.

```
idea ──▶ plan ──▶ you approve ──▶ build ──▶ check ──▶ your call ──▶ accepted
                                    ▲          │          │
                                    └──────────┴──────────┘
                              automatic fixes      sent back with a reason
```

The line runs on your computer and carries on with every dashboard closed. Cloud agents still run on their own.

| Step in the guide | In the factory |
| --- | --- |
| Prioritize: is it agent-shaped, is it ready | An idea has two questions. The answers sort it into Build it, Later, Make it a script or Backlog. |
| Discover and design | The **planner** reads the code (it can't edit) and drafts the plan and the "done when" list. |
| Agree the acceptance bar before the build | You edit and approve the list. The runner refuses changes to it once the build starts. |
| Use plain code where the steps are fixed | The **check command** (like `npm test`) runs first, without Claude. If it fails, the checker isn't started. |
| Evaluate | A separate **checker**, which can't edit, gathers its own evidence for each item: met, not met or not sure. |
| Fix, within a budget | Clear failures go back to the builder automatically, once by default (0 to 3). Then it's your call. |
| Go or no-go on evidence | Accept, or send back with a reason. The job keeps the whole history. |
| Versioned releases, learn from misses | **Your agents** shows how often each version was right the first time. Your reasons can become house rules, and a change of rules is a new version. |

## Good to know

- **Usage.** A job runs Claude two or three times, plus once or twice more for each fix. For a small thing, pick One agent.
- **One build per folder.** Two jobs can't build or be checked in the same folder at the same time.
- **The check command** runs in your own shell, in the job's folder, exactly as written. The planner may suggest
  one; read it before you approve. It is stopped after 15 minutes.
- **Stopped, failed, or the runner restarted?** The job shows as Stuck with the reason. Try again picks it up at the same step.
- **Accepting changes no files.** It records your decision. Merging or pushing stays with you.
- **Files.** Jobs are in `~/.ai-factory/jobs/`, house rules in `~/.ai-factory/playbook.json`.

## Left out of the guide on purpose

- **A fixed set of test cases run several times each.** It would use up a personal plan's limits. Your own accept and
  send-back decisions are the score instead.
- **Shadow mode, staged rollout, sign-off groups and a value grid.** They serve teams with live customers.
