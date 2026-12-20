"""Read-only runtime diagnostics, without opening or filling a website."""

import json
import sys
from importlib.metadata import version
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

from .browser import chrome_executable, local_endpoint


def doctor(endpoint=None):
    checks = [
        {"check": "Python", "ok": sys.version_info >= (3, 11), "detail": sys.version.split()[0]}
    ]
    for name in ["playwright", "pypdf", "python-docx", "cryptography"]:
        try:
            checks.append({"check": name, "ok": True, "detail": version(name)})
        except Exception:
            checks.append(
                {"check": name, "ok": False, "detail": "Install with python -m pip install -e ."}
            )
    try:
        checks.append({"check": "Chrome", "ok": True, "detail": chrome_executable()})
    except ValueError as exc:
        checks.append({"check": "Chrome", "ok": False, "detail": str(exc)})
    with sync_playwright() as playwright:
        installed = Path(playwright.chromium.executable_path).is_file()
    checks.append(
        {
            "check": "Demo Chromium",
            "ok": installed,
            "detail": "Installed" if installed else "Run python -m playwright install chromium",
        }
    )
    if endpoint:
        try:
            with urlopen(local_endpoint(endpoint) + "/json/version", timeout=2) as response:
                payload = json.load(response)
            if not payload.get("webSocketDebuggerUrl"):
                raise ValueError("No browser identity returned")
            checks.append(
                {
                    "check": "Browser connection",
                    "ok": True,
                    "detail": "Local CDP endpoint responds; no page was modified",
                }
            )
        except (ValueError, OSError) as exc:
            checks.append(
                {
                    "check": "Browser connection",
                    "ok": False,
                    "detail": f"Start formlocal browser first: {exc}",
                }
            )
    return checks
