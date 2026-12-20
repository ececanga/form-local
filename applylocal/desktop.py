"""Desktop entry point; choose the data root before importing application modules."""

import contextlib
import io
import os
import sys
import time
from pathlib import Path


def application_data():
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "FormLocal"
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "FormLocal"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "FormLocal"


def worker(request_path):
    from .cli import main as cli
    from .storage import DATA, private_destination, read_json, write_json

    request = private_destination(request_path)
    if not request.is_relative_to(DATA / "jobs"):
        raise ValueError("Worker requests must be in the private jobs directory")
    args = read_json(request)["args"]
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        raise ValueError("Invalid local worker arguments")
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli(args)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
    except Exception:
        code = 1
        err.write("Local action failed. Check setup and private workspace configuration.")
    write_json(
        request.with_name("response.json"),
        {"code": code, "stdout": out.getvalue(), "stderr": err.getvalue()},
    )
    return code


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    os.environ.setdefault("FORMLOCAL_DATA_DIR", str(application_data()))
    if len(args) == 2 and args[0] == "--worker":
        return worker(args[1])
    try:
        from .instance import DesktopInstance
        from .storage import DATA, read_json
        from .ui import open_review, run_ui

        instance = DesktopInstance(DATA)
        try:
            if not instance.acquire():
                for _ in range(30):
                    if (DATA / "desktop-session.json").exists():
                        open_review(read_json(DATA / "desktop-session.json")["url"])
                        return 0
                    time.sleep(0.1)
                raise ValueError("Another FormLocal process is starting")
            (DATA / "desktop-session.json").unlink(missing_ok=True)
            return run_ui(port=0, desktop=True, open_browser="--no-open" not in args)
        finally:
            instance.close()
    except Exception as exc:
        # No private URLs or exception payloads in system dialogs.
        from .storage import DATA, write_json

        write_json(DATA / "desktop-error.json", {"type": type(exc).__name__, "message": str(exc)})
        if "--no-open" in args:
            return 1
        message = "FormLocal could not start. Check that Google Chrome is installed and that your local application-data folder is writable."
        if os.name == "nt":
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, message, "FormLocal", 0x10)
        elif sys.platform == "darwin":
            import subprocess

            subprocess.run(
                ["osascript", "-e", f'display alert "FormLocal" message "{message}"'], check=False
            )
        else:
            import tkinter.messagebox

            tkinter.messagebox.showerror("FormLocal", message)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
