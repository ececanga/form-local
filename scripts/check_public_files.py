"""Refuse tracked runtime artifacts and non-fictional contact addresses."""

import re
import subprocess
from pathlib import Path


def check(paths):
    issues = []
    forbidden_suffixes = {
        ".pdf",
        ".doc",
        ".docx",
        ".tex",
        ".csv",
        ".log",
        ".har",
        ".mp4",
        ".webm",
        ".flbackup",
    }
    runtime_names = {
        "inventory.json",
        "cv_progress.json",
        "last_error.json",
        "hosts.yml",
        "workspace.json",
        "desktop-session.json",
        "desktop-error.json",
        "picked-field.json",
        "pilot.json",
    }
    email = re.compile(r"[A-Za-z0-9_.+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
    for path in paths:
        if path.is_symlink():
            issues.append(f"{path}: symlinks are not allowed in public fixtures")
            continue
        if (
            ".local-data" in path.parts
            or ".env" in path.name
            or path.suffix.lower() in forbidden_suffixes
            or path.name in runtime_names
            or path.name.endswith("_report.json")
            or path.name.endswith("_report.html")
            or path.name in {"profile.json", "applicant_profile.json", "mapping.json"}
            and "examples" not in path.parts
        ):
            issues.append(f"{path}: runtime/personal artifact must remain local")
        if path.suffix not in {".py", ".md", ".json", ".toml", ".html", ".yml", ".yaml", ".txt"}:
            continue
        for domain in email.findall(path.read_text(encoding="utf-8")):
            if not (
                domain.endswith(".test")
                or any(
                    domain == root or domain.endswith("." + root)
                    for root in {"example.com", "example.org", "example.net"}
                )
            ):
                issues.append(f"{path}: use fictional .test contact addresses")
    return issues


def main():
    result = subprocess.run(["git", "ls-files", "-z"], check=True, capture_output=True)
    paths = [Path(p.decode()) for p in result.stdout.split(b"\0") if p]
    issues = check(paths)
    if issues:
        print("\n".join(issues))
        return 1
    print(f"Public artifact check passed ({len(paths)} tracked files).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
