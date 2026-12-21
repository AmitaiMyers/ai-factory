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

Agents can only work in folders under your home folder. To change that, edit `root` in
`~/.ai-factory/config.json` and start the runner again.

Already on the computer? Open the "On this computer" link it prints, and you're done for this device.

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
your computer is off.

### 3a. Give the workflow your Claude token

On your computer:

```bash
claude setup-token
```

Copy the token it prints, then save it as a repository secret (it never goes in the code):

```bash
gh secret set CLAUDE_CODE_OAUTH_TOKEN --repo AmitaiMyers/ai-factory
```

(Or on GitHub: repo **Settings → Secrets and variables → Actions → New repository secret**.)

### 3b. Give the dashboard a GitHub token

On GitHub: **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**

- Repository access: **Only select repositories → ai-factory**
- Permissions: **Actions: Read and write**, **Issues: Read-only** (Metadata is added automatically)
- Expiration: your choice

In the dashboard, open **Settings → Cloud**, paste the token, and tap **Test connection**.
Do this on each device you use. The token stays on that device only.

### 3c. Optional: let cloud agents work in your other repositories

To start a cloud agent in another repo (and let it push a branch and open a pull request), make a second
fine-grained token with access to those repos and **Contents: Read and write** and
**Pull requests: Read and write**, then save it as the `AGENT_GH_TOKEN` secret:

```bash
gh secret set AGENT_GH_TOKEN --repo AmitaiMyers/ai-factory
```

Without it, cloud agents can still work in this repo or in an empty folder.

## 4. The hosted dashboard (GitHub Pages)

The dashboard is also published at **https://amitaimyers.github.io/ai-factory/** by the
"Dashboard to GitHub Pages" workflow, so you can open it even when your computer is off.

GitHub only serves Pages from a **private** repository on a paid plan (Pro, Team or Enterprise).
If Pages isn't on, you have two choices:

- Use the copy the runner serves at your Tailscale address (works today; needs the computer on).
- Or turn Pages on: repo **Settings → Pages → Source: GitHub Actions** (needs a paid plan for a private repo),
  then run the workflow once from the **Actions** tab.

Don't make the repository public: the agent feed issue holds your prompts and the agents' output.

If you use the Pages dashboard with your computer, its pairing link is the second one the runner prints.

---

## How it works

```
iPhone / computer ──HTTPS──▶ Tailscale ──▶ runner (FastAPI, 127.0.0.1:8787) ──▶ claude -p --output-format stream-json
       │
       └──HTTPS──▶ GitHub API ──▶ workflow_dispatch ──▶ Actions job ──▶ cloud/run_agent.py ──▶ claude -p …
                        ▲                                                       │
                        └──────────── feed comment on the "agent feed" issue ◀──┘ (updated every 8 s)
```

- **Computer agents** stream every Claude Code event live over Server-Sent Events. History is kept in
  `~/.ai-factory/agents/`. When an agent finishes you can send it a follow-up; it continues the same
  Claude session (`--resume`).
- **Cloud agents** are runs of `.github/workflows/agent.yml`. The dashboard polls the run and its feed
  comment. The full event log is saved as an artifact on the run for 30 days.

## Troubleshooting

| You see | Do this |
| --- | --- |
| "Can't reach your computer" | Is `runner/start.py` running? Is Tailscale on, on both devices? Did you run `tailscale serve --bg 8787`? |
| "Your computer rejected the token" | Pair again with the QR code, or check the token in Settings. |
| Cloud agent fails right away | Open the GitHub run. Most often the `CLAUDE_CODE_OAUTH_TOKEN` secret is missing or expired: run `claude setup-token` again. |
| "GitHub can't find the repository" | The dashboard token needs access to `ai-factory`, with Actions read/write and Issues read. |
| Computer agent stops at a command | "Edit files" mode skips commands that need approval. Pick "Auto" or "Full access" under Options. |
