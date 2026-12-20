"""Private worker requests work with both Python and windowed frozen executables."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .storage import private_dir, read_json, write_json


def run_worker(args, environment, timeout=180):
    root = private_dir(Path(environment["FORMLOCAL_DATA_DIR"]) / "jobs")
    job = Path(tempfile.mkdtemp(prefix="job-", dir=root))
    job.chmod(0o700)
    request = job / "request.json"
    write_json(request, {"args": list(args)})
    executable = (
        [sys.executable, "--worker"]
        if getattr(sys, "frozen", False)
        else [sys.executable, "-m", "applylocal.desktop", "--worker"]
    )
    try:
        subprocess.run(
            [*executable, str(request)],
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
        )
        response = request.with_name("response.json")
        if not response.exists():
            raise ValueError("Local worker stopped before returning a result. Run Check setup.")
        output = read_json(response)
        return subprocess.CompletedProcess(args, output["code"], output["stdout"], output["stderr"])
    finally:
        shutil.rmtree(job)
