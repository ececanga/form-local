"""Build a host-native desktop bundle and optional installer. No cross compilation."""

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.4.0b2"


def run(*args):
    subprocess.run(list(map(str, args)), check=True, cwd=ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installer", action="store_true")
    args = parser.parse_args()
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name",
        "FormLocal",
        "--collect-data",
        "applylocal",
        "--collect-all",
        "playwright",
        "--copy-metadata",
        "playwright",
        "--copy-metadata",
        "pypdf",
        "--copy-metadata",
        "python-docx",
        "--copy-metadata",
        "cryptography",
        "--specpath",
        "build",
        str(ROOT / "desktop_entry.py"),
    ]
    if sys.platform == "darwin":
        command.extend(["--osx-bundle-identifier", "app.formlocal.desktop"])
        if identity := os.environ.get("FORMLOCAL_SIGN_IDENTITY"):
            command.extend(["--codesign-identity", identity])
    run(*command)
    if not args.installer:
        return
    if sys.platform == "darwin":
        stage = ROOT / "build" / "dmg-stage"
        if stage.exists():
            shutil.rmtree(stage)
        stage.mkdir()
        run("ditto", ROOT / "dist" / "FormLocal.app", stage / "FormLocal.app")
        (stage / "Applications").symlink_to("/Applications")
        label = "signed" if os.environ.get("FORMLOCAL_SIGN_IDENTITY") else "unsigned-testing"
        output = ROOT / "dist" / f"FormLocal-{VERSION}-macOS-{platform.machine()}-{label}.dmg"
        run(
            "hdiutil",
            "create",
            "-volname",
            "FormLocal",
            "-srcfolder",
            stage,
            "-ov",
            "-format",
            "UDZO",
            output,
        )
        if profile := os.environ.get("FORMLOCAL_NOTARY_PROFILE"):
            if label != "signed":
                raise ValueError("Notarization requires a Developer ID signing identity")
            run(
                "xcrun",
                "notarytool",
                "submit",
                output,
                "--keychain-profile",
                profile,
                "--wait",
                "--timeout",
                "20m",
            )
            run("xcrun", "stapler", "staple", output)
            run("xcrun", "stapler", "validate", output)
    elif os.name == "nt":
        compiler = shutil.which("ISCC") or str(
            Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)"))
            / "Inno Setup 6"
            / "ISCC.exe"
        )
        run(compiler, ROOT / "packaging" / "windows.iss")
    else:
        raise ValueError("Installer builds currently target macOS and Windows")


if __name__ == "__main__":
    main()
