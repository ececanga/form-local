"""Exercise real macOS reopen/quit events without opening a user's browser."""

import os
import subprocess
import sys
import time

import pytest


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS application events")
def test_native_loop_handles_reopen_and_quit(tmp_path):
    from Foundation import NSAppleEventDescriptor

    script = tmp_path / "native_app.py"
    script.write_text(
        """
import sys, threading
from pathlib import Path
from types import SimpleNamespace
from PyObjCTools import AppHelper
from applylocal.macos import serve_desktop

root = Path(sys.argv[1])
class Server:
    workspace = SimpleNamespace(lock=threading.Lock())
    stopped = threading.Event()
    def serve_forever(self):
        self.stopped.wait()
    def shutdown(self):
        self.stopped.set()

def reopen():
    with (root / 'reopened').open('a') as output:
        output.write('opened\\n')

# A listening HTTP thread is not proof that Cocoa has registered for AppleEvents.
# Signal readiness from the native main loop before sending the reopen request.
AppHelper.callAfter((root / 'ready').touch)
serve_desktop(Server(), reopen)
(root / 'stopped').touch()
""",
        encoding="utf-8",
    )
    process = subprocess.Popen(
        [sys.executable, str(script), str(tmp_path)],
        env={**os.environ, "PYTHONPATH": os.getcwd()},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    def wait_for(path):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if path.exists():
                return
            if process.poll() is not None:
                pytest.fail(process.stderr.read().decode("utf-8"))
            time.sleep(0.05)
        pytest.fail("Native application did not handle its event within 15 seconds")

    def send(event_id):
        def fourcc(value):
            return int.from_bytes(value.encode("ascii"), "big")

        event = NSAppleEventDescriptor.appleEventWithEventClass_eventID_targetDescriptor_returnID_transactionID_(
            fourcc("aevt"),
            fourcc(event_id),
            NSAppleEventDescriptor.descriptorWithProcessIdentifier_(process.pid),
            -1,
            0,
        )
        _, error = event.sendEventWithOptions_timeout_error_(0x11, 5, None)
        assert error is None, str(error)

    try:
        wait_for(tmp_path / "ready")
        send("rapp")
        wait_for(tmp_path / "reopened")
        assert (tmp_path / "reopened").read_text(encoding="utf-8") == "opened\n"
        send("quit")
        assert process.wait(timeout=15) == 0, process.stderr.read().decode("utf-8")
        assert (tmp_path / "stopped").exists(), "Quit must return through normal cleanup"
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=10)
        process.stderr.close()
