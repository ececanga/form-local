import pytest

from applylocal.adapters.jobbnorge import JobbnorgeAdapter
from applylocal.browser import is_jobbnorge, local_endpoint
from applylocal.engine import Engine, date_value
from applylocal.inventory import inspect


def binding(path, label, **kwargs):
    return {"path": path, "locator": {"by": "label", "name": label}, **kwargs}


def engine(page, profile, apply=True):
    return Engine(page, profile, JobbnorgeAdapter(), apply=apply)


def test_apply_skips_correct_preserves_conflicts_and_never_submits(page, profile):
    page.set_content("""<form onsubmit="window.submitted=true;return false">
      <label>First name<input></label><label>Surname<input value="Another"></label>
      <label>Email<input type="email" value="alex@example.test"></label>
      <button>Submit application</button></form>""")
    e = engine(page, profile)
    assert e.fill_one(binding("personal.first_name", "First name"))["status"] == "filled"
    assert e.fill_one(binding("personal.last_name", "Surname"))["status"] == "conflict"
    assert e.fill_one(binding("personal.email", "Email"))["status"] == "unchanged"
    assert page.get_by_label("Surname").input_value() == "Another"
    assert page.evaluate("window.submitted") is None
    assert e.fill_one(binding("personal.first_name", "First name"))["status"] == "unchanged"


def test_dry_run_changes_nothing(page, profile):
    page.set_content("<label>First name<input></label>")
    assert (
        engine(page, profile, False).fill_one(binding("personal.first_name", "First name"))[
            "status"
        ]
        == "planned"
    )
    assert page.get_by_label("First name").input_value() == ""


def test_required_dates_patterns_and_length(page, profile):
    page.set_content("""<label>Birth date<input type="date"></label>
     <label>First name<input maxlength="2"></label><label>Last name<input pattern="[0-9]+"></label>
     <label>End date<input type="month" max="2024-01"></label>""")
    e = engine(page, profile)
    for path, label in [
        ("personal.birth_date", "Birth date"),
        ("personal.first_name", "First name"),
        ("personal.last_name", "Last name"),
        ("education.0.end_date", "End date"),
    ]:
        assert e.fill_one(binding(path, label))["status"] == "review"
        assert page.get_by_label(label).input_value() == ""


def test_dependent_dropdown_and_dynamic_field(page, profile):
    page.set_content("""<label for="country">Country</label><select id="country" onchange="setTimeout(()=>{
      document.getElementById('d').innerHTML='<option value=msc>M.Sc.</option>';
      document.getElementById('extra').innerHTML='<label>First name<input></label>'},150)">
      <option value="">Select</option><option>Turkish</option></select>
      <label for="d">Degree</label><select id="d"><option value="">Select</option></select><div id="extra"></div>""")
    e = engine(page, profile)
    assert e.fill_one(binding("personal.country", "Country"))["status"] == "filled", e.report
    assert e.fill_one(binding("education.0.degree", "Degree"))["status"] in {"filled", "unchanged"}
    assert e.fill_one(binding("personal.first_name", "First name"))["status"] == "filled"


def test_ambiguous_labels_need_unique_semantic_scope(page, profile):
    page.set_content("""<fieldset><legend>Education</legend><label>Institution<input></label></fieldset>
      <fieldset><legend>Other</legend><label>Institution<input></label></fieldset>""")
    e = engine(page, profile)
    assert e.fill_one(binding("education.0.institution", "Institution"))["status"] == "review"
    b = binding("education.0.institution", "Institution")
    b["locator"]["scope"] = {"role": "group", "name": "Education"}
    assert e.fill_one(b)["status"] == "filled"
    snapshot = inspect(page)
    assert snapshot["frames"][0]["fields"][0]["scope"]["name"] == "Education"


def test_dropdown_conflicts_and_no_fuzzy_options(page, profile):
    page.set_content("""<label>Country<select><option value="" selected>Select</option>
      <option>Turkish Republic</option></select></label>""")
    result = engine(page, profile, False).fill_one(binding("personal.country", "Country"))
    assert result["status"] == "review"
    assert page.get_by_label("Country").input_value() == ""


def test_replace_requires_exact_reviewed_existing_value(page, profile):
    page.set_content('<label>First name<input value="Old"></label>')
    e = engine(page, profile)
    assert (
        e.fill_one(binding("personal.first_name", "First name", replace_if="Different"))["status"]
        == "conflict"
    )
    assert (
        e.fill_one(binding("personal.first_name", "First name", replace_if="Old"))["status"]
        == "filled"
    )


def test_final_actions_are_blocked(page, profile):
    page.set_content(
        "<button>Save and submit application</button><button>Send inn</button><button>Save</button>"
    )
    e = engine(page, profile)
    for name in ["Save and submit application", "Send inn", "Save"]:
        with pytest.raises(ValueError):
            e.click_entry_action({"name": name}, "save")


def test_url_guard_and_local_cdp_only():
    assert is_jobbnorge("https://jobseeker.jobbnorge.no/client/apply/123/cv")
    assert not is_jobbnorge("https://jobbnorge.no.evil.example/cv")
    with pytest.raises(ValueError):
        local_endpoint("https://remote.example:9222")


@pytest.mark.parametrize(
    "raw,typ,fmt,expected",
    [
        ("2024", "text", "YYYY", "2024"),
        ("2024-05", "month", None, "2024-05"),
        ("2024-05-09", "date", None, "2024-05-09"),
        ("2024-05-09", "text", "DD.MM.YYYY", "09.05.2024"),
    ],
)
def test_date_formats(raw, typ, fmt, expected):
    assert date_value(raw, {"type": typ, "placeholder": ""}, {"date_format": fmt}) == expected


def test_year_cannot_be_expanded():
    with pytest.raises(ValueError, match="precision"):
        date_value("2024", {"type": "date", "placeholder": ""}, {})


def test_repeated_entries_saved_then_skipped_without_duplicates(page, profile):
    profile["education"][0].pop("end_date")
    page.set_content("""<section role="region" aria-label="Saved education"></section>
      <button type="button" onclick="document.getElementById('editor').hidden=false">Add education</button>
      <div role="dialog" aria-label="Education editor" id="editor" hidden>
        <label>Institution<input id="inst"></label><label>Degree<input id="degree"></label>
        <label>Subject<input></label><label>From<input placeholder="YYYY"></label>
        <button type="button" onclick="const g=document.createElement('fieldset');
          g.innerHTML='<legend>'+document.getElementById('inst').value+' | '+document.getElementById('degree').value+'</legend>';
          for(const l of this.parentElement.querySelectorAll('label'))g.append(l.cloneNode(true));
          document.querySelector('section').append(g);this.parentElement.hidden=true">Save education</button>
      </div>""")
    repeater = {
        "collection": "education",
        "identity": {"role": "group", "name": "{institution} | {degree}"},
        "identity_fields": ["institution", "degree"],
        "existing_summary": {"role": "region", "name": "Saved education", "expected_text": ""},
        "add": {"name": "Add education"},
        "editor": {"role": "dialog", "name": "Education editor"},
        "save": {"name": "Save education"},
        "fields": {
            key: {
                "locator": {"by": "label", "name": label},
                **({"date_format": "YYYY"} if key == "start_date" else {}),
            }
            for key, label in [
                ("institution", "Institution"),
                ("degree", "Degree"),
                ("subject", "Subject"),
                ("start_date", "From"),
            ]
        },
    }
    e = engine(page, profile)
    e.fill_repeater(repeater)
    assert e.report[-1]["status"] == "entry_saved", e.report
    e.fill_repeater(repeater)
    assert page.get_by_role("group", name="Test University | M.Sc.", exact=True).count() == 1
    assert all(r["status"] == "unchanged" for r in e.report[-4:])
