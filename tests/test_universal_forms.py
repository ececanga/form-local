import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from applylocal.adapters.base import SemanticAdapter
from applylocal.engine import Engine
from applylocal.inventory import inspect
from applylocal.sources import (
    build_profile,
    empty_profile,
    lookup,
    resolve,
    review_value,
    scalar_items,
    validate_sources,
)


def import_data(tmp_path, monkeypatch, values):
    import applylocal.sources as sources

    monkeypatch.setattr(sources, "DATA", tmp_path / "private")
    source = tmp_path / "structured.json"
    source.write_text(json.dumps(values, ensure_ascii=False), encoding="utf-8")
    return source, build_profile([source])


def test_json_import_supports_arbitrary_nested_records_and_requires_review(tmp_path, monkeypatch):
    values = {
        "company": {"legal_name": "Example Labs", "office_2": "East"},
        "assets": [{"serial_number": "EX-1", "quantity": 2}],
        "tags": ["Research", "Testing"],
    }
    _, profile = import_data(tmp_path, monkeypatch, values)
    assert profile["schema_version"] == 2
    assert "education" not in profile
    assert lookup(profile, "data.assets.0.quantity")["value"] == 2
    assert lookup(profile, "data.tags")["value"] == ["Research", "Testing"]
    with pytest.raises(ValueError, match="unresolved"):
        resolve(profile, "data.company.legal_name")
    review_value(profile, "data.company.office_2", "East", "User checked office location")
    review_value(profile, "data.assets.1.serial_number", "EX-2", "User confirmed another asset")
    assert resolve(profile, "data.company.office_2") == "East"
    assert resolve(profile, "data.assets.1.serial_number") == "EX-2"
    validate_sources(profile)


def test_json_import_preserves_conflicting_sources(tmp_path, monkeypatch):
    import applylocal.sources as sources

    monkeypatch.setattr(sources, "DATA", tmp_path / "private")
    paths = []
    for i, name in enumerate(["Example Labs", "Example Services"]):
        path = tmp_path / f"source{i}.json"
        path.write_text(json.dumps({"company": {"name": name}}))
        paths.append(path)
    profile = build_profile(paths)
    field = lookup(profile, "data.company.name")
    assert field["status"] == "needs_review"
    assert field["value"] == "Example Labs"
    assert field["alternatives"][0]["value"] == "Example Services"


def test_decoded_json_evidence_handles_multiline_unicode_and_lists(tmp_path, monkeypatch):
    values = {
        "notes": 'Line one\n"Quoted" café',
        "choices": ["One", "Two"],
        "approved": False,
        "count": 12,
    }
    source, profile = import_data(tmp_path, monkeypatch, values)
    for path, value in scalar_items(values):
        field = lookup(profile, path)
        field["status"] = (
            "verified"  # Emulate confirmation while exercising original parsed evidence.
        )
        assert resolve(profile, path) == value
    source.write_text("{}")
    with pytest.raises(ValueError, match="changed"):
        validate_sources(profile)


@pytest.mark.parametrize(
    "values", [{"bad.key": "value"}, {"records": [{"a": 1}, 2]}, {"_sources": "value"}]
)
def test_ambiguous_json_shapes_are_rejected(tmp_path, monkeypatch, values):
    with pytest.raises(ValueError):
        import_data(tmp_path, monkeypatch, values)


def test_null_is_not_invented_and_metadata_cannot_be_mapped(tmp_path, monkeypatch):
    _, profile = import_data(tmp_path, monkeypatch, {"unknown": None})
    lookup(profile, "data.unknown")["status"] = "verified"
    with pytest.raises(ValueError, match="Null"):
        resolve(profile, "data.unknown")
    with pytest.raises(ValueError, match="metadata"):
        lookup(profile, "sources.test.path")


def test_generic_mapping_uses_actual_profile_keys_and_reports_ambiguity(
    page, tmp_path, monkeypatch
):
    _, profile = import_data(
        tmp_path,
        monkeypatch,
        {
            "company": {"legal_name": "Example"},
            "billing": {"email": "billing@example.test"},
            "contact": {"email": "contact@example.test"},
        },
    )
    page.set_content('<label>Legal name<input></label><label>Email<input type="email"></label>')
    adapter = SemanticAdapter(["jobseeker.jobbnorge.no"])
    mapping = adapter.suggest(inspect(page), profile)
    assert [binding["path"] for binding in mapping["bindings"]] == ["data.company.legal_name"]
    assert mapping["unmapped"][0]["label"] == "Email"


def test_vendor_onboarding_is_filled_without_submitting(page, tmp_path, monkeypatch):
    values = json.loads(Path("examples/vendor_data.json").read_text())
    _, profile = import_data(tmp_path, monkeypatch, values)
    for path, value in scalar_items(values):
        review_value(profile, path, value, "Verified synthetic supplier fixture")
    page.set_content(Path("tests/fixtures/vendor_intake.html").read_text())
    adapter = SemanticAdapter(["jobseeker.jobbnorge.no"])
    mapping = adapter.suggest(inspect(page), profile)
    assert not mapping["unmapped"], mapping
    before = page.locator("form").evaluate("f=>Array.from(f.elements).map(e=>[e.value,e.checked])")
    Engine(page, profile, adapter).run(mapping)
    assert (
        page.locator("form").evaluate("f=>Array.from(f.elements).map(e=>[e.value,e.checked])")
        == before
    )
    report = Engine(page, profile, adapter, apply=True).run(mapping)
    assert all(item["status"] in {"filled", "unchanged"} for item in report), report
    assert page.get_by_label("Legal name").input_value() == "Example Instruments"
    assert page.get_by_label("Team size").input_value() == "12"
    assert page.get_by_label("Tags").evaluate(
        "e=>Array.from(e.selectedOptions).map(x=>x.value)"
    ) == ["Calibration", "Maintenance"]
    assert page.evaluate("window.submitted") is None


def test_missing_record_field_stops_before_opening_editor(page, tmp_path, monkeypatch):
    import applylocal.sources as sources

    monkeypatch.setattr(sources, "DATA", tmp_path / "private")
    profile = empty_profile()
    review_value(profile, "data.items.0.name", "Example", "Confirmed record")
    page.set_content('<button type="button" onclick="window.opened=true">Add item</button>')
    engine = Engine(page, profile, SemanticAdapter(["jobseeker.jobbnorge.no"]), apply=True)
    engine.fill_repeater(
        {
            "collection": "data.items",
            "fields": {"name": {}, "quantity": {}},
            "identity": {"role": "group", "name": "{name}"},
            "identity_fields": ["name"],
        }
    )
    assert engine.report[-1]["status"] == "review"
    assert page.evaluate("window.opened") is None


def test_cli_structured_data_workflow(tmp_path):
    source = tmp_path / "form-data.json"
    source.write_text('{"company":{"legal_name":"Example Labs"}}')
    environment = {**os.environ, "FORMLOCAL_DATA_DIR": str(tmp_path / "private")}

    def run(*args):
        return subprocess.run(
            [sys.executable, "-m", "applylocal", *args],
            env=environment,
            text=True,
            capture_output=True,
            check=True,
        )

    run("extract", str(source))
    profile = json.loads((tmp_path / "private/profile.json").read_text())
    assert lookup(profile, "data.company.legal_name")["status"] == "needs_review"
    run(
        "review",
        "data.company.legal_name",
        "Example Labs",
        "--note",
        "Checked against company record",
    )
    profile = json.loads((tmp_path / "private/profile.json").read_text())
    assert resolve(profile, "data.company.legal_name") == "Example Labs"


def test_typed_values_cannot_match_only_a_prefix_of_source_evidence(tmp_path, monkeypatch):
    _, profile = import_data(tmp_path, monkeypatch, {"team_size": 12, "tags": ["One", "Two"]})
    number = lookup(profile, "data.team_size")
    number["status"] = "verified"
    number["value"] = 1
    with pytest.raises(ValueError, match="not supported"):
        resolve(profile, "data.team_size")
    choices = lookup(profile, "data.tags")
    choices["status"] = "verified"
    choices["value"] = ["One"]
    with pytest.raises(ValueError, match="not supported"):
        resolve(profile, "data.tags")


def test_value_and_status_are_supported_as_actual_data_field_names(tmp_path, monkeypatch):
    from applylocal.adapters.base import flat_profile_fields

    _, profile = import_data(
        tmp_path, monkeypatch, {"settings": {"value": "enabled", "status": "active"}}
    )
    assert set(flat_profile_fields(profile)) == {"data.settings.value", "data.settings.status"}
    review_value(profile, "data.settings.value", "enabled", "User confirmed setting")
    review_value(profile, "data.settings.status", "active", "User confirmed state")
    assert resolve(profile, "data.settings.value") == "enabled"
    assert resolve(profile, "data.settings.status") == "active"
