"""Fictional, loopback-only demonstration; never uses a real applicant profile."""

import json
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

from playwright.sync_api import sync_playwright

from .adapters.base import SemanticAdapter
from .browser import launch
from .engine import Engine
from .sources import cell, empty_profile
from .storage import DATA, digest, private_dir, write_json

VALUES = {
    "personal": {
        "first_name": "Alex",
        "last_name": "Example",
        "email": "alex@example.test",
        "country": "Exampleland",
        "city": "Example City",
        "phone": "+15550100200",
        "birth_date": "1997-04-12",
        "contact_permission": True,
    },
    "application": {"text": "I am interested in research on human-centered AI evaluation."},
    "education": [
        {
            "institution": "Example University",
            "degree": "M.Sc.",
            "subject": "Computer Science",
            "start_date": "2022-09",
            "end_date": "2024-06",
        },
        {
            "institution": "Example College",
            "degree": "B.Sc.",
            "subject": "Computer Science",
            "start_date": "2018-09",
            "end_date": "2022-06",
        },
    ],
}


class DemoHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        body = files("applylocal").joinpath("demo.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def mapping_for(url):
    labels = {
        "personal.first_name": "First name",
        "personal.last_name": "Last name",
        "personal.email": "Email",
        "personal.country": "Country",
        "personal.city": "City",
        "personal.birth_date": "Birth date",
        "personal.phone": "Phone",
        "application.text": "Application text",
        "personal.contact_permission": "Contact permission (demo)",
    }
    return {
        "version": 1,
        "platform": "generic",
        "page_url": url,
        "bindings": [
            {"path": path, "locator": {"by": "label", "name": label}}
            for path, label in labels.items()
        ],
        "repeaters": [
            {
                "collection": "education",
                "identity": {"role": "group", "name": "{institution} | {degree}"},
                "identity_fields": ["institution", "degree"],
                "existing_summary": {
                    "role": "region",
                    "name": "Saved education",
                    "expected_text": "",
                },
                "add": {"name": "Add education"},
                "editor": {"role": "dialog", "name": "Education editor"},
                "save": {"name": "Save education"},
                "fields": {
                    key: {"locator": {"by": "label", "name": label}}
                    for key, label in [
                        ("institution", "Institution"),
                        ("degree", "Degree"),
                        ("subject", "Subject"),
                        ("start_date", "From"),
                        ("end_date", "To"),
                    ]
                },
            }
        ],
    }


def prepare_demo(url):
    directory = private_dir(DATA / "demo")
    source = directory / "synthetic-source.txt"
    source.write_text(json.dumps(VALUES, indent=2), encoding="utf-8")
    source.chmod(0o600)
    profile = empty_profile()
    profile["sources"]["demo"] = {
        "path": str(source),
        "text_path": str(source),
        "sha256": digest(source),
        "text_sha256": digest(source),
        "kind": "fictional demonstration",
    }
    for section, values in VALUES.items():
        if isinstance(values, list):
            profile[section] = [
                {k: cell(v, "demo", str(v)) for k, v in row.items()} for row in values
            ]
        else:
            profile[section] = {k: cell(v, "demo", str(v)) for k, v in values.items()}
    mapping = mapping_for(url)
    write_json(directory / "applicant_profile.json", profile)
    write_json(directory / "mapping.json", mapping)
    return directory, profile, mapping


def exercise(page, profile, mapping, directory):
    adapter = SemanticAdapter(["127.0.0.1"])
    before = page.locator("form").evaluate(
        "f=>Array.from(f.elements).map(e=>[e.name,e.value,e.checked])"
    )
    preview = Engine(page, profile, adapter).run(mapping)
    after = page.locator("form").evaluate(
        "f=>Array.from(f.elements).map(e=>[e.name,e.value,e.checked])"
    )
    assert before == after, "Dry run modified the form"
    write_json(directory / "dry_run_report.json", preview)
    report = Engine(page, profile, adapter, apply=True).run(mapping)
    assert not any(r["status"] == "review" for r in report), report
    assert sum(r["status"] == "conflict" for r in report) == 1
    assert page.get_by_label("Last name", exact=True).input_value() == "Existing surname"
    assert page.get_by_role("region", name="Saved education").get_by_role("group").count() == 2
    write_json(directory / "fill_report.json", report)
    second = Engine(page, profile, adapter, apply=True).run(mapping)
    assert not any(r["status"] in {"filled", "entry_saved", "review"} for r in second), second
    assert page.get_by_role("region", name="Saved education").get_by_role("group").count() == 2
    assert not page.evaluate("window.submitted"), "Application was submitted"
    write_json(directory / "rerun_report.json", second)
    page.evaluate("window.showReport", report)
    page.screenshot(path=str(directory / "demo.png"), full_page=True)
    return Counter(item["status"] for item in report)


def run_demo(headless=False, port=8765):
    server = ThreadingHTTPServer(("127.0.0.1", port), DemoHandler)
    url = f"http://127.0.0.1:{server.server_port}/"
    directory, profile, mapping = prepare_demo(url)
    print(f"Fictional demo: {url}\nSynthetic artifacts: {directory}")
    if not headless:
        try:
            launch(url, port=9224, data_dir=directory)
            common = (
                f"--page-url '{url}' --platform generic --allow-host 127.0.0.1 "
                f"--endpoint http://127.0.0.1:9224 --profile '{directory / 'applicant_profile.json'}' "
                f"--mapping '{directory / 'mapping.json'}'"
            )
            print(
                f"In a second terminal:\napplylocal fill {common}\napplylocal fill {common} --apply"
            )
            print("Ctrl+C stops the server. Chrome remains open.")
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1240, "height": 1000}, device_scale_factor=1
            )
            # The demo cannot silently start calling external services.
            context.route(
                "**/*",
                lambda route: (
                    route.continue_() if route.request.url.startswith(url) else route.abort()
                ),
            )
            page = context.new_page()
            page.goto(url)
            counts = exercise(page, profile, mapping, directory)
            browser.close()
        print(
            f"Passed: dry run unchanged, two entries saved once, conflict preserved, no submission.\n{dict(counts)}"
        )
        return 0
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)
