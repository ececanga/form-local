import pytest

from applylocal.sources import build_profile, resolve, validate_sources


def test_conflicting_degrees_and_no_phantom_reference(tmp_path, monkeypatch):
    import applylocal.sources as sources

    monkeypatch.setattr(sources, "DATA", tmp_path / "private")
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text(
        "Alex Example, M.Sc.\nTest City, Test Country | Open to relocation\n+123456789 | alex@example.test\nB.Sc. in Computer Engineering, Test University 2016 – 2022\nAcademic References\nDr. Ref | Thesis Supervisor\nref@example.test | +123456788",
        encoding="utf-8",
    )
    b.write_text(
        "Alex Example, M.Sc.\nB.Sc. in Computer Science, Test University 2016 - 2022",
        encoding="utf-8",
    )
    p = build_profile([a, b])
    assert p["education"][0]["subject"]["status"] == "needs_review"
    with pytest.raises(ValueError):
        resolve(p, "education.0.subject")
    assert len(p["references"]) == 1
    assert p["references"][0]["name"]["value"] == "Dr. Ref"
    assert p["personal"]["email"]["value"] == "alex@example.test"
    with pytest.raises(ValueError, match="unresolved"):
        resolve(p, "personal.email")


def test_source_and_value_tamper(profile):
    profile["personal"]["first_name"]["value"] = "Invented"
    with pytest.raises(ValueError, match="not supported"):
        resolve(profile, "personal.first_name")
    from pathlib import Path

    Path(profile["sources"]["test"]["path"]).write_text("changed")
    with pytest.raises(ValueError, match="changed"):
        validate_sources(profile)


def test_missing_evidence_and_date_precision(profile):
    profile["personal"]["email"]["evidence"] = []
    with pytest.raises(ValueError, match="no source evidence"):
        resolve(profile, "personal.email")
    assert resolve(profile, "education.0.end_date") == "2024-05"


def test_applicant_clarifications_support_multiline_and_booleans(profile, tmp_path, monkeypatch):
    import applylocal.sources as sources

    monkeypatch.setattr(sources, "DATA", tmp_path / "private")
    sources.review_value(
        profile, "personal.statement", 'Line one\nLine two "quoted"', "Direct applicant text"
    )
    sources.review_value(profile, "personal.explicit_choice", True, "Direct applicant choice")
    validate_sources(profile)
    assert resolve(profile, "personal.statement") == 'Line one\nLine two "quoted"'
    assert resolve(profile, "personal.explicit_choice") is True
