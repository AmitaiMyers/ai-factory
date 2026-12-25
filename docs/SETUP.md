# Setup guide

About 15 minutes, once. After that you only open the dashboard.

You need: Claude Code installed and signed in on your computer (`claude` works in a terminal),
Python 3.10+, Node 18+ (only to build the dashboard the runner serves), and git.

---

## 1. Run the runner on your computer

```bash
git clone https://github.com/AmitaiMyers/ai-factory.git
cd ai-factory
python3 runner/start.py          # Windows: py runner\start.py
```

The first run installs the Python packages into `runner/.venv`, builds the dashboard, and
creates `~/.ai-factory/config.json` with a random token. It then prints a pairing link and a QR code.

Leave it running in a terminal tab. Stop it with Ctrl+C (running agents are stopped too).

If it says Claude Code isn't installed, install it with Anthropic's installer, then open a new terminal,
run `claude` once to sign in, and start the runner again:

```powershell
irm https://claude.ai/install.ps1 | iex          # Windows PowerShell
```

```bash
curl -fsSL https://claude.ai/install.sh | bash   # macOS and Linux
```

The runner also finds Claude Code where that installer puts it (`%USERPROFILE%\.local\bin\claude.exe` on
Windows, `~/.local/bin/claude` on macOS and Linux), even when that folder isn't on your PATH.

Agents can only work in folders under one root folder, your home folder by default. If your projects live
elsewhere, start the runner once with `--root`; it's saved in `~/.ai-factory/config.json` for next time:

```powershell
py runner\start.py --root C:\code
```

Already on the computer? Open the "On this computer" link it prints, and you're done for this device.
It opens the hosted dashboard and pairs it with the runner at `127.0.0.1`, so it needs neither Tailscale nor Node.
If the browser asks whether the page may reach apps or devices on your computer or local network, allow it:
that is the dashboard talking to the runner.

On Windows, `claude` can be the native `claude.exe` or npm's `claude.cmd`; the runner finds either.

### Updating

Stop the runner with Ctrl+C, then in the ai-factory folder:

```powershell
git pull
py runner\start.py          # macOS and Linux: python3 runner/start.py
```

Your paired devices, settings and history stay. If Node is installed, the runner also rebuilds the dashboard it
serves whenever its code changed.

## 2. Reach it from your iPhone with Tailscale

Tailscale makes a private network between your own devices, so the runner is never on the public internet.

1. Install Tailscale on the computer (https://tailscale.com/download) and on the iPhone (App Store),
   and sign in with the same account on both.
2. In the Tailscale admin console, open **DNS** and turn on **MagicDNS** and **HTTPS Certificates**.
   The dashboard needs HTTPS to talk to the runner.
3. On the computer, run once (it keeps running in the background, also after restarts):

   ```bash
   tailscale serve --bg 8787
   ```

4. Run `python3 runner/start.py` again. It now prints a QR code for your Tailscale address.
   Scan it with the iPhone camera: the dashboard opens and pairs itself.
5. In Safari, tap **Share → Add to Home Screen** to get the app icon.

If you lose a device, run `python3 runner/start.py --new-token` and pair your other devices again.

## 3. Turn on cloud agents (GitHub Actions)

Cloud agents run on GitHub's machines with your Claude subscription, so they keep going when
your computer is off. They run in your **private** repo `AmitaiMyers/ai-factory-agents`, so their
prompts, output and logs stay private (the dashboard repo is public for free GitHub Pages).

### 3a. Give the workflow your Claude token

On your computer:

```bash
claude setup-token
```

Copy the token it prints, then save it as a repository secret (it never goes in the code):

```bash
gh secret set CLAUDE_CODE_OAUTH_TOKEN --repo AmitaiMyers/ai-factory-agents
```

(Or on GitHub: open ai-factory-agents, then **Settings → Secrets and variables → Actions → New repository secret**.)

### 3b. Give the dashboard a GitHub token

On GitHub: **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**

- Repository access: **Only select repositories → ai-factory-agents**
- Permissions: **Actions: Read and write**, **Issues: Read-only** (Metadata is added automatically)
- Expiration: your choice

In the dashboard, open **Settings → Cloud**, paste the token, and tap **Test connection**.
Do this on each device you use. The token stays on that device only.

### 3c. Optional: let cloud agents work in your other repositories

To start a cloud agent in another repo (and let it push a branch and open a pull request), make a second
fine-grained token with access to those repos and **Contents: Read and write** and
**Pull requests: Read and write**, then save it as the `AGENT_GH_TOKEN` secret:

```bash
gh secret set AGENT_GH_TOKEN --repo AmitaiMyers/ai-factory-agents
```

Without it, cloud agents can still work in public repos or in an empty folder.

## 4. The hosted dashboard (GitHub Pages)

The dashboard is published at **https://amitaimyers.github.io/ai-factory/** by the
"Dashboard to GitHub Pages" workflow, so you can open it even when your computer is off.
The runner also serves the same dashboard at your Tailscale address.

The dashboard code is public and holds no secrets: your tokens stay on each device.
If you use the Pages dashboard with your computer, its pairing link is the second one the runner prints.

## What it costs

Nothing beyond your Claude plan:

- **Claude:** every agent uses your Claude subscription (your login on the computer, `CLAUDE_CODE_OAUTH_TOKEN`
  in the cloud), never the paid API. Agents share your plan's usage limits, so several at once use them up faster.
- **GitHub:** Pages and Actions on the public dashboard repo are free. The private agents repo gets the free
  Actions minutes of your GitHub plan (2,000 a month on Free). Without a payment method and a spending budget,
  GitHub stops jobs at that limit instead of charging. Each cloud agent stops after 2 hours at most.
- **Tailscale:** the Personal plan is free.

The dashboard shows turns and time, not dollars: Claude Code's dollar figures are estimates of API prices,
not charges on a subscription.

## Ready agents

The New work screen offers ready agents. Each adds a role prompt to Claude Code (`--append-system-prompt`)
written from Anthropic's Claude Code best practices: a specific role and steps, a check the agent must run to
prove its work, root-cause fixes, and a clear finish.

| Agent | What it does | Can edit files |
| --- | --- | --- |
| Bug fixer | Reproduces the bug, fixes the cause, proves it with tests | Yes |
| Feature builder | Explores, plans, builds, tests, commits on an `ai-factory/…` branch | Yes |
| Code reviewer | Reviews changes for bugs and risks only | No |
| Test writer | Adds tests and runs them; reports bugs instead of fixing them | Tests only |
| Explainer | Answers questions about the code with file references | No |
| Docs writer | Brings docs in line with the code | Docs only |

On the computer, agents start in **Auto** mode, which Anthropic recommends for unattended runs: Claude Code
checks each action and blocks risky ones. In the cloud they start in **Full access**, because each runs on a
fresh GitHub machine that is deleted afterwards. The prompts live in `dashboard/src/lib/presets.ts`.

---

## How it works

```
iPhone / computer ──HTTPS──▶ Tailscale ──▶ runner (FastAPI, 127.0.0.1:8787) ──▶ claude -p --output-format stream-json
       │
       └──HTTPS──▶ GitHub API ──▶ workflow_dispatch (private ai-factory-agents) ──▶ cloud/run_agent.py ──▶ claude -p …
                        ▲                                                       │
                        └──────────── feed comment on the "agent feed" issue ◀──┘ (updated every 8 s)
```

- **Computer agents** stream every Claude Code event live over Server-Sent Events. History is kept in
  `~/.ai-factory/agents/`. When an agent finishes you can send it a follow-up; it continues the same
  Claude session (`--resume`).
- **Cloud agents** are runs of `.github/workflows/agent.yml` in the private `ai-factory-agents` repo, which
  uses `cloud/run_agent.py` from this repo. The dashboard polls the run and its feed comment. The full event log
  is saved as an artifact on the run for 30 days.
- **Stopping** a computer agent sends Ctrl+C first, so Claude Code ends its turn cleanly and you can send a
  follow-up later. If it hasn't stopped after 10 seconds, the runner force-stops it.

## Troubleshooting

| You see | Do this |
| --- | --- |
| "Can't reach your computer" | Is `runner/start.py` running? Is Tailscale on, on both devices? Did you run `tailscale serve --bg 8787`? |
| "Your computer rejected the token" | Pair again with the QR code, or check the token in Settings. |
| Cloud agent fails right away | Open the GitHub run. Most often the `CLAUDE_CODE_OAUTH_TOKEN` secret is missing or expired: run `claude setup-token` again. |
| "GitHub can't find the repository" | The dashboard token needs access to `ai-factory-agents`, with Actions read/write and Issues read, and Settings → Cloud must say `AmitaiMyers/ai-factory-agents`. |
| "actions were blocked by the permission setting" | Auto or Edit files blocked a command. Pick "Full access" under Options if you trust the task. |
