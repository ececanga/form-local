import base64
import json
import socket
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from playwright.sync_api import expect

from applylocal.adapters.jobbnorge import JobbnorgeAdapter
from applylocal.demo import DemoHandler
from applylocal.engine import Engine
from applylocal.reports import report_html
from applylocal.sources import build_profile
from applylocal.storage import read_json, write_json
from applylocal.ui import Workspace, make_server
from applylocal.validation import validate


@pytest.mark.parametrize("left,right", [(False, 0), (True, 1), ([False], [0])])
def test_json_boolean_numeric_conflicts_are_retained(tmp_path, monkeypatch, left, right):
    import applylocal.sources as sources

    monkeypatch.setattr(sources, "DATA", tmp_path / "private")
    paths = []
    for i, value in enumerate([left, right]):
        path = tmp_path / f"source-{i}.json"
        path.write_text(json.dumps({"setting": value}))
        paths.append(path)
    field = build_profile(paths)["data"]["setting"]
    assert field["value"] == left
    assert field["alternatives"][0]["value"] == right
    assert field["status"] == "needs_review"


def test_same_host_navigation_during_fill_stops_remaining_writes(page, profile):
    page.set_content("""<label>First name<input oninput="history.pushState({},'', '/different-form')"></label>
    <label>Last name<input></label>""")
    mapping = {
        "page_url": page.url,
        "bindings": [
            {"path": "personal.first_name", "locator": {"name": "First name"}},
            {"path": "personal.last_name", "locator": {"name": "Last name"}},
        ],
    }
    report = Engine(page, profile, JobbnorgeAdapter(), apply=True).run(mapping)
    assert page.url.endswith("/different-form")
    assert page.get_by_label("Last name").input_value() == ""
    assert all(r["status"] == "review" and "URL changed" in r["reason"] for r in report)


def test_validation_names_bad_fields_and_source_changes(profile):
    mapping = {
        "version": 1,
        "platform": "jobbnorge",
        "page_url": "https://jobseeker.jobbnorge.no/form",
        "bindings": [
            {"path": "personal.unknown", "locator": {"by": "css", "name": "#fragile"}},
        ],
    }
    issues = validate(profile, mapping)
    assert any(i["path"] == "mapping.bindings.0.locator" for i in issues)
    assert any(i["path"] == "mapping.bindings.0.path" for i in issues)
    profile["sources"]["test"]["sha256"] = "changed"
    assert any(i["path"] == "sources" for i in validate(profile))


def test_validator_accepts_unique_role_locators_without_unstable_names(profile):
    mapping = {
        "version": 1,
        "platform": "generic",
        "page_url": "https://forms.example.org/",
        "bindings": [{"path": "personal.first_name", "locator": {"by": "role", "role": "textbox"}}],
    }
    assert not [i for i in validate(profile, mapping) if i["severity"] == "error"]
    mapping["bindings"][0]["locator"]["name"] = 123
    assert any(i["path"] == "mapping.bindings.0.locator" for i in validate(profile, mapping))


def test_html_report_escapes_private_values_and_has_no_remote_resources(page):
    text = '<img src="https://example.test/leak" onerror="window.injected=true">'
    document = report_html(
        [
            {
                "path": "data.name",
                "status": "conflict",
                "reason": text,
                "current": text,
                "source_value": "Example",
            }
        ]
    )
    page.set_content(document)
    assert page.locator("img,script").count() == 0
    assert page.get_by_role("cell", name=text, exact=True).count() == 1
    assert page.evaluate("window.injected") is None
    assert "Content-Security-Policy" in document


@pytest.fixture
def ui_server(tmp_path):
    server = make_server(tmp_path / "workspace", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()
    thread.join(timeout=3)


def request(server, path, payload=None, token=True, origin=None, host=None):
    base = f"http://127.0.0.1:{server.server_port}"
    headers = {"Authorization": "Bearer " + server.token} if token else {}
    if payload is not None:
        headers.update({"Content-Type": "application/json", "Origin": origin or base})
    if origin:
        headers["Origin"] = origin
    if host:
        headers["Host"] = host
    req = Request(
        base + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers=headers,
    )
    with urlopen(req, timeout=30) as response:
        return json.load(response)


def test_ui_refuses_unauthenticated_cross_origin_and_rebound_host_requests(ui_server):
    with urlopen(f"http://127.0.0.1:{ui_server.server_port}/", timeout=10) as response:
        assert "Open your form" in response.read().decode("utf-8")
    assert request(ui_server, "/api/state")["fields"] == []
    with pytest.raises(HTTPError) as error:
        request(ui_server, "/api/state", token=False)
    assert error.value.code == 403
    for kwargs in [{"origin": "https://example.test"}, {"host": "example.test"}]:
        with pytest.raises(HTTPError) as error:
            request(ui_server, "/api/doctor", {}, **kwargs)
        assert error.value.code == 403


def test_workspace_import_review_skip_and_explicit_replacement(ui_server):
    payload = {
        "files": [
            {
                "name": "company.json",
                "content": base64.b64encode(b'{"company":{"name":"Example"}}').decode(),
            }
        ]
    }
    request(ui_server, "/api/import", payload)
    with pytest.raises(HTTPError):
        request(ui_server, "/api/import", payload)
    request(
        ui_server,
        "/api/review",
        {"path": "data.company.name", "value": "Example", "note": "Checked company record"},
    )
    field = request(ui_server, "/api/state")["fields"][0]
    assert field["status"] == "verified"
    assert (
        "Confirmed value" in field["evidence"][0]["quote"]
        or field["evidence"][0]["quote"] == "Example"
    )
    request(ui_server, "/api/skip", {"path": "data.company.name"})
    assert request(ui_server, "/api/state")["fields"][0]["skipped"]
    request(ui_server, "/api/import", {**payload, "replace": True})
    assert len(list((ui_server.workspace.directory / "backups").iterdir())) == 1


def test_workspace_requires_preview_and_invalidates_it_on_input_changes(tmp_path):
    workspace = Workspace(tmp_path / "workspace")
    with pytest.raises(ValueError, match="Preview"):
        workspace.action("apply", {"confirmed": True})
    workspace.preview = ("old-input",)
    workspace.action(
        "configure",
        {
            "page_url": "https://forms.example.org/intake",
            "hosts": ["forms.example.org"],
            "endpoint": "http://127.0.0.1:9223",
        },
    )
    assert workspace.preview is None


def test_cli_diagnostics_validation_and_standalone_report(ui_server):
    import os

    env = {
        **os.environ,
        "FORMLOCAL_DATA_DIR": str(ui_server.workspace.directory),
        "FORMLOCAL_CHROME": "/missing/chrome",
    }

    def run(*args):
        return subprocess.run(
            [sys.executable, "-m", "applylocal", *args], env=env, capture_output=True, text=True
        )

    result = run("doctor", "--json")
    assert result.returncode == 2
    assert any(c["check"] == "Chrome" and not c["ok"] for c in json.loads(result.stdout))
    request(
        ui_server,
        "/api/import",
        {
            "files": [
                {
                    "name": "example.json",
                    "content": base64.b64encode(b'{"name":"Example"}').decode(),
                }
            ]
        },
    )
    write_json(
        ui_server.workspace.mapping_path,
        {
            "version": 1,
            "platform": "generic",
            "page_url": "https://forms.example.org/",
            "bindings": [{"path": "data.name", "locator": {"name": "Name"}}],
        },
    )
    result = run("validate", "--mapping", str(ui_server.workspace.mapping_path), "--json")
    assert result.returncode == 2
    assert any(i["path"] == "mapping.bindings.0.path" for i in json.loads(result.stdout))
    write_json(
        ui_server.workspace.directory / "fill_report.json",
        [
            {
                "path": "data.name",
                "status": "conflict",
                "current": "Existing",
                "source_value": "Example",
            }
        ],
    )
    result = run("report")
    assert result.returncode == 0
    document = (ui_server.workspace.directory / "review_report.html").read_text()
    assert "Existing" in document and "Example" in document


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_empty_project_guidance_and_mobile_project_switching(ui_server, page):
    page.unroute("**/*")
    page.set_viewport_size({"width": 390, "height": 844})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"http://127.0.0.1:{ui_server.server_port}/#token={ui_server.token}")
    expect(page.get_by_role("heading", name="Start with your form.")).to_be_visible()
    page.get_by_role("button", name="Open form in Chrome", exact=False).click()
    expect(page.get_by_role("status")).to_contain_text("Paste the complete")
    assert request(ui_server, "/api/state")["config"]["page_url"] == ""
    page.get_by_role("button", name="4 Preview", exact=False).click()
    expect(page.get_by_role("button", name="Preview changes", exact=True)).to_be_disabled()
    expect(page.get_by_label("I reviewed the preview", exact=False)).to_be_disabled()
    expect(page.locator("#preview-help")).to_contain_text("Add documents")
    page.get_by_role("button", name="Projects", exact=True).click()
    page.get_by_label("New project name", exact=True).fill("second-project")
    page.get_by_role("button", name="Create or open", exact=True).click()
    expect(page.get_by_role("heading", name="Start with your form.")).to_be_visible()
    assert request(ui_server, "/api/state")["workspace"] == "second-project"
    page.get_by_role("button", name="Projects", exact=True).click()
    expect(page.get_by_label("Open an existing project")).to_have_value("second-project")
    page.get_by_label("Open an existing project").select_option("workspace")
    expect(page.get_by_role("dialog")).not_to_be_visible()
    assert request(ui_server, "/api/state")["workspace"] == "workspace"
    page.get_by_role("button", name="Settings & help", exact=True).click()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).not_to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors


def test_review_preserves_drafts_and_requires_explanation_for_corrections(ui_server, page):
    page.unroute("**/*")
    request(
        ui_server,
        "/api/import",
        {
            "files": [
                {"name": "contact.json", "content": base64.b64encode(b'{"name":"Alex"}').decode()}
            ]
        },
    )
    page.goto(f"http://127.0.0.1:{ui_server.server_port}/#token={ui_server.token}")
    card = page.get_by_role("article")
    expect(card.get_by_role("heading", name="Name", exact=True)).to_be_visible()
    card.get_by_label("Value for Name", exact=True).fill("Alex Example")
    page.get_by_label("Filter source values").select_option("verified")
    page.get_by_label("Filter source values").select_option("all")
    expect(card.get_by_label("Value for Name", exact=True)).to_have_value("Alex Example")
    card.get_by_role("button", name="Confirm value", exact=True).click()
    expect(page.get_by_role("status")).to_contain_text("explaining the changed")
    assert read_json(ui_server.workspace.profile_path)["data"]["name"]["value"] == "Alex"
    card.get_by_label("Value for Name", exact=True).fill("Alex")
    card.get_by_role("button", name="Confirm value", exact=True).click()
    expect(card.locator(".badge")).to_have_text("Confirmed")
    profile = read_json(ui_server.workspace.profile_path)
    assert profile["data"]["name"]["status"] == "verified"
    assert len(profile["sources"]) == 2, "Explicit confirmation must retain its evidence journal"


def test_guided_ui_preview_and_apply_preserve_conflicts_without_submission(
    ui_server, tmp_path, browser
):
    demo = ThreadingHTTPServer(("127.0.0.1", 0), DemoHandler)
    thread = threading.Thread(target=demo.serve_forever, daemon=True)
    thread.start()
    try:
        port = free_port()
        with browser.browser_type.launch(
            headless=True, args=[f"--remote-debugging-port={port}"]
        ) as connected:
            context = connected.new_context()
            form = context.new_page()
            form.goto(f"http://127.0.0.1:{demo.server_port}/")
            ui = context.new_page()
            ui.goto(f"http://127.0.0.1:{ui_server.server_port}/#token={ui_server.token}")
            ui.get_by_label("Form website address").fill(form.url)
            ui.get_by_text("Advanced connection settings", exact=True).click()
            ui.get_by_label("Approved hostnames, comma separated").fill("127.0.0.1")
            ui.get_by_label("Local Chrome endpoint").fill(f"http://127.0.0.1:{port}")
            ui.get_by_role("button", name="Save address", exact=True).click()
            expect(ui.get_by_role("status")).to_contain_text("connection saved")
            ui.get_by_role("button", name="2 Add documents", exact=False).click()
            source = tmp_path / "event.json"
            source.write_text(
                '{"contact":{"first_name":"Alex","last_name":"Example","email":"alex@example.test"}}'
            )
            ui.get_by_label("Source documents").set_input_files(source)
            ui.get_by_role("button", name="Read my documents", exact=True).click()
            expect(ui.get_by_role("status")).to_contain_text("Documents imported", timeout=15000)
            for path in ["data.contact.first_name", "data.contact.last_name", "data.contact.email"]:
                card = ui.get_by_role("article").filter(has=ui.locator("code", has_text=path))
                card.get_by_label(
                    "Note for "
                    + path.removeprefix("data.").replace("_", " ").title().replace(".", " · "),
                    exact=True,
                ).fill("Checked fictional event record")
                card.get_by_role("button", name="Confirm value", exact=True).click()
                expect(card.locator(".badge")).to_have_text("Confirmed")
            ui.get_by_role("button", name="Find or refresh form fields", exact=True).click()
            expect(ui.get_by_role("status")).to_contain_text("Form fields found", timeout=15000)
            first = ui.get_by_role("article").filter(
                has=ui.locator("code", has_text="data.contact.first_name")
            )
            old_mapping = read_json(ui_server.workspace.mapping_path)
            first.get_by_role("button", name="Choose on page", exact=True).click()
            expect(form.get_by_text("FormLocal: click a form field", exact=False)).to_be_visible(
                timeout=15000
            )
            form.get_by_label("Phone", exact=True).click()
            expect(ui.get_by_role("button", name="Save this target", exact=True)).to_be_visible(
                timeout=15000
            )
            assert read_json(ui_server.workspace.mapping_path) == old_mapping
            assert form.get_by_label("Phone", exact=True).input_value() == ""
            ui.get_by_role("button", name="Discard selection", exact=True).click()
            first.get_by_role("button", name="Choose on page", exact=True).click()
            expect(form.get_by_text("FormLocal: click a form field", exact=False)).to_be_visible(
                timeout=15000
            )
            form.get_by_label("First name", exact=True).click()
            expect(ui.get_by_role("button", name="Save this target", exact=True)).to_be_visible(
                timeout=15000
            )
            ui.get_by_role("button", name="Save this target", exact=True).click()
            expect(ui.get_by_role("status")).to_contain_text("Form field choice saved")
            first.get_by_label("Value for Contact · First Name", exact=True).fill(
                "Unsaved correction"
            )
            ui.get_by_role("button", name="Continue to preview", exact=False).click()
            expect(ui.get_by_role("button", name="Preview changes", exact=True)).to_be_disabled()
            expect(ui.locator("#preview-help")).to_contain_text("Save or discard your edits")
            ui.get_by_role("button", name="3 Review details", exact=False).click()
            first.get_by_role("button", name="Discard edits", exact=True).click()
            expect(first.get_by_label("Value for Contact · First Name", exact=True)).to_have_value(
                "Alex"
            )
            ui.get_by_role("button", name="Continue to preview", exact=False).click()
            ui.get_by_role("button", name="Preview changes", exact=True).click()
            expect(ui.get_by_role("status")).to_contain_text("Preview complete:", timeout=15000)
            assert form.get_by_label("First name", exact=True).input_value() == ""
            assert ui_server.workspace.preview is not None
            profile = read_json(ui_server.workspace.profile_path)
            profile["issues"].append("External profile edit")
            write_json(ui_server.workspace.profile_path, profile)
            with pytest.raises(HTTPError):
                request(ui_server, "/api/apply", {"confirmed": True})
            assert form.get_by_label("First name", exact=True).input_value() == ""
            ui.get_by_role("button", name="Preview changes", exact=True).click()
            expect(ui.get_by_role("status")).to_contain_text("Preview complete:", timeout=15000)
            ui.get_by_label("I reviewed the preview", exact=False).check()
            ui.get_by_role("button", name="Fill approved fields", exact=True).click()
            expect(ui.get_by_role("status")).to_contain_text("Changes applied:", timeout=15000)
            expect(form.get_by_label("First name", exact=True)).to_have_value("Alex")
            expect(form.get_by_label("Last name", exact=True)).to_have_value("Existing surname")
            assert not form.evaluate("window.submitted")
            report = read_json(ui_server.workspace.directory / "fill_report.json")
            assert {r["status"] for r in report} == {"filled", "conflict", "unchanged"}
            assert (ui_server.workspace.directory / "fill_report.html").exists()
    finally:
        demo.shutdown()
        demo.server_close()
        thread.join(timeout=3)


def test_ui_backup_restore_and_delete_preserve_browser_sessions(ui_server):
    request(
        ui_server,
        "/api/import",
        {
            "files": [
                {
                    "name": "fictional.json",
                    "content": base64.b64encode(b'{"contact":{"name":"Alex Example"}}').decode(),
                }
            ]
        },
    )
    request(
        ui_server,
        "/api/review",
        {"path": "data.contact.name", "value": "Alex Example", "note": "Checked fictional source"},
    )
    password = "fictional backup passphrase"
    exported = request(ui_server, "/api/export", {"password": password})["result"]
    with pytest.raises(HTTPError):
        request(ui_server, "/api/restore", {"password": password, "content": exported["content"]})
    assert request(ui_server, "/api/state")["fields"][0]["value"] == "Alex Example"
    with pytest.raises(HTTPError):
        request(ui_server, "/api/workspace", {"name": "../outside"})
    request(ui_server, "/api/workspace", {"name": "restored"})
    request(ui_server, "/api/restore", {"password": password, "content": exported["content"]})
    state = request(ui_server, "/api/state")
    assert state["fields"][0]["status"] == "verified"
    assert not state["can_apply"]
    from applylocal.sources import validate_sources

    validate_sources(read_json(ui_server.workspace.profile_path))
    browser = ui_server.workspace.directory / "browser"
    browser.mkdir()
    (browser / "Cookies").write_text("fictional session", encoding="utf-8")
    with pytest.raises(HTTPError):
        request(ui_server, "/api/delete", {"confirmation": "yes"})
    request(ui_server, "/api/delete", {"confirmation": "DELETE"})
    assert request(ui_server, "/api/state")["fields"] == []
    assert not (ui_server.workspace.directory / "documents").exists()
    assert (browser / "Cookies").read_text(encoding="utf-8") == "fictional session"
