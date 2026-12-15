import copy

from applylocal.adapters.jobbnorge import JobbnorgeAdapter
from applylocal.adapters.jobbnorge_cv import JobbnorgeCV
from applylocal.engine import Engine


def test_live_adapter_multiple_records_and_journal_protection(page, profile, tmp_path):
    datum = profile["personal"]["first_name"]
    profile["references"] = []
    for name in ["Alex", "Example"]:
        row = {}
        for key, value in {
            "name": name,
            "company": "Test University",
            "title": "M.Sc.",
            "email": "alex@example.test",
            "phone": "+123456789",
        }.items():
            row[key] = {**copy.deepcopy(datum), "value": value}
        profile["references"].append(row)
    page.set_content("""<a href="cv#refs">References</a><div id="refs">
      <div id="records"></div><button type="button" onclick="openEditor()">Add</button></div>
      <script>function openEditor(){const d=document.createElement('div');d.id='editor';
       d.innerHTML='<label>Full name *<input required></label><label>Company *<input required></label>'+
       '<label>Title / role *<input required></label><label>E-mail<input type=email></label>'+
       '<label>Mobile telephone *<input required></label><button type=button onclick="saveEntry()">Save</button>';
       document.getElementById('refs').append(d)}
      function saveEntry(){const editor=document.getElementById('editor');const entry=document.createElement('article');
       entry.innerText=Array.from(editor.querySelectorAll('input')).map(e=>e.value).join(' ');
       const b=document.createElement('button');b.innerText='Edit';entry.append(b);
       document.getElementById('records').append(entry);editor.remove()}
      </script>""")

    def run(apply):
        engine = Engine(page, profile, JobbnorgeAdapter(), apply=apply)
        JobbnorgeCV(engine, tmp_path / "progress.json").run(["references"])
        return engine.report

    assert all(r["status"] == "planned" for r in run(False))
    assert page.get_by_role("button", name="Edit", exact=True).count() == 0
    result = run(True)
    assert sum(r["status"] == "entry_saved" for r in result) == 2, result
    assert page.get_by_role("button", name="Edit", exact=True).count() == 2
    assert all(r["status"] == "unchanged" for r in run(True))
    page.get_by_role("article").first.evaluate("e=>e.append(' external edit')")
    assert all(r["status"] == "review" for r in run(True))
    assert page.get_by_role("button", name="Edit", exact=True).count() == 2


def test_live_adapter_requires_month_precision(page, profile, tmp_path):
    page.set_content(
        '<a href="cv#edu">Education</a><div id="edu"><button type="button">Add</button></div>'
    )
    engine = Engine(page, profile, JobbnorgeAdapter(), apply=True)
    JobbnorgeCV(engine, tmp_path / "progress.json").run(["education"])
    assert engine.report[-1]["status"] == "review"
    assert "month/year" in engine.report[-1]["reason"]


def test_shadow_dom_inventory(page):
    from applylocal.inventory import inspect

    page.set_content("""<fieldset><legend>Education</legend><div id="host"></div></fieldset>
      <script>document.getElementById('host').attachShadow({mode:'open'}).innerHTML=
      '<label for="inst">Institution</label><input id="inst" required>';</script>""")
    fields = inspect(page)["frames"][0]["fields"]
    assert len(fields) == 1
    assert fields[0]["label"] == "Institution"
    assert fields[0]["scope"]["name"] == "Education"


def test_saved_period_is_verified_independently_of_editor(page):
    import pytest
    from applylocal.adapters.jobbnorge_cv import verify_saved_period

    page.set_content("<div>sep. 2023 - juni 2026<h2>Computer Science at Test University</h2></div>")
    values = {
        "subject": "Computer Science",
        "institution": "Test University",
        "start_date": "2023-09",
        "end_date": "2026-11",
    }
    with pytest.raises(ValueError, match="summary date differs"):
        verify_saved_period(page, "education", values)
    page.get_by_role("heading").locator("..").evaluate(
        "e=>e.firstChild.textContent='sep. 2023 - nov. 2026'"
    )
    verify_saved_period(page, "education", values)


def test_commissions_require_actual_months_and_use_scoped_fields(page, profile, tmp_path):
    from applylocal.sources import cell

    page.set_content("""<a href="cv#commissions">Commissions</a><div id="commissions">
      <label>The commission title *<input></label><label>Organisation *<input></label>
      <label>From year *<input type="number" value="2025"></label>
      <label>To year *<input type="number" value="2025"></label>
      <div role="menu" aria-label="From month"><button>January</button></div>
      <div role="menu" aria-label="To month"><button>January</button></div></div>""")
    quote = profile["personal"]["first_name"]["evidence"][0]["quote"]
    profile["commissions"] = [
        {
            k: cell(v, "test", quote)
            for k, v in {
                "title": "M.Sc.",
                "organisation": "Test University",
                "start_date": "2024",
                "end_date": "2024",
            }.items()
        }
    ]
    engine = Engine(page, profile, JobbnorgeAdapter(), apply=True)
    adapter = JobbnorgeCV(engine, tmp_path / "progress.json")
    adapter.run(["commissions"])
    assert engine.report[-1]["status"] == "review"
    assert "month/year" in engine.report[-1]["reason"]
    bindings = adapter.bindings("commissions", 0, page.locator("id=commissions"), True)
    assert len(bindings) == 6
    assert all(b["locator"]["scope"] == {"section_link": "Commissions"} for b in bindings)
    assert page.get_by_label("The commission title *").input_value() == ""
