"""Drives the built dashboard in Chrome through the whole factory line, against a real runner and the fake Claude.

    cd dashboard && npm run build && cd ..
    pip install playwright && python runner/tests/e2e_line.py <folder for screenshots>

Runs in GitHub Actions (tests.yml), which has Chrome. It isn't part of the pytest suite.
"""

import os
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import Page, expect, sync_playwright

from conftest import FAKE_CLAUDE  # also puts the runner on the import path

PORT = 8799
PHONE = {"width": 390, "height": 844}
COMPUTER = {"width": 1280, "height": 860}


def start_runner(home: Path, root: Path) -> str:
    """Starts the runner and returns its token."""
    os.environ["AI_FACTORY_HOME"] = str(home)
    from agents import AgentStore
    from config import load_or_create_config, set_root
    from jobs import JobLine
    from playbook import Playbook
    from server import DASHBOARD_DIST, create_app

    assert DASHBOARD_DIST.is_dir(), "build the dashboard first: cd dashboard && npm run build"
    config = set_root(load_or_create_config(), str(root))
    store = AgentStore(config.agents_dir, FAKE_CLAUDE)
    playbook = Playbook(config.playbook_path)
    app = create_app(config, store, JobLine(config.jobs_dir, store, playbook), playbook, "fake 1.0")
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.1)
    return config.token


class Walk:
    def __init__(self, page: Page, shots: Path):
        self.page = page
        self.shots = shots

    def shot(self, name: str) -> None:
        self.page.wait_for_timeout(500)  # let the sheet and toast animations settle
        self.page.screenshot(path=self.shots / f"{name}.png")

    def shot_both(self, name: str) -> None:
        """The same page at phone and computer width, checking nothing spills sideways."""
        for label, size in (("computer", COMPUTER), ("phone", PHONE)):
            self.page.set_viewport_size(size)
            overflow = self.page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert overflow <= 0, f"{name} is {overflow}px too wide at {label} width"
            self.shot(f"{name}-{label}")

    def button(self, name: str):
        return self.page.get_by_role("button", name=name, exact=True)

    def home(self) -> None:
        self.page.goto(f"http://127.0.0.1:{PORT}/#/")

    def new_work(self, agent: str, task: str, bar: str) -> None:
        self.home()
        self.button("New work").click()
        self.page.get_by_text(agent, exact=True).click()
        self.page.get_by_label("What should it do?").fill(task)
        self.page.get_by_label("Done when").fill(bar)


def walk_the_line(page: Page, project: Path, token: str, shots: Path) -> None:
    walk = Walk(page, shots)
    address = f"http://127.0.0.1:{PORT}"
    page.set_viewport_size(PHONE)
    page.goto(f"{address}/#/pair?runner={address}&token={token}")
    page.evaluate(
        """folder => {
          const key = 'ai-factory.settings.v2'
          const settings = JSON.parse(localStorage.getItem(key))
          localStorage.setItem(key, JSON.stringify({ ...settings, recentFolders: [folder] }))
        }""",
        str(project),
    )
    page.reload()

    # An idea, sorted by the two checkpoints
    walk.new_work("Docs writer", "Write a weekly summary of the changes in this project", "")
    walk.shot_both("1-new-work")
    walk.button("Save as idea").click()
    page.get_by_text("Write a weekly summary").click()
    page.get_by_text("Judgment", exact=True).click()
    page.get_by_text("Yes", exact=True).click()
    expect(page.get_by_role("status").filter(has_text="Build it.")).to_be_visible()
    walk.shot_both("2-idea")

    # The planner drafts the bar, you approve it
    walk.new_work("Feature builder", "Add a dark mode switch to the settings page", "")
    walk.button("Draft a plan").click()
    expect(page.get_by_role("heading", name="Agree what done means")).to_be_visible(timeout=20_000)
    expect(page.get_by_label("Done when, one per line")).to_have_value("built.txt exists\ntests pass")
    walk.shot_both("3-approve-the-plan")
    walk.button("Approve and build").click()
    expect(walk.button("Accept")).to_be_visible(timeout=20_000)
    walk.shot_both("4-your-call")

    # Sent back with a reason, then accepted
    walk.button("Send back").click()
    page.get_by_label("What's wrong?").fill("Run the whole test suite, not only the new test")
    walk.shot("5-send-back-phone")
    walk.button("Send back").click()
    expect(page.get_by_text("You sent it back")).to_be_visible(timeout=20_000)
    expect(walk.button("Accept")).to_be_visible(timeout=20_000)
    walk.button("Accept").click()
    expect(page.get_by_text("You accepted it")).to_be_visible()

    # A job with a clear failure, and one still working
    (project / "broken.txt").write_text("x", encoding="utf-8")
    walk.new_work("Bug fixer", "Fix the crash when the password is empty", "An empty password shows an error\nTests pass")
    page.get_by_text("Options", exact=True).click()
    page.get_by_label("Automatic fixes").select_option("0")
    walk.button("Start building").click()
    expect(page.get_by_text("broken.txt is there")).to_be_visible(timeout=20_000)
    walk.shot_both("6-failed-check")

    walk.new_work("Test writer", "sleep: add tests for the login page", "The login page has tests")
    walk.button("Start building").click()
    expect(page.get_by_role("link", name="Watch live")).to_be_visible(timeout=20_000)
    walk.shot("7-building-phone")

    walk.home()
    expect(page.get_by_role("link", name="Fix the crash")).to_be_visible()
    walk.shot_both("8-home")
    page.emulate_media(color_scheme="light")
    walk.shot("8-home-light-phone")
    page.emulate_media(color_scheme="dark")

    # The reason becomes a house rule
    page.get_by_role("link", name="Your agents: scores and house rules").click()
    page.get_by_text("Feature builder", exact=True).click()
    walk.button("Add as rule").click()
    rules = page.get_by_label("House rules").locator("visible=true")
    expect(rules).to_have_value("- Run the whole test suite, not only the new test")
    walk.shot_both("9-your-agents")
    page.get_by_role("button", name="Save rules").locator("visible=true").click()
    expect(page.get_by_text("The next run uses these rules")).to_be_visible()

    # An older runner: the dashboard says how to update it and keeps the old way working
    page.route("**/api/jobs", lambda route: route.fulfill(status=404, json={"detail": "Not Found"}))
    walk.home()
    page.reload()
    expect(page.get_by_text("Update your computer to use the factory line")).to_be_visible(timeout=20_000)
    walk.shot("10-older-runner-phone")
    walk.new_work("Bug fixer", "Fix it", "")
    expect(walk.button("Start agent")).to_be_enabled()


def main() -> None:
    shots = Path(sys.argv[1]).resolve()
    shots.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp())
    project = workspace / "code" / "my-app"
    project.mkdir(parents=True)
    token = start_runner(workspace / "home", workspace / "code")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_context(color_scheme="dark", device_scale_factor=2).new_page()
        page_errors: list[str] = []
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        try:
            walk_the_line(page, project, token, shots)
        finally:
            page.screenshot(path=shots / "last.png")  # shows where a failed walk stopped
        assert page_errors == [], page_errors
    print(f"The whole line works. Screenshots are in {shots}")


if __name__ == "__main__":
    main()
