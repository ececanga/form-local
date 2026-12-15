from applylocal.adapters.jobbnorge import JobbnorgeAdapter
from applylocal.engine import Engine, menu_value
from applylocal.storage import private_destination
import pytest


def test_slotted_month_ignores_stale_attribute_and_style(page, profile):
    page.set_content("""<div role="menu" aria-label="From month" button-text="January" id="month">
      <span slot="current" id="current">January</span>
      <div slot="items" role="menuitem" hidden onclick="setTimeout(()=>{document.getElementById('current').textContent='May';document.getElementById('month').setAttribute('button-text','May');this.hidden=true},100)">May</div>
      </div><script>
      document.getElementById('month').attachShadow({mode:'open'}).innerHTML=
      '<style>button{color:black}</style><button><slot name=current></slot></button><slot name=items></slot>';
      </script>""")
    # Build the handler separately to avoid quoting inside HTML attributes.
    page.get_by_role("button", name="January", exact=True).evaluate(
        "e=>e.onclick=()=>e.getRootNode().host.querySelector('[role=menuitem]').hidden=false"
    )
    field = page.get_by_role("menu", name="From month", exact=True)
    assert menu_value(field) == "January"
    engine = Engine(page, profile, JobbnorgeAdapter(), apply=True)
    result = engine.fill_one(
        {
            "path": "education.0.end_date",
            "date_part": "month",
            "option_map": {"05": "May"},
            "replace_if": "January",
            "locator": {"by": "role", "role": "menu", "name": "From month"},
        }
    )
    assert result["status"] == "filled", result
    assert field.get_attribute("button-text") == "May"
    assert menu_value(field) == "May"
    assert (
        engine.fill_one(
            {
                "path": "education.0.end_date",
                "date_part": "month",
                "option_map": {"05": "May"},
                "locator": {"by": "role", "role": "menu", "name": "From month"},
            }
        )["status"]
        == "unchanged"
    )


def test_private_artifacts_cannot_be_written_into_tracked_code():
    with pytest.raises(ValueError, match="excluded from Git"):
        private_destination("applicant-output.json")
