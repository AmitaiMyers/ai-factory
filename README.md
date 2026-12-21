# AI Factory

One dashboard, on your iPhone and your computer, to start Claude Code agents and watch live what
each one is doing. Agents run on your own computer or in the cloud on GitHub Actions.

- **Dashboard** (`dashboard/`): a Vue 3 PWA. Install it on the iPhone home screen.
- **Runner** (`runner/`): a small FastAPI service on your computer that starts `claude -p` in
  headless mode and streams its events live. Reached privately over Tailscale, protected by a token.
- **Cloud agents** (`.github/workflows/agent.yml` + `cloud/run_agent.py`): each agent is one Actions run on
  your Claude subscription token, with a live feed the dashboard reads.

Start here: **[docs/SETUP.md](docs/SETUP.md)**. The design system is in [DESIGN.md](DESIGN.md).

## Quick start

```bash
python3 runner/start.py
```

Then scan the QR code it prints with your phone.

## What you can do

- Start an agent with a prompt, on your computer (pick the folder) or in the cloud (optionally pick a repo).
- Watch it live: Claude's messages, every tool call with its input and output, cost and turns.
- Stop it, or send a computer agent a follow-up to keep going in the same session.
- Choose the permission mode per agent: Edit files (default on the computer), Auto, Full access
  (default in the cloud, where the machine is thrown away), or Plan only.

## Develop

```bash
# runner + cloud tests
python3 -m venv .venv && .venv/bin/pip install -r runner/requirements-dev.txt
.venv/bin/python -m pytest runner/tests cloud/tests

# dashboard
cd dashboard && npm ci
npm run dev      # http://localhost:5173, talks to a runner on 127.0.0.1:8787
npm test
npm run build
```

Tokens and secrets never go in this repository: the runner token lives in `~/.ai-factory/config.json`,
the GitHub token in the browser's storage on each device, and the Claude token in an Actions secret.
