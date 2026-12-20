"""Launch a dedicated Chrome profile; never read the user's regular profile."""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from .adapters.base import safe_url
from .adapters.jobbnorge import JobbnorgeAdapter
from .storage import DATA, private_dir, read_json, write_json

ENDPOINT = "http://127.0.0.1:9223"


def local_endpoint(url):
    parsed = urlparse(url)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise ValueError("CDP endpoint must be an HTTP origin on the local loopback interface")
    return url.rstrip("/")


def is_jobbnorge(url):
    return JobbnorgeAdapter().accepts(url)


def chrome_executable():
    configured = os.environ.get("FORMLOCAL_CHROME") or os.environ.get("APPLYLOCAL_CHROME")
    candidates = (
        [configured]
        if configured
        else (
            [
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                str(Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            ]
            if sys.platform == "darwin"
            else [
                shutil.which("google-chrome"),
                shutil.which("google-chrome-stable"),
                shutil.which("chromium"),
                shutil.which("chrome"),
                str(os.environ.get("PROGRAMFILES", "")) + "/Google/Chrome/Application/chrome.exe",
                str(os.environ.get("PROGRAMFILES(X86)", ""))
                + "/Google/Chrome/Application/chrome.exe",
                str(os.environ.get("LOCALAPPDATA", "")) + "/Google/Chrome/Application/chrome.exe",
            ]
        )
    )
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    raise ValueError("Chrome not found. Set FORMLOCAL_CHROME to its executable path.")


def open_reviewed_page(endpoint, url):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        connected = playwright.chromium.connect_over_cdp(endpoint, no_defaults=True)
        pages = [p for context in connected.contexts for p in context.pages if p.url == url]
        target = pages[0] if pages else connected.contexts[0].new_page()
        if not pages:
            target.goto(url)
        target.bring_to_front()


def launch(url, port=9223, data_dir=DATA, open_page=False):
    if not safe_url(url) or not 1024 <= port <= 65535:
        raise ValueError(
            "Use an HTTPS application URL and a port between 1024 and 65535; HTTP is allowed only on loopback"
        )
    data_dir = private_dir(data_dir)
    endpoint = f"http://127.0.0.1:{port}"
    marker = data_dir / f"browser-session-{port}.json"
    try:
        with urlopen(endpoint + "/json/version", timeout=1) as response:
            existing = json.load(response)
    except OSError:
        existing = None
    if existing is not None:
        if not marker.exists():
            raise ValueError(
                "This debug port is already in use by another session; choose a different --port"
            )
        state = read_json(marker)
        # The live CDP browser identity is the ownership check. Do not probe with
        # os.kill(pid, 0): that signal is not a harmless existence check on Windows.
        if state["profile"] != str((data_dir / "browser").resolve()) or state.get(
            "browser_id"
        ) != existing.get("webSocketDebuggerUrl"):
            raise ValueError("Existing Chrome session does not match this tool's browser journal")
        if open_page:
            open_reviewed_page(endpoint, url)
        return endpoint
    profile = private_dir(data_dir / "browser")
    log_path = data_dir / "chrome.log"
    with log_path.open("ab") as log:
        log_path.chmod(0o600)
        process = subprocess.Popen(
            [
                chrome_executable(),
                "--remote-debugging-address=127.0.0.1",
                f"--remote-debugging-port={port}",
                f"--user-data-dir={profile}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-sync",
                url,
            ],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
    for _ in range(80):
        try:
            with urlopen(endpoint + "/json/version", timeout=0.5) as response:
                version = json.load(response)
                if not version.get("webSocketDebuggerUrl"):
                    raise ValueError("Debug endpoint did not provide a browser identity")
                write_json(
                    marker,
                    {
                        "pid": process.pid,
                        "profile": str(profile.resolve()),
                        "browser_id": version["webSocketDebuggerUrl"],
                    },
                )
                return endpoint
        except OSError:
            if process.poll() is not None:
                break
            time.sleep(0.1)
    raise ValueError(
        "Chrome did not expose CDP. Check the local chrome.log; do not share its contents."
    )


def select_page(browser, match=None, adapter=None):
    adapter = adapter or JobbnorgeAdapter()
    pages = [p for c in browser.contexts for p in c.pages if adapter.accepts(p.url)]
    if match:
        pages = [p for p in pages if match in p.url]
    if len(pages) != 1:
        raise ValueError(
            "Open one approved application tab, or use --page-url with a unique URL fragment"
        )
    return pages[0]
