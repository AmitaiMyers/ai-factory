#!/usr/bin/env python3
"""One command to install and run the AI Factory runner on your computer:

    python3 runner/start.py

First run: creates runner/.venv, installs the Python packages, builds the dashboard
(if Node is installed), creates ~/.ai-factory/config.json with a random token, then
prints a pairing link and QR code for your phone.

Options:
    --new-token   make a new token (every paired device must pair again)
    --rebuild     rebuild the dashboard that the runner serves
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

RUNNER_DIR = Path(__file__).resolve().parent
REPO_DIR = RUNNER_DIR.parent
VENV_DIR = RUNNER_DIR / ".venv"
REQUIREMENTS = RUNNER_DIR / "requirements.txt"
REQUIREMENTS_STAMP = VENV_DIR / ".requirements.sha256"
DASHBOARD_DIR = REPO_DIR / "dashboard"
PAGES_URL = "https://amitaimyers.github.io/ai-factory/"
TAILSCALE_PATHS = (
    "tailscale",
    "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
    r"C:\Program Files\Tailscale\tailscale.exe",
)
# On Windows, prefer the native claude.exe; an npm install gives claude.cmd. The bare name can match
# npm's extensionless shell script, which Windows can't run.
CLAUDE_NAMES = ("claude.exe", "claude.cmd", "claude") if sys.platform == "win32" else ("claude",)


def venv_python() -> Path:
    scripts = "Scripts" if sys.platform == "win32" else "bin"
    name = "python.exe" if sys.platform == "win32" else "python"
    return VENV_DIR / scripts / name


def ensure_venv() -> None:
    wanted = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    if REQUIREMENTS_STAMP.exists() and REQUIREMENTS_STAMP.read_text() == wanted:
        return
    print("Installing the runner's Python packages (first run only)…")
    if not venv_python().exists():
        venv.create(VENV_DIR, with_pip=True)
    subprocess.run([str(venv_python()), "-m", "pip", "install", "-q", "-r", str(REQUIREMENTS)], check=True)
    REQUIREMENTS_STAMP.write_text(wanted)


def ensure_dashboard(rebuild: bool) -> None:
    dist = DASHBOARD_DIR / "dist"
    if dist.is_dir() and not rebuild:
        return
    npm = shutil.which("npm")
    if npm is None:
        print("Node.js isn't installed, so the runner won't serve the dashboard itself.")
        print(f"Use the hosted dashboard instead: {PAGES_URL}\n")
        return
    print("Building the dashboard (first run only)…")
    subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=DASHBOARD_DIR, check=True)
    subprocess.run([npm, "run", "build"], cwd=DASHBOARD_DIR, check=True)


def find_tailscale() -> str | None:
    for candidate in TAILSCALE_PATHS:
        found = shutil.which(candidate)
        if found:
            return found
    return None


def tailscale_url(tailscale: str) -> str | None:
    """The https address Tailscale gives this computer, like https://my-mac.tail1234.ts.net"""
    # Tailscale prints UTF-8; the Windows default code page (e.g. Hebrew) can't decode every device name.
    result = subprocess.run([tailscale, "status", "--json"], capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        return None
    status = json.loads(result.stdout)
    dns_name = status["Self"]["DNSName"].rstrip(".")
    return f"https://{dns_name}" if dns_name else None


def print_pairing(config, claude_version: str) -> None:
    import qrcode  # installed in the venv

    tailscale = find_tailscale()
    url = tailscale_url(tailscale) if tailscale else None
    local_url = f"http://127.0.0.1:{config.port}"
    print("\n=== AI Factory runner ===")
    print(f"Claude Code: {claude_version}")
    print(f"Agents can work in folders under: {config.root}")
    print(f"Listening on {local_url}")
    # The hosted dashboard can reach 127.0.0.1 directly, so this works without Tailscale or Node.
    print(f"On this computer, open: {PAGES_URL}#/pair?runner={local_url}&token={config.token}")
    if url is None:
        print("\nTailscale isn't running, so your phone can't reach this runner yet.")
        print("Install Tailscale, sign in, then run this command again. See docs/SETUP.md.\n")
        return
    pair_link = f"{url}/#/pair?runner={url}&token={config.token}"
    pages_link = f"{PAGES_URL}#/pair?runner={url}&token={config.token}"
    print(f"\nTo reach it from your phone, run this once (it keeps running in the background):")
    print(f"    {tailscale} serve --bg {config.port}")
    print("\nThen scan this QR code with your iPhone camera to pair it:\n")
    code = qrcode.QRCode(border=1)
    code.add_data(pair_link)
    code.print_ascii(invert=True)
    print(f"\nPairing link (runner-hosted dashboard): {pair_link}")
    print(f"Pairing link (GitHub Pages dashboard):  {pages_link}")
    print("Keep these links private: they contain your runner token.\n")


def find_claude() -> str | None:
    for name in CLAUDE_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def claude_version(claude_path: str) -> str:
    result = subprocess.run(
        [claude_path, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", check=True
    )
    return result.stdout.strip()


def serve(new_token: bool) -> None:
    sys.path.insert(0, str(RUNNER_DIR))
    import uvicorn

    from agents import AgentStore
    from config import load_or_create_config, rotate_token
    from server import create_app

    claude_path = find_claude()
    if claude_path is None:
        sys.exit("Claude Code isn't installed or isn't on your PATH. Install it, run `claude` once to sign in, then try again.")

    config = load_or_create_config()
    if new_token:
        config = rotate_token(config)
        print("Made a new token. Pair your devices again with the new link.")
    version = claude_version(claude_path)
    store = AgentStore(config.agents_dir, claude_path)
    app = create_app(config, store, version)
    print_pairing(config, version)
    uvicorn.run(app, host="127.0.0.1", port=config.port, log_level="warning")
    store.stop_all()


def main() -> None:
    assert sys.version_info >= (3, 10), "The runner needs Python 3.10 or newer."
    # The QR code and links use characters a Windows code page may lack when output is redirected.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = set(sys.argv[1:])
    if "--serve" in args:
        serve(new_token="--new-token" in args)
        return
    ensure_venv()
    ensure_dashboard(rebuild="--rebuild" in args)
    forwarded = [arg for arg in sys.argv[1:] if arg != "--rebuild"]
    os.chdir(RUNNER_DIR)
    completed = subprocess.run([str(venv_python()), str(Path(__file__).resolve()), "--serve", *forwarded])
    sys.exit(completed.returncode)


if __name__ == "__main__":
    main()
