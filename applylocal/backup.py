"""Portable encrypted backups using cryptography's documented Fernet password recipe.

The working directory is plaintext. These backups are not a disk-encryption feature.
Browser sessions, cookies, logs and debugging journals are deliberately excluded.
"""

import base64
import json
import os
import shutil
import tempfile
from pathlib import Path, PurePosixPath

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from .storage import private_dir

MAGIC = b"FormLocalBackup1\n"
MAX_BYTES = 8 * 1024 * 1024
DIRECTORIES = {"documents", "extracted", "clarifications", "backups"}
FILES = {
    "profile.json",
    "workspace.json",
    "mapping.json",
    "mapping.suggested.json",
    "inventory.json",
    "dry_run_report.json",
    "fill_report.json",
    "dry_run_report.html",
    "fill_report.html",
    "pilot.json",
}


def cipher(password, salt):
    if not isinstance(password, str) or len(password) < 12:
        raise ValueError(
            "Use a backup passphrase of at least 12 characters. Keep it separately; it cannot be recovered."
        )
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=1_200_000)
    return Fernet(base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8"))))


def allowed(relative):
    path = PurePosixPath(relative)
    return (
        bool(path.parts)
        and not path.is_absolute()
        and all(
            part not in {"", ".", ".."} and ":" not in part and "\\" not in part
            for part in path.parts
        )
        and (
            len(path.parts) == 1
            and path.name in FILES
            or len(path.parts) > 1
            and path.parts[0] in DIRECTORIES
        )
    )


def export_backup(directory, password):
    directory = Path(directory).resolve()
    contents, total = {}, 0
    candidates = [directory / name for name in FILES if (directory / name).exists()]
    for name in DIRECTORIES:
        child = directory / name
        if child.is_symlink():
            raise ValueError("Backups refuse symbolic links")
        if child.exists():
            candidates.extend(child.rglob("*"))
    for path in candidates:
        relative = path.relative_to(directory).as_posix()
        if path.is_symlink():
            raise ValueError("Backups refuse symbolic links")
        if path.is_file() and allowed(relative):
            total += path.stat().st_size
            if total > MAX_BYTES or len(contents) >= 1000:
                raise ValueError(
                    "Beta backups support up to 8 MB and 1,000 files; keep large originals separately."
                )
            contents[relative] = base64.b64encode(path.read_bytes()).decode("ascii")
    salt = os.urandom(16)
    body = json.dumps({"version": 1, "root": str(directory), "files": contents}).encode("utf-8")
    return MAGIC + salt + cipher(password, salt).encrypt(body)


def restore_backup(directory, content, password):
    directory = Path(directory).resolve()
    if any(directory.iterdir()):
        raise ValueError(
            "Restore needs a completely empty workspace; existing data will not be replaced."
        )
    if not content.startswith(MAGIC) or len(content) > 20 * 1024 * 1024:
        raise ValueError("Not a supported FormLocal backup")
    salt = content[len(MAGIC) : len(MAGIC) + 16]
    try:
        plain = cipher(password, salt).decrypt(content[len(MAGIC) + 16 :])
    except InvalidToken:
        raise ValueError(
            "Backup could not be opened. Check the passphrase and original backup file."
        ) from None
    manifest = json.loads(plain)
    contents = manifest.get("files", {})
    if manifest.get("version") != 1 or not isinstance(contents, dict) or len(contents) > 1000:
        raise ValueError("Unsupported backup contents")
    prepared, total = {}, 0
    for relative, encoded in contents.items():
        if not allowed(relative):
            raise ValueError("Backup contains a disallowed file path")
        value = base64.b64decode(encoded, validate=True)
        total += len(value)
        if total > MAX_BYTES:
            raise ValueError("Backup exceeds the 8 MB beta limit")
        if relative.endswith(".json"):
            data = json.loads(value)
            if (
                (
                    relative == "profile.json"
                    or relative.startswith("backups/")
                    and relative.endswith("profile.json")
                )
                and isinstance(data, dict)
                and isinstance(data.get("sources"), dict)
            ):
                for source in data["sources"].values():
                    for key in ("path", "text_path"):
                        # Paths in backups use the creator's OS syntax. Do not interpret
                        # them with the receiving machine's platform-specific Path class.
                        old = source.get(key, "").replace("\\", "/")
                        root = manifest["root"].replace("\\", "/").rstrip("/") + "/"
                        if (
                            not old.startswith(root)
                            or not allowed(old[len(root) :])
                            or old[len(root) :] not in contents
                        ):
                            raise ValueError(
                                "Backup references a missing or external source document"
                            )
                        source[key] = str(directory / old[len(root) :])
                value = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
            if relative == "workspace.json":
                data.update(endpoint="http://127.0.0.1:9223", managed=True)
                value = json.dumps(data, ensure_ascii=False).encode("utf-8")
        prepared[relative] = value
    stage = Path(tempfile.mkdtemp(prefix="restore-", dir=directory.parent))
    stage.chmod(0o700)
    try:
        for relative, value in prepared.items():
            path = stage / relative
            private_dir(path.parent)
            path.write_bytes(value)
            path.chmod(0o600)
        for item in stage.iterdir():
            item.replace(directory / item.name)
    finally:
        shutil.rmtree(stage)
    return len(prepared)
