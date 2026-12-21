"""Verify the actual packaged worker, HTML resources and Playwright driver in isolation."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="formlocal-smoke-") as temp:
        root = Path(temp)
        job = root / "jobs" / "smoke"
        job.mkdir(parents=True)
        request = job / "request.json"
        request.write_text(json.dumps({"args": ["doctor", "--json"]}), encoding="utf-8")
        result = subprocess.run(
            [str(args.executable.resolve()), "--worker", str(request)],
            env={**os.environ, "FORMLOCAL_DATA_DIR": str(root)},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
        )
        response = json.loads((job / "response.json").read_text(encoding="utf-8"))
        # Chrome/Chromium need not be installed on the build runner. Driver and
        # package resources must still load from the frozen bundle.
        assert result.returncode in {0, 2}, response
        assert response["code"] in {0, 2}, response
        checks = json.loads(response["stdout"])
        required = {"Python", "playwright", "pypdf", "python-docx", "cryptography"}
        assert {c["check"] for c in checks} >= required, checks
        assert all(c["ok"] for c in checks if c["check"] in required), checks
        request.write_text(json.dumps({"args": ["init"]}), encoding="utf-8")
        subprocess.run(
            [str(args.executable.resolve()), "--worker", str(request)],
            env={**os.environ, "FORMLOCAL_DATA_DIR": str(root)},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
            check=True,
        )
        assert (root / "profile.json").exists()
        environment = {**os.environ, "FORMLOCAL_DATA_DIR": str(root)}
        if sys.platform == "darwin":
            # Exercise the frozen reopen callback without launching real Chrome
            # or passing the private review URL to another application.
            chrome = root / "fake-chrome"
            chrome.write_text('#!/bin/sh\ntouch "$FORMLOCAL_SMOKE_REOPENED"\n', encoding="utf-8")
            chrome.chmod(0o700)
            environment.update(
                FORMLOCAL_CHROME=str(chrome), FORMLOCAL_SMOKE_REOPENED=str(root / "reopened")
            )
        process = subprocess.Popen(
            [str(args.executable.resolve()), "--no-open"],
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            marker = root / "desktop-session.json"
            for _ in range(450):
                if marker.exists():
                    break
                if process.poll() is not None:
                    diagnostic = root / "desktop-error.json"
                    detail = (
                        diagnostic.read_text(encoding="utf-8")
                        if diagnostic.exists()
                        else "No startup diagnostic"
                    )
                    raise AssertionError(
                        "Desktop process exited before opening its local UI: " + detail
                    )
                time.sleep(0.1)
            assert marker.exists(), "Packaged desktop UI did not start within 45 seconds"
            url = json.loads(marker.read_text(encoding="utf-8"))["url"]
            parsed = urlparse(url)
            origin = f"http://127.0.0.1:{parsed.port}"
            token = parse_qs(parsed.fragment)["token"][0]
            with urlopen(origin + "/", timeout=10) as response:
                assert "Choose on page" in response.read().decode("utf-8")
            headers = {
                "Authorization": "Bearer " + token,
                "Origin": origin,
                "Content-Type": "application/json",
            }
            with urlopen(Request(origin + "/api/state", headers=headers), timeout=10) as response:
                assert json.load(response)["workspace"] == "default"
            if sys.platform == "darwin":
                from Foundation import NSAppleEventDescriptor

                event = NSAppleEventDescriptor.appleEventWithEventClass_eventID_targetDescriptor_returnID_transactionID_(
                    int.from_bytes(b"aevt", "big"),
                    int.from_bytes(b"rapp", "big"),
                    NSAppleEventDescriptor.descriptorWithProcessIdentifier_(process.pid),
                    -1,
                    0,
                )
                _, error = event.sendEventWithOptions_timeout_error_(0x11, 5, None)
                assert error is None, str(error)
                for _ in range(150):
                    if (root / "reopened").exists():
                        break
                    time.sleep(0.1)
                assert (root / "reopened").exists(), "Frozen macOS app did not handle reopen"
            with urlopen(
                Request(origin + "/api/quit", data=b"{}", headers=headers), timeout=10
            ) as response:
                assert response.status == 200
            assert process.wait(timeout=15) == 0
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
    print(
        "Frozen worker started without console/Python entry assumptions; private profile created."
    )


if __name__ == "__main__":
    main()
