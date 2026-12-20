import json
from pathlib import Path

import pytest

from applylocal.adapters import adapter_for
from applylocal.adapters.base import SemanticAdapter
from applylocal.browser import local_endpoint
from applylocal.demo import exercise, mapping_for, prepare_demo
from applylocal.engine import Engine
from applylocal.sources import empty_profile, resolve, review_value
from applylocal.storage import private_destination


def test_generic_adapter_requires_exact_approved_host():
    with pytest.raises(ValueError, match="not approved"):
        adapter_for("https://careers.example.org/apply")
    adapter = adapter_for(
        "https://careers.example.org/apply", allowed_hosts=["careers.example.org"]
    )
    assert adapter.name == "generic"
    assert not adapter.accepts("https://careers.example.org.evil.test/apply")
    assert not adapter.accepts("https://other.careers.example.org/apply")
    assert not adapter.accepts("https://user:password@careers.example.org/apply")
    assert not adapter.accepts("http://careers.example.org/apply")
    assert adapter_for("https://jobseeker.jobbnorge.no/client/apply/123/cv").name == "jobbnorge"
    assert SemanticAdapter(["127.0.0.1"]).accepts("http://127.0.0.1:8765/")


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://localhost:9223",
        "http://remote.example:9223",
        "http://user:password@localhost:9223",
        "http://localhost:9223/path",
    ],
)
def test_cdp_rejects_remote_or_credentialed_endpoints(endpoint):
    with pytest.raises(ValueError):
        local_endpoint(endpoint)


def test_review_can_add_new_repeatable_entries(tmp_path, monkeypatch):
    import applylocal.sources as sources

    monkeypatch.setattr(sources, "DATA", tmp_path / "private")
    profile = empty_profile()
    review_value(profile, "employment.0.employer", "Example Company", "Applicant confirmed")
    review_value(profile, "employment.0.title", "Engineer", "Applicant confirmed")
    review_value(profile, "employment.1.employer", "Another Example", "Applicant confirmed")
    assert resolve(profile, "employment.0.title") == "Engineer"
    assert resolve(profile, "employment.1.employer") == "Another Example"
    with pytest.raises(ValueError, match="gaps"):
        review_value(profile, "employment.3.employer", "Skipped", "Applicant confirmed")
    with pytest.raises(ValueError):
        review_value(profile, "sources.secret", "value", "Cannot change metadata")
    with pytest.raises(ValueError):
        review_value(profile, "personal.name", "Example", "")


def test_profile_destination_cannot_escape_private_data(tmp_path):
    with pytest.raises(ValueError, match="local data directory"):
        private_destination(tmp_path / "profile.json")


def test_source_changes_are_detected_after_engine_creation(page, profile):
    page.set_content("<label>First name<input></label>")
    engine = Engine(page, profile, adapter_for(page.url), apply=True)
    Path(profile["sources"]["test"]["path"]).write_text("changed")
    result = engine.fill_one(
        {"path": "personal.first_name", "locator": {"by": "label", "name": "First name"}}
    )
    assert result["status"] == "review"
    assert page.get_by_label("First name").input_value() == ""


def test_invented_phone_is_not_supported_by_empty_digit_match(profile):
    profile["personal"]["phone"]["value"] = "Invented"
    with pytest.raises(ValueError, match="not supported"):
        resolve(profile, "personal.phone")


def test_mapping_cannot_be_reused_for_another_platform(page, profile):
    engine = Engine(page, profile, adapter_for(page.url))
    with pytest.raises(ValueError, match="different platform"):
        engine.run({"page_url": page.url, "platform": "generic"})


def test_existing_radio_choice_is_preserved(page, profile, tmp_path, monkeypatch):
    import applylocal.sources as sources

    monkeypatch.setattr(sources, "DATA", tmp_path / "private")
    review_value(profile, "personal.choice", True, "Applicant confirmed Yes")
    page.set_content("""<fieldset><legend>Contact</legend>
      <label>Yes<input type="radio" name="contact"></label>
      <label>No<input type="radio" name="contact" checked></label></fieldset>""")
    engine = Engine(page, profile, adapter_for(page.url), apply=True)
    binding = {"path": "personal.choice", "locator": {"by": "label", "name": "Yes"}}
    assert engine.fill_one(binding)["status"] == "conflict"
    assert page.get_by_label("No", exact=True).is_checked()
    assert engine.fill_one({**binding, "replace_if": "No"})["status"] == "filled"


def test_existing_checked_value_needs_review_to_clear(page, profile, tmp_path, monkeypatch):
    import applylocal.sources as sources

    monkeypatch.setattr(sources, "DATA", tmp_path / "private")
    review_value(profile, "personal.contact", False, "Applicant declined contact")
    page.set_content('<label>Contact permission<input type="checkbox" checked></label>')
    engine = Engine(page, profile, adapter_for(page.url), apply=True)
    binding = {"path": "personal.contact", "locator": {"by": "label", "name": "Contact permission"}}
    assert engine.fill_one(binding)["status"] == "conflict"
    assert page.get_by_label("Contact permission").is_checked()
    assert engine.fill_one({**binding, "replace_if": True})["status"] == "filled"


def test_synthetic_demo_is_idempotent_and_does_not_submit(browser, tmp_path, monkeypatch):
    import applylocal.demo as demo

    monkeypatch.setattr(demo, "DATA", tmp_path / "private")
    url = "http://127.0.0.1:8765/"
    directory, profile, mapping = prepare_demo(url)
    context = browser.new_context(viewport={"width": 1240, "height": 1000})
    html = Path(demo.__file__).with_name("demo.html").read_text()
    context.route("**/*", lambda route: route.fulfill(content_type="text/html", body=html))
    page = context.new_page()
    page.goto(url)
    counts = exercise(page, profile, mapping, directory)
    assert counts["entry_saved"] == 2
    assert counts["conflict"] == 1
    assert (directory / "demo.png").exists()
    context.close()


def test_public_examples_are_explicitly_fictional():
    profile = json.loads(Path("examples/profile.json").read_text())
    assert profile["data"]["contact"]["email"]["value"].endswith(".test")
    assert all(not source["path"].startswith("/") for source in profile["sources"].values())
    assert json.loads(Path("examples/mapping.json").read_text()) == mapping_for(
        "http://127.0.0.1:8765/"
    )


def test_launcher_does_not_reuse_an_unowned_debug_port(tmp_path, monkeypatch):
    import io
    import applylocal.browser as browsers

    monkeypatch.setattr(
        browsers,
        "urlopen",
        lambda *a, **k: io.BytesIO(
            b'{"webSocketDebuggerUrl":"ws://127.0.0.1:9223/devtools/browser/example"}'
        ),
    )
    with pytest.raises(ValueError, match="another session"):
        browsers.launch("https://careers.example.org/apply", data_dir=tmp_path)


def test_launcher_rejects_replaced_browser_identity(tmp_path, monkeypatch):
    import io
    import os
    import applylocal.browser as browsers
    from applylocal.storage import write_json

    write_json(
        tmp_path / "browser-session-9223.json",
        {
            "pid": os.getpid(),
            "profile": str((tmp_path / "browser").resolve()),
            "browser_id": "old-browser",
        },
    )
    monkeypatch.setattr(
        browsers,
        "urlopen",
        lambda *a, **k: io.BytesIO(b'{"webSocketDebuggerUrl":"different-browser"}'),
    )
    with pytest.raises(ValueError, match="browser journal"):
        browsers.launch("https://careers.example.org/apply", data_dir=tmp_path)


def test_owned_browser_is_reused_without_sending_process_signals(tmp_path, monkeypatch):
    import io
    import applylocal.browser as browsers
    from applylocal.storage import write_json

    identity = "ws://127.0.0.1:9223/devtools/browser/owned"
    write_json(
        tmp_path / "browser-session-9223.json",
        {"pid": 123, "profile": str((tmp_path / "browser").resolve()), "browser_id": identity},
    )
    monkeypatch.setattr(
        browsers,
        "urlopen",
        lambda *a, **k: io.BytesIO(json.dumps({"webSocketDebuggerUrl": identity}).encode()),
    )

    def forbid_signals(*args):
        raise AssertionError("Session reuse must not send a signal to Chrome")

    monkeypatch.setattr(browsers.os, "kill", forbid_signals)
    assert (
        browsers.launch("https://careers.example.org/apply", data_dir=tmp_path)
        == "http://127.0.0.1:9223"
    )
    opened = []
    monkeypatch.setattr(
        browsers, "open_reviewed_page", lambda endpoint, url: opened.append((endpoint, url))
    )
    browsers.launch("https://careers.example.org/apply", data_dir=tmp_path, open_page=True)
    assert opened == [("http://127.0.0.1:9223", "https://careers.example.org/apply")]


def test_first_chrome_launch_does_not_duplicate_a_manual_login_redirect(tmp_path, monkeypatch):
    import io
    from types import SimpleNamespace
    import applylocal.browser as browsers
    import applylocal.cli as cli

    requests, launched = [], []

    def version(*args, **kwargs):
        requests.append(args)
        if len(requests) == 1:
            raise OSError("Chrome has not started yet")
        return io.BytesIO(b'{"webSocketDebuggerUrl":"ws://127.0.0.1:9223/devtools/browser/new"}')

    def duplicate(*args):
        raise AssertionError("A new Chrome may be at login: it must not open a second tab")

    monkeypatch.setattr(browsers, "urlopen", version)
    monkeypatch.setattr(browsers, "chrome_executable", lambda: "/fictional/chrome")
    monkeypatch.setattr(browsers, "open_reviewed_page", duplicate)
    monkeypatch.setattr(
        browsers.subprocess,
        "Popen",
        lambda args, **kwargs: launched.append(args) or SimpleNamespace(pid=123, poll=lambda: None),
    )
    monkeypatch.setattr(
        cli,
        "launch",
        lambda url, port, **kwargs: browsers.launch(url, port, data_dir=tmp_path, **kwargs),
    )
    url = "https://careers.example.org/apply"
    assert (
        cli.main(["browser", "--url", url, "--allow-host", "careers.example.org", "--open-page"])
        == 0
    )
    assert launched[0].count(url) == 1
