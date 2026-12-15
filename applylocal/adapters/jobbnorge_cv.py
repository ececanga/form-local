"""Adapter for the inspected Jobbnorge jobseeker CV editor (December 2026).

CV section boundaries come from accessible navigation links' fragment targets.
All field and button actions use exact accessible roles/names. A local journal
binds saved entries to source fingerprints and the observed section text.
"""

import hashlib
import json
import re
from urllib.parse import urlparse

from playwright.sync_api import Error as PlaywrightError

from ..engine import menu_value
from ..sources import resolve
from ..storage import DATA, read_json, write_json

MONTHS = dict(
    zip(
        [f"{i:02}" for i in range(1, 13)],
        [
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ],
    )
)
SECTIONS = {
    "education": "Education",
    "employment": "Work experience",
    "languages": "Languages",
    "references": "References",
    "certifications": "Certificates",
    "commissions": "Commissions",
}
DATED_ROLES = {"education", "employment", "commissions"}
FIELDS = {
    "education": {
        "institution": ("textbox", "School/Educational institution *"),
        "subject": ("textbox", "Course of study"),
        "degree": ("textbox", "Degree"),
        "description_for_form": ("textbox", "Extended description"),
    },
    "employment": {
        "employer": ("textbox", "Employer *"),
        "title": ("textbox", "Stilling *"),
        "description_for_form": ("textbox", "Description"),
    },
    "references": {
        "name": ("textbox", "Full name *"),
        "company": ("textbox", "Company *"),
        "title": ("textbox", "Title / role *"),
        "email": ("textbox", "E-mail"),
        "phone": ("textbox", "Mobile telephone *"),
    },
    "certifications": {
        "name": ("textbox", "Name of certification *"),
        "issuer": ("textbox", "Description"),
    },
    "languages": {"language": ("combobox", "Languages *")},
    "commissions": {
        "title": ("textbox", "The commission title *"),
        "organisation": ("textbox", "Organisation *"),
    },
}
REQUIRED = {
    "education": ["institution", "degree", "subject", "start_date", "end_date"],
    "employment": ["employer", "title", "start_date", "end_date"],
    "references": ["name", "company", "title", "phone"],
    "certifications": ["name", "date"],
    "languages": ["language", "written", "verbal"],
    "commissions": ["title", "organisation", "start_date", "end_date"],
}


def section_root(page, section):
    link = page.get_by_role("link", name=section, exact=True)
    if link.count() != 1:
        raise ValueError("Missing unique CV navigation link")
    fragment = urlparse(link.get_attribute("href") or "").fragment
    if not fragment or not re.fullmatch(r"[\w-]+", fragment):
        raise ValueError("Invalid CV section navigation target")
    root = page.locator("id=" + fragment)
    if root.count() != 1:
        raise ValueError("Missing unique CV section")
    return root


def fingerprint(values):
    return hashlib.sha256(
        json.dumps(values, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


def verify_saved_period(root, collection, values):
    """Verify persisted summary dates, independently of the custom editor display."""
    if collection not in DATED_ROLES | {"certifications"}:
        return
    title = (
        f"{values['subject']} at {values['institution']}"
        if collection == "education"
        else f"{values['title']} at {values['organisation']}"
        if collection == "commissions"
        else f"{values['title']} at {values['employer']}"
        if collection == "employment"
        else values["name"]
    )
    heading = root.get_by_role("heading", name=title, exact=True)
    if heading.count() != 1:
        raise ValueError("Cannot identify a unique saved entry heading to verify its dates")
    header = re.sub(r"\s+", " ", heading.locator("..").inner_text()).casefold()
    local_months = [
        "jan.",
        "feb.",
        "mars",
        "apr.",
        "mai",
        "juni",
        "juli",
        "aug.",
        "sep.",
        "okt.",
        "nov.",
        "des.",
    ]
    date_keys = ["start_date", "end_date"] if collection != "certifications" else ["date"]
    positions = []
    for key in date_keys:
        year, month = values[key].split("-")
        marker = local_months[int(month) - 1] + " " + year
        position = header.find(marker)
        if position < 0:
            raise ValueError(
                "Persisted CV summary date differs from source; entry retained for review"
            )
        positions.append(position)
    if positions != sorted(positions):
        raise ValueError("Persisted CV summary date order differs from source")


class JobbnorgeCV:
    def __init__(self, engine, journal_path=None):
        self.engine = engine
        self.page = engine.page
        self.journal_path = journal_path or DATA / "cv_progress.json"
        self.journal = read_json(self.journal_path) if self.journal_path.exists() else {}
        self.progress = self.journal.setdefault(self.page.url, {})

    def flush(self):
        if self.engine.apply:
            write_json(self.journal_path, self.journal)

    def bindings(self, collection, index, root, new_entry):
        prefix = f"{collection}.{index}"
        row = self.engine.profile[collection][index]
        scope = {"section_link": SECTIONS[collection]}
        bindings = []
        for key, (role, label) in FIELDS[collection].items():
            if key in row:
                source_key = (
                    "site_language" if key == "language" and "site_language" in row else key
                )
                b = {
                    "path": f"{prefix}.{source_key}",
                    "locator": {"by": "role", "role": role, "name": label, "scope": scope},
                }
                if role == "combobox":
                    b["searchable"] = True
                    # Jobbnorge replaces this label with validation text when empty.
                    # There is exactly one combobox inside the named Languages section.
                    b["locator"].pop("name")
                    if source_key != key:
                        # A reviewed site-specific choice may replace the prior source
                        # term left as an uncommitted search query in this new editor.
                        b["replace_if"] = resolve(self.engine.profile, f"{prefix}.{key}")
                bindings.append(b)
        dates = (
            [("start_date", "From"), ("end_date", "To")]
            if collection in DATED_ROLES
            else [("date", "Issued")]
            if collection == "certifications"
            else []
        )
        for key, label in dates:
            year = root.get_by_role(
                "spinbutton", name=label + " year" + (" *" if label != "Issued" else ""), exact=True
            )
            b = {
                "path": f"{prefix}.{key}",
                "date_part": "year",
                "locator": {
                    "by": "role",
                    "role": "spinbutton",
                    "name": label + " year" + (" *" if label != "Issued" else ""),
                    "scope": scope,
                },
            }
            if new_entry:
                b["replace_if"] = year.input_value()
            bindings.append(b)
            menu = root.get_by_role("menu", name=label + " month", exact=True)
            b = {
                "path": f"{prefix}.{key}",
                "date_part": "month",
                "option_map": MONTHS,
                "locator": {"by": "role", "role": "menu", "name": label + " month", "scope": scope},
            }
            if new_entry:
                b["replace_if"] = menu.get_attribute("button-text") or menu_value(menu)
            bindings.append(b)
        if collection == "languages":
            for key, group in [("written", "Written skills"), ("verbal", "Verbal skills")]:
                value = resolve(self.engine.profile, f"{prefix}.{key}")
                if value not in {"Native language", "Fluent", "Good knowledge", "Basic skills"}:
                    raise ValueError("Language level needs an exact reviewed Jobbnorge choice")
                bindings.append(
                    {
                        "path": f"{prefix}.{key}",
                        "choice_when": value,
                        "locator": {
                            "by": "role",
                            "role": "radio",
                            "name": value,
                            "scope": {"role": "group", "name": group},
                        },
                    }
                )
        return bindings

    def run(self, collections=None):
        if not re.fullmatch(r"/client/apply/\d+/cv", urlparse(self.page.url).path):
            raise ValueError("Open the application CV URL before running the CV adapter")
        for collection in collections or SECTIONS:
            if collection not in SECTIONS:
                raise ValueError("Unknown CV section")
            self.fill_collection(collection)
        return self.engine.report

    def fill_collection(self, collection):
        engine = self.engine
        section = SECTIONS[collection]
        root = section_root(self.page, section)
        state = self.progress.get(collection)
        if not state:
            # Never infer that an existing card is correct or that its fields are empty.
            if root.get_by_role("button", name=re.compile(r"Edit$", re.I)).count():
                engine.record(
                    collection,
                    "review",
                    "Existing CV entries found without a local journal; inspect and reconcile manually",
                )
                return
            state = {"saved": {}, "snapshot": None, "active": None}
            self.progress[collection] = state
        if collection == "languages":
            observed_options = root.get_by_role("option", include_hidden=True).all_text_contents()
            if observed_options:
                state["language_options"] = [s.strip() for s in observed_options]
        for index, row in enumerate(engine.profile.get(collection, [])):
            prefix = f"{collection}.{index}"
            try:
                engine.guard()
                values = {
                    key: resolve(engine.profile, f"{prefix}.{key}") for key in REQUIRED[collection]
                }
                if collection == "languages" and state.get("language_options"):
                    choice = (
                        resolve(engine.profile, f"{prefix}.site_language")
                        if "site_language" in row
                        else values["language"]
                    )
                    if choice not in state["language_options"]:
                        raise ValueError(
                            "Language has no exact site option; specify a reviewed site_language choice"
                        )
                if collection in DATED_ROLES | {"certifications"}:
                    for key in (
                        ["start_date", "end_date"] if collection in DATED_ROLES else ["date"]
                    ):
                        if not re.fullmatch(r"\d{4}-\d{2}", str(values[key])):
                            raise ValueError(
                                "This CV editor requires source-backed month/year dates"
                            )
                identity_keys = {
                    "education": ["institution", "degree", "start_date"],
                    "employment": ["employer", "title", "start_date"],
                    "languages": ["language"],
                    "references": ["name", "company"],
                    "certifications": ["name"],
                    "commissions": ["title", "organisation", "start_date"],
                }[collection]
                identity = fingerprint({k: values[k] for k in identity_keys})
                all_values = {
                    k: v["value"] for k, v in row.items() if v.get("status") == "verified"
                }
                source_hash = fingerprint(all_values)
                saved = state["saved"].get(identity)
                if saved:
                    if saved.get("verification") == "pending":
                        raise ValueError(
                            "Previously saved entry awaits summary verification; reconcile it manually"
                        )
                    if saved["source_hash"] != source_hash:
                        raise ValueError(
                            "Source data changed for a saved entry; review it before any replacement"
                        )
                    if state.get("active") is None and state["snapshot"] != root.inner_text():
                        raise ValueError(
                            "Saved CV section changed; reconcile it before reusing the journal"
                        )
                    engine.record(
                        prefix,
                        "unchanged",
                        "Previously saved from these source values; section matches journal",
                    )
                    continue
                save_button = root.get_by_role("button", name="Save", exact=True)
                open_editor = save_button.count() == 1
                if (
                    not open_editor
                    and state["snapshot"] is not None
                    and root.inner_text() != state["snapshot"]
                ):
                    raise ValueError(
                        "CV section changed since last inspection; stop to prevent duplicate entries"
                    )
                if not engine.apply:
                    engine.record(
                        prefix,
                        "planned",
                        "Source-backed CV entry ready; apply opens and fills its editor",
                    )
                    continue
                if open_editor and state["active"] not in {None, identity}:
                    raise ValueError("An editor for another entry remains open; review it first")
                if open_editor and state["active"] is None:
                    # Adopt only an empty new editor. Existing user drafts are retained.
                    for field in (
                        root.get_by_role("textbox").all() + root.get_by_role("combobox").all()
                    ):
                        if field.input_value().strip():
                            raise ValueError(
                                "Untracked nonempty CV editor; preserving it for your review"
                            )
                if not open_editor:
                    add = root.get_by_role("button", name="\uf067 Add", exact=True)
                    if add.count() != 1:
                        add = root.get_by_role("button", name="Add", exact=True)
                    if add.count() != 1 or add.evaluate("e=>e.type==='submit' && !!e.form"):
                        raise ValueError("Cannot identify a safe unique Add entry action")
                    add.click(timeout=5000)
                    save_button.wait_for(state="visible", timeout=5000)
                fresh = state["active"] is None
                state["active"] = identity
                bindings = self.bindings(collection, index, root, True)
                if fresh:
                    state["active_defaults"] = {
                        b["path"] + ":" + b.get("date_part", ""): b["replace_if"]
                        for b in bindings
                        if "replace_if" in b
                    }
                else:
                    for b in bindings:
                        if "replace_if" in b:
                            initial = state.get("active_defaults", {}).get(
                                b["path"] + ":" + b.get("date_part", "")
                            )
                            if initial is None:
                                b.pop("replace_if")
                            else:
                                b["replace_if"] = initial
                self.flush()
                results = [engine.fill_one(b) for b in bindings]
                if any(r["status"] not in {"filled", "unchanged"} for r in results):
                    engine.record(
                        prefix,
                        "review",
                        "Editor retained because one or more values require review",
                    )
                    break
                # Check all required native controls, including shadow DOM inputs.
                invalid = [
                    f
                    for f in root.get_by_role("textbox").all()
                    + root.get_by_role("spinbutton").all()
                    if not f.evaluate("e=>!e.validity || e.validity.valid")
                ]
                if invalid:
                    raise ValueError(
                        "A required/editor field remains invalid; save it manually after review"
                    )
                engine.click_entry_action(
                    {"name": "Save", "scope": {"section_link": section}}, "save"
                )
                save_button.wait_for(state="hidden", timeout=7000)
                text = root.inner_text()
                state["saved"][identity] = {
                    "source_hash": source_hash,
                    "source_path": prefix,
                    "verification": "pending",
                }
                state["active"] = None
                state.pop("active_defaults", None)
                state["snapshot"] = text
                self.flush()
                if not all(
                    str(values[k]) in text for k in identity_keys if not k.endswith("_date")
                ):
                    raise ValueError("Saved entry could not be verified in the visible CV summary")
                verify_saved_period(root, collection, values)
                state["saved"][identity]["verification"] = "verified"
                self.flush()
                engine.record(
                    prefix,
                    "entry_saved",
                    "Saved CV entry and verified visible summary; application not submitted",
                )
            except (ValueError, KeyError, PlaywrightError) as exc:
                reason = (
                    ("Missing source-backed field: " + str(exc.args[0]))
                    if isinstance(exc, KeyError)
                    else str(exc)
                )
                engine.record(prefix, "review", reason)
                # Missing source data in a closed editor should not block unrelated entries.
                if state.get("active") is not None:
                    break
