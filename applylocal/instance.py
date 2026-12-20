"""An OS-held lock prevents two desktop processes editing the same local data."""

import os
from pathlib import Path


class DesktopInstance:
    def __init__(self, directory):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.stream = (directory / "desktop.lock").open("a+b")
        (directory / "desktop.lock").chmod(0o600)

    def acquire(self):
        try:
            if os.name == "nt":
                import msvcrt

                self.stream.seek(0)
                if not self.stream.read(1):
                    self.stream.write(b"0")
                    self.stream.flush()
                self.stream.seek(0)
                msvcrt.locking(self.stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except (OSError, BlockingIOError):
            return False

    def close(self):
        self.stream.close()  # The OS releases the lock, including after a process crash.
