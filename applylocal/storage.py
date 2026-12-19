import hashlib
import json
import os
from pathlib import Path

# Resolve from the working directory, never inside an installed Python package.
DATA = (
    Path(
        os.environ.get(
            "FORMLOCAL_DATA_DIR", os.environ.get("APPLYLOCAL_DATA_DIR", Path.cwd() / ".local-data")
        )
    )
    .expanduser()
    .resolve()
)


def private_dir(path=DATA):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.chmod(0o700)
    return path


def write_json(path, data):
    path = Path(path)
    private_dir(path.parent)
    temporary = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    temporary.replace(path)
    path.chmod(0o600)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def private_destination(path):
    path = Path(path).expanduser().resolve()
    if not path.is_relative_to(DATA.resolve()):
        raise ValueError(
            "Store profiles, mappings and reports inside the local data directory (excluded from Git)."
        )
    return path
