"""Loopback-only review UI. Browser operations run in isolated CLI subprocesses."""

import base64
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path

from .adapters import adapter_for
from .browser import chrome_executable, local_endpoint
from .diagnostics import doctor
from .storage import DATA, private_dir, read_json, write_json
from .validation import profile_fields, validate


class Workspace:
    def __init__(self, directory):
        self.directory = private_dir(directory)
        self.config_path = directory / "workspace.json"
        self.profile_path = directory / "profile.json"
        self.mapping_path = directory / "mapping.json"
        self.config = (
            read_json(self.config_path)
            if self.config_path.exists()
            else {"page_url": "", "hosts": [], "endpoint": "http://127.0.0.1:9223", "skipped": []}
        )
        self.lock = threading.Lock()
        self.preview = None

    def child_environment(self):
        return {
            **os.environ,
            "FORMLOCAL_DATA_DIR": str(self.directory),
            "PYTHONIOENCODING": "utf-8",
        }

    def save(self):
        self.preview = None
        write_json(self.config_path, self.config)

    def state(self):
        profile = read_json(self.profile_path) if self.profile_path.exists() else None
        mapping = read_json(self.mapping_path) if self.mapping_path.exists() else None
        fields = []
        if profile:
            for path, node in profile_fields(profile):
                evidence = []
                history = node
                while isinstance(history, dict):
                    for item in history.get("evidence", []):
                        source = profile["sources"].get(item["source"], {})
                        filename = Path(source.get("path", "Unknown source")).name
                        document = (
                            "Your confirmation"
                            if source.get("kind")
                            in {"applicant clarification", "user clarification"}
                            else re.sub(r"^[a-f0-9]{12}-", "", filename)
                        )
                        item = {"document": document, "quote": item.get("quote", "")}
                        if item not in evidence:
                            evidence.append(item)
                    history = history.get("previous")
                fields.append(
                    {
                        "path": path,
                        "value": node["value"],
                        "status": node["status"],
                        "evidence": evidence,
                        "alternatives": node.get("alternatives", []),
                        "skipped": path in self.config.get("skipped", []),
                    }
                )
        inventory = (
            read_json(self.directory / "inventory.json")
            if (self.directory / "inventory.json").exists()
            else None
        )
        report = None
        for name in dict.fromkeys(
            [
                self.config.get("report", "dry_run_report.json"),
                "fill_report.json",
                "dry_run_report.json",
            ]
        ):
            if (self.directory / name).exists():
                report = {"name": name, "items": read_json(self.directory / name)}
                break
        return {
            "config": self.config,
            "fields": fields,
            "mapping": mapping,
            "suggested_mapping": read_json(self.directory / "mapping.suggested.json")
            if (self.directory / "mapping.suggested.json").exists()
            else None,
            "inventory": inventory,
            "report": report,
            "can_apply": self.preview is not None,
        }

    def command(self, name, *extra):
        adapter_for(self.config["page_url"], allowed_hosts=self.config["hosts"])
        args = [sys.executable, "-m", "applylocal", name]
        if name == "browser":
            endpoint = local_endpoint(self.config["endpoint"])
            from urllib.parse import urlparse

            args += ["--url", self.config["page_url"], "--port", str(urlparse(endpoint).port or 80)]
        else:
            args += ["--page-url", self.config["page_url"], "--endpoint", self.config["endpoint"]]
        for host in self.config["hosts"]:
            args += ["--allow-host", host]
        args.extend(extra)
        result = subprocess.run(
            args,
            env=self.child_environment(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180,
        )
        if result.returncode not in {0, 2}:
            raise ValueError(
                result.stderr.strip()
                or "Browser action failed; inspect the workspace's private last_error.json"
            )
        return result.stdout.strip()

    def fingerprint(self):
        # A preview is invalidated by edits to any input, including source files.
        from .storage import digest

        profile = read_json(self.profile_path)
        return (
            digest(self.profile_path),
            digest(self.mapping_path),
            json.dumps(self.config, sort_keys=True),
            tuple(
                (s["path"], digest(s["path"]), digest(s["text_path"]))
                for s in profile["sources"].values()
            ),
        )

    def action(self, name, payload):
        if not self.lock.acquire(blocking=False):
            raise ValueError("Another workspace action is running; wait for it to finish")
        try:
            return self._action(name, payload)
        finally:
            self.lock.release()

    def _action(self, name, payload):
        if name == "configure":
            url = payload["page_url"].strip()
            hosts = payload.get("hosts", [])
            if not isinstance(hosts, list) or not all(isinstance(h, str) for h in hosts):
                raise ValueError("Hosts must be a list of exact hostnames")
            adapter_for(url, allowed_hosts=hosts)
            endpoint = local_endpoint(payload["endpoint"].strip())
            self.config.update(page_url=url, hosts=hosts, endpoint=endpoint)
            self.save()
            return "Form connection saved. Log in manually in the dedicated Chrome window."
        if name == "doctor":
            return doctor(self.config["endpoint"] if payload.get("connection") else None)
        if name == "import":
            if self.profile_path.exists() and payload.get("replace") is not True:
                raise ValueError(
                    "A profile exists. Select replacement explicitly; its previous version will be backed up."
                )
            uploads = payload.get("files", [])
            if not isinstance(uploads, list) or not uploads or len(uploads) > 20:
                raise ValueError("Choose between one and twenty documents")
            paths = []
            for upload in uploads:
                filename = Path(upload["name"]).name
                if Path(filename).suffix.lower() not in {".json", ".txt", ".md", ".pdf", ".docx"}:
                    raise ValueError("Supported files: JSON, PDF, DOCX, TXT and Markdown")
                content = base64.b64decode(upload["content"], validate=True)
                path = private_dir(self.directory / "documents") / (
                    secrets.token_hex(6) + "-" + filename
                )
                path.write_bytes(content)
                path.chmod(0o600)
                paths.append(path)
            # Extraction writes through the CLI so all relative data paths belong to this workspace.
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "applylocal",
                    "extract",
                    *map(str, paths),
                    "--output",
                    str(self.directory / "imported.json"),
                    "--replace",
                ],
                env=self.child_environment(),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=90,
            )
            if result.returncode:
                raise ValueError(result.stderr.strip())
            if self.profile_path.exists():
                backup = private_dir(self.directory / "backups") / (
                    secrets.token_hex(6) + "-profile.json"
                )
                shutil.copyfile(self.profile_path, backup)
                backup.chmod(0o600)
            (self.directory / "imported.json").replace(self.profile_path)
            self.config["skipped"] = []
            self.save()
            return "Documents imported. Confirm each needed value against the evidence."
        if name == "review":
            path, value, note = payload["path"], payload["value"], payload["note"]
            # Use the existing review CLI to retain an evidence journal under this workspace.
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "applylocal",
                    "review",
                    path,
                    json.dumps(value, allow_nan=False),
                    "--json-value",
                    "--note",
                    note,
                ],
                env=self.child_environment(),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
            )
            if result.returncode:
                raise ValueError(result.stderr.strip())
            self.config["skipped"] = [p for p in self.config.get("skipped", []) if p != path]
            self.save()
            return "Value confirmed; previous values retained locally."
        if name == "skip":
            path = payload["path"]
            known = dict(profile_fields(read_json(self.profile_path)))
            if path not in known:
                raise ValueError("Unknown profile field")
            skipped = set(self.config.get("skipped", []))
            skipped.discard(path) if payload.get("undo") else skipped.add(path)
            self.config["skipped"] = sorted(skipped)
            self.save()
            return "Field selection updated. Preview again before applying."
        if name == "mapping":
            mapping = payload["mapping"]
            issues = validate(read_json(self.profile_path), mapping)
            # Missing confirmations are shown in validation; malformed mappings cannot be saved.
            structural = [
                i
                for i in issues
                if i["severity"] == "error"
                and i["path"].startswith("mapping")
                and not i["path"].endswith(".path")
            ]
            if structural:
                raise ValueError("; ".join(i["path"] + ": " + i["message"] for i in structural))
            write_json(self.mapping_path, mapping)
            self.preview = None
            return "Mapping saved. Validate and preview it before applying."
        if name == "validate":
            mapping = self.effective_mapping() if self.mapping_path.exists() else None
            return validate(read_json(self.profile_path), mapping)
        if name == "browser":
            self.command("browser")
            return "Dedicated Chrome is ready. Complete login and open the exact configured form URL there."
        if name == "inspect":
            self.command("inspect")
            self.preview = None
            return "Inspection complete. Review each target and its existing value. Existing mappings are preserved; new suggestions can be loaded in the advanced editor."
        if name in {"preview", "apply"}:
            if name == "apply" and (
                payload.get("confirmed") is not True
                or self.preview is None
                or self.preview != self.fingerprint()
            ):
                self.preview = None
                raise ValueError(
                    "Preview the current inputs first, then explicitly confirm applying changes"
                )
            mapping = self.effective_mapping()
            issues = validate(read_json(self.profile_path), mapping)
            errors = [i for i in issues if i["severity"] == "error"]
            if errors:
                raise ValueError(
                    "Validation failed: "
                    + "; ".join(i["path"] + ": " + i["message"] for i in errors)
                )
            effective = self.directory / "mapping.active.json"
            write_json(effective, mapping)
            self.preview = None
            self.command(
                "fill", "--mapping", str(effective), *(["--apply"] if name == "apply" else [])
            )
            if name == "preview":
                self.preview = self.fingerprint()
                # The UI displays the latest report, even after an earlier applied run.
                self.config["report"] = "dry_run_report.json"
            else:
                self.config["report"] = "fill_report.json"
            # Report preference must not invalidate the preview fingerprint.
            write_json(self.config_path, self.config)
            if name == "preview":
                self.preview = self.fingerprint()
            report = read_json(self.directory / self.config["report"])
            counts = Counter(row["status"] for row in report)
            summary = " · ".join(
                f"{count} {status.replace('_', ' ')}" for status, count in sorted(counts.items())
            )
            return (
                ("Preview complete: " if name == "preview" else "Changes applied: ")
                + summary
                + ". Review the result table and actual form. Final submission remains manual."
            )
        raise ValueError("Unknown workspace action")

    def effective_mapping(self):
        mapping = read_json(self.mapping_path)
        skipped = set(self.config.get("skipped", []))
        mapping["bindings"] = [
            b for b in mapping.get("bindings", []) if b.get("path") not in skipped
        ]
        for repeater in mapping.get("repeaters", []):
            if any(path.startswith(repeater["collection"] + ".") for path in skipped):
                raise ValueError(
                    "A skipped repeated-record field needs an explicit repeater mapping edit; no partial record will be saved"
                )
        return mapping


def make_server(directory, port=8787, token=None):
    workspace = Workspace(Path(directory))
    token = token or secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Never log tokens, URLs or private values.

        def respond(self, status, body, content_type="application/json; charset=utf-8"):
            data = (
                body.encode("utf-8")
                if isinstance(body, str)
                else json.dumps(body, allow_nan=False).encode("utf-8")
            )
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

        def authorized(self):
            origin = f"http://127.0.0.1:{self.server.server_port}"
            if self.headers.get("Host") != origin.removeprefix("http://"):
                self.respond(403, {"error": "Invalid loopback host"})
                return False
            if (
                self.headers.get("Origin") not in {None, origin}
                or self.headers.get("Sec-Fetch-Site") == "cross-site"
            ):
                self.respond(403, {"error": "Cross-origin access refused"})
                return False
            if self.path.startswith("/api/") and not hmac.compare_digest(
                self.headers.get("Authorization", ""), "Bearer " + token
            ):
                self.respond(403, {"error": "Open the private URL printed by formlocal ui"})
                return False
            return True

        def do_GET(self):
            if not self.authorized():
                return
            if self.path == "/":
                self.respond(
                    200,
                    files("applylocal").joinpath("ui.html").read_text(encoding="utf-8"),
                    "text/html; charset=utf-8",
                )
            elif self.path == "/api/state":
                try:
                    with workspace.lock:
                        self.respond(200, workspace.state())
                except Exception:
                    self.respond(
                        400,
                        {
                            "error": "Workspace data could not be read. Check local JSON configuration."
                        },
                    )
            else:
                self.respond(404, {"error": "Not found"})

        def do_POST(self):
            if not self.authorized():
                return
            if (
                self.headers.get("Origin") != f"http://127.0.0.1:{self.server.server_port}"
                or self.headers.get("Content-Type") != "application/json"
            ):
                self.respond(403, {"error": "Same-origin JSON requests required"})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 24 * 1024 * 1024:
                    raise ValueError("Request must be smaller than 24 MB")
                payload = json.loads(self.rfile.read(size))
                if not isinstance(payload, dict):
                    raise ValueError("Expected an object")
                result = workspace.action(self.path.removeprefix("/api/"), payload)
                self.respond(200, {"result": result})
            except Exception as exc:
                if isinstance(exc, (ValueError, KeyError, TypeError, OSError)):
                    message = str(exc)
                else:
                    message = "Action stopped. Inspect local configuration and try again."
                self.respond(400, {"error": message})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.workspace = workspace
    server.token = token
    return server


def run_ui(workspace="default", port=8787, open_browser=True):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", workspace):
        raise ValueError("Workspace names use lowercase letters, digits, underscores and hyphens")
    server = make_server(DATA / "workspaces" / workspace, port)
    url = f"http://127.0.0.1:{server.server_port}/#token={server.token}"
    print(
        f"Private review UI: {url}\nWorkspace: {workspace}\nKeep this URL local. Ctrl+C stops the UI; the form's Chrome window stays open.",
        flush=True,
    )
    if open_browser:
        try:
            subprocess.Popen(
                [
                    chrome_executable(),
                    f"--user-data-dir={private_dir(DATA / 'review-browser')}",
                    "--disable-sync",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--new-window",
                    url,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except (OSError, ValueError):
            print("Open the private URL above in Chrome.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
