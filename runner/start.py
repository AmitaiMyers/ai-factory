#!/usr/bin/env python3
"""One command to install and run the AI Factory runner on your computer:

    python3 runner/start.py

First run: creates runner/.venv, installs the Python packages, builds the dashboard
(if Node is installed), creates ~/.ai-factory/config.json with a random token, then
prints a pairing link and QR code for your phone.

Options:
    --root FOLDER  let agents work in folders under FOLDER (saved; default: your home folder)
    --new-token    make a new token (every paired device must pair again)
    --rebuild      rebuild the dashboard that the runner serves, even if it is up to date
"""

import argparse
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
DASHBOARD_STAMP = DASHBOARD_DIR / "dist" / ".source.sha256"
PAGES_URL = "https://amitaimyers.github.io/ai-factory/"
TAILSCALE_PATHS = (
    "tailscale",
    "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
    r"C:\Program Files\Tailscale\tailscale.exe",
)
# On Windows, prefer the native claude.exe; an npm install gives claude.cmd. The bare name can match
# npm's extensionless shell script, which Windows can't run.
CLAUDE_NAMES = ("claude.exe", "claude.cmd", "claude") if sys.platform == "win32" else ("claude",)
# Claude Code's native installer puts it here and doesn't always add it to PATH.
NATIVE_CLAUDE = Path.home() / ".local" / "bin" / ("claude.exe" if sys.platform == "win32" else "claude")
INSTALL_COMMAND = (
    "irm https://claude.ai/install.ps1 | iex" if sys.platform == "win32" else "curl -fsSL https://claude.ai/install.sh | bash"
)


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


def dashboard_fingerprint() -> str:
    """Changes whenever the dashboard's source does, so an update is rebuilt and never served stale."""
    sources = sorted(path for path in (DASHBOARD_DIR / "src").rglob("*") if path.is_file())
    sources += [DASHBOARD_DIR / "package-lock.json", DASHBOARD_DIR / "vite.config.ts", DASHBOARD_DIR / "index.html"]
    digest = hashlib.sha256()
    for path in sources:
        digest.update(path.relative_to(DASHBOARD_DIR).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def ensure_dashboard(rebuild: bool) -> None:
    wanted = dashboard_fingerprint()
    if DASHBOARD_STAMP.exists() and DASHBOARD_STAMP.read_text() == wanted and not rebuild:
        return
    npm = shutil.which("npm")
    if npm is None:
        print("Node.js isn't installed, so the runner won't serve the dashboard itself.")
        print(f"Use the hosted dashboard instead: {PAGES_URL}\n")
        return
    print("Building the dashboard (first run, or after an update)…")
    steps = ([npm, "ci", "--no-audit", "--no-fund"], [npm, "run", "build"])
    if all(subprocess.run(step, cwd=DASHBOARD_DIR).returncode == 0 for step in steps):
        DASHBOARD_STAMP.write_text(wanted)
        return
    # The runner itself is fine, so a failed dashboard build must not keep it from starting.
    print(f"\nThe dashboard didn't build (see above). Use the hosted dashboard for now: {PAGES_URL}\n")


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
    return str(NATIVE_CLAUDE) if NATIVE_CLAUDE.is_file() else None


def claude_version(claude_path: str) -> str:
    result = subprocess.run(
        [claude_path, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", check=True
    )
    return result.stdout.strip()


def serve(new_token: bool, root: str | None) -> None:
    sys.path.insert(0, str(RUNNER_DIR))
    import uvicorn

    from agents import AgentStore
    from config import load_or_create_config, rotate_token, set_root
    from jobs import JobLine
    from playbook import Playbook
    from server import create_app

    claude_path = find_claude()
    if claude_path is None:
        sys.exit(
            "Claude Code isn't installed. Install it with:\n"
            f"    {INSTALL_COMMAND}\n"
            "then open a new terminal, run `claude` once to sign in, and run this again."
        )

    config = load_or_create_config()
    if root is not None:
        config = set_root(config, root)
        print(f"Agents can now work in folders under {config.root} (saved for next time).")
    if new_token:
        config = rotate_token(config)
        print("Made a new token. Pair your devices again with the new link.")
    version = claude_version(claude_path)
    store = AgentStore(config.agents_dir, claude_path)
    playbook = Playbook(config.playbook_path)
    line = JobLine(config.jobs_dir, store, playbook)
    app = create_app(config, store, line, playbook, version)
    print_pairing(config, version)
    uvicorn.run(app, host="127.0.0.1", port=config.port, log_level="warning")
    line.stop_commands()
    store.stop_all()


def main() -> None:
    assert sys.version_info >= (3, 10), "The runner needs Python 3.10 or newer."
    # The QR code and links use characters a Windows code page may lack when output is redirected.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Install and run the AI Factory runner.")
    parser.add_argument("--root", help="let agents work in folders under this folder (saved for next time)")
    parser.add_argument("--new-token", action="store_true", help="make a new token; paired devices must pair again")
    parser.add_argument("--rebuild", action="store_true", help="rebuild the dashboard that the runner serves")
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.serve:
        serve(new_token=args.new_token, root=args.root)
        return
    ensure_venv()
    ensure_dashboard(rebuild=args.rebuild)
    forwarded = [arg for arg in sys.argv[1:] if arg != "--rebuild"]
    os.chdir(RUNNER_DIR)
    completed = subprocess.run([str(venv_python()), str(Path(__file__).resolve()), "--serve", *forwarded])
    sys.exit(completed.returncode)


if __name__ == "__main__":
    main()
