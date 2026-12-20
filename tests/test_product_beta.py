"""Selection, backup recovery and packaging boundaries with fictional data only."""

import base64
import json
import os
from pathlib import Path

import pytest

from applylocal.adapters.base import SemanticAdapter
from applylocal.backup import MAGIC, cipher, export_backup, restore_backup
from applylocal.desktop import application_data
from applylocal.picker import pick_field
from applylocal.pilot import diagnostics, record
from applylocal.runtime import run_worker
from applylocal.storage import digest, read_json, write_json
from applylocal.ui import Workspace


def test_picker_selects_semantic_group_without_changing_checkbox_or_submitting(page):
    page.set_content(
        """<form onsubmit="window.submitted=true;return false"><fieldset><legend>Billing</legend><label>Name<input value="Keep me"></label></fieldset><fieldset><legend>Shipping</legend><label>Name<input></label><label>Updates<input type="checkbox"></label></fieldset><button>Submit</button></form>"""
    )
    page.evaluate(
        "window.submitted=false;window.changes=0;document.addEventListener('change',()=>window.changes++)"
    )
    adapter = SemanticAdapter(["jobseeker.jobbnorge.no"])
    locator = pick_field(
        page,
        adapter,
        timeout=1,
        ready=lambda: page.get_by_role("group", name="Shipping").get_by_label("Name").click(),
    )
    assert locator == {
        "by": "label",
        "name": "Name",
        "scope": {"role": "group", "name": "Shipping"},
    }
    selected = pick_field(
        page, adapter, timeout=1, ready=lambda: page.get_by_label("Updates").click()
    )
    assert selected["name"] == "Updates"
    assert not page.get_by_label("Updates").is_checked()
    assert page.get_by_role("group", name="Billing").get_by_label("Name").input_value() == "Keep me"
    assert page.evaluate("[window.changes,window.submitted]") == [0, False]
    assert page.evaluate("window.__formLocalPicker") is None
    page.get_by_label("Updates").check()
    assert page.get_by_label("Updates").is_checked(), "Temporary listeners must be removed"


def test_picker_cancels_rejects_ambiguous_targets_and_stops_after_navigation(page):
    page.set_content("<label>Name<input></label><label>Name<input></label>")
    adapter = SemanticAdapter(["jobseeker.jobbnorge.no"])
    with pytest.raises(ValueError, match="ambiguous"):
        pick_field(page, adapter, timeout=1, ready=lambda: page.locator("input").first.click())
    with pytest.raises(ValueError, match="cancelled"):
        pick_field(page, adapter, timeout=1, ready=lambda: page.keyboard.press("Escape"))
    with pytest.raises(ValueError, match="URL changed"):
        pick_field(
            page,
            adapter,
            timeout=1,
            ready=lambda: page.goto("https://jobseeker.jobbnorge.no/different"),
        )
    assert page.evaluate("window.__formLocalPicker") is None


def test_picker_blocks_final_action_buttons(page):
    page.set_content(
        '<form onsubmit="window.submitted=true;return false"><button>Submit</button></form>'
    )
    page.evaluate("window.submitted=false")
    with pytest.raises(ValueError, match="timed out"):
        pick_field(
            page,
            SemanticAdapter(["jobseeker.jobbnorge.no"]),
            timeout=0.2,
            ready=lambda: page.get_by_role("button", name="Submit").click(),
        )
    assert page.evaluate("window.submitted") is False


def fictional_workspace(directory):
    directory.mkdir()
    source = directory / "documents" / "sample.txt"
    source.parent.mkdir()
    source.write_text("Alex Example", encoding="utf-8")
    profile = {
        "sources": {
            "sample": {
                "path": str(source),
                "text_path": str(source),
                "sha256": digest(source),
                "text_sha256": digest(source),
            }
        }
    }
    write_json(directory / "profile.json", profile)
    write_json(directory / "workspace.json", {"endpoint": "http://127.0.0.1:1234"})
    return source


def test_encrypted_backup_recovers_evidence_in_new_location_and_excludes_chrome(tmp_path):
    original, restored = tmp_path / "original", tmp_path / "restored"
    fictional_workspace(original)
    browser = original / "browser"
    browser.mkdir()
    (browser / "Cookies").write_text("must never be exported", encoding="utf-8")
    restored.mkdir()
    password = "fictional recovery passphrase"
    archive = export_backup(original, password)
    assert b"Alex Example" not in archive
    with pytest.raises(ValueError, match="passphrase"):
        restore_backup(restored, archive, "a different password")
    assert list(restored.iterdir()) == []
    assert restore_backup(restored, archive, password) == 3
    profile = read_json(restored / "profile.json")
    source = profile["sources"]["sample"]
    assert source["path"] == str(restored / "documents" / "sample.txt")
    assert digest(source["path"]) == source["sha256"]
    assert not (restored / "browser").exists()
    assert read_json(restored / "workspace.json")["managed"] is True
    with pytest.raises(ValueError, match="empty"):
        restore_backup(restored, archive, password)


def test_restore_rejects_unsafe_paths_before_writing_any_files(tmp_path):
    destination = tmp_path / "empty"
    destination.mkdir()
    salt, password = os.urandom(16), "fictional passphrase"
    body = {
        "version": 1,
        "root": "/old",
        "files": {"documents/../../outside.txt": base64.b64encode(b"bad").decode()},
    }
    archive = MAGIC + salt + cipher(password, salt).encrypt(json.dumps(body).encode())
    with pytest.raises(ValueError, match="disallowed"):
        restore_backup(destination, archive, password)
    assert not list(destination.iterdir())
    assert not (tmp_path / "outside.txt").exists()


def test_backup_refuses_external_source_references_on_restore(tmp_path):
    original, restored = tmp_path / "original", tmp_path / "restored"
    fictional_workspace(original)
    data = read_json(original / "profile.json")
    data["sources"]["sample"]["path"] = str(tmp_path / "not-exported.txt")
    write_json(original / "profile.json", data)
    restored.mkdir()
    password = "fictional passphrase"
    with pytest.raises(ValueError, match="external"):
        restore_backup(restored, export_backup(original, password), password)
    assert not list(restored.iterdir())


def test_worker_keeps_review_values_out_of_process_arguments_and_cleans_jobs(tmp_path, monkeypatch):
    import applylocal.runtime as runtime

    captured, original = [], runtime.subprocess.run

    def tracked(args, **kwargs):
        captured.append(args)
        return original(args, **kwargs)

    monkeypatch.setattr(runtime.subprocess, "run", tracked)
    result = run_worker(["init"], {**os.environ, "FORMLOCAL_DATA_DIR": str(tmp_path)})
    assert result.returncode == 0
    result = run_worker(
        ["review", "data.name", "Alex Example", "--note", "Fictional test confirmation"],
        {**os.environ, "FORMLOCAL_DATA_DIR": str(tmp_path)},
    )
    assert result.returncode == 0, result.stderr
    assert all("Alex Example" not in " ".join(args) for args in captured)
    assert list((tmp_path / "jobs").iterdir()) == []
    assert read_json(tmp_path / "profile.json")["data"]["name"]["value"] == "Alex Example"


def test_simple_configuration_derives_exact_host_and_keeps_managed_endpoint(tmp_path):
    workspace = Workspace(tmp_path)
    workspace.action("configure", {"page_url": "https://forms.example.org/registration"})
    assert workspace.config["hosts"] == ["forms.example.org"]
    assert workspace.config["managed"] is True
    with pytest.raises(ValueError):
        workspace.action("configure", {"page_url": "https://user:password@forms.example.org/"})


def test_pilot_export_contains_measurements_without_source_or_form_identifiers(tmp_path):
    write_json(
        tmp_path / "fill_report.json",
        [
            {
                "path": "private.field",
                "source_value": "private value",
                "current": "another value",
                "status": "filled",
            }
        ],
    )
    payload = {
        "category": "conference",
        "phase": "first_setup",
        "manual_minutes": 10,
        "assisted_minutes": 12,
        "checked_fields": 7,
        "correct_fields": 6,
    }
    record(tmp_path, payload)
    result = diagnostics(tmp_path)
    assert result["results"] == {"filled": 1}
    assert result["pilot"][0]["assisted_minutes"] == 12
    assert "private" not in json.dumps(result)
    with pytest.raises(ValueError):
        record(tmp_path, {**payload, "correct_fields": 8})


def test_desktop_root_is_outside_working_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert not application_data().is_relative_to(tmp_path)
    assert application_data().name == "FormLocal"
    assert isinstance(application_data(), Path)
