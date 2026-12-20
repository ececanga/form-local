"""Conservative writes: source checks, semantic locators, no application submission."""

import re
import time
from datetime import date

from playwright.sync_api import Error as PlaywrightError, expect

from .inventory import locate
from .sources import lookup, resolve, validate_sources

PROHIBITED = re.compile(
    r"\b(submit|send|apply|finish|complete|confirm|delete|remove|withdraw|publish)\b|send inn|lever|fullfør|slett|trekk",
    re.I,
)
ADD = re.compile(r"^(add|new|legg til|ny|opprett)\b", re.I)
SAVE = re.compile(r"^(save|lagre)(\b|$)", re.I)

META = """e => ({tag:e.tagName.toLowerCase(),type:e.type||'',role:e.getAttribute('role')||'',
 value:['checkbox','radio'].includes(e.type)?e.checked:(e.value??e.innerText??''),
 checked:e.getAttribute('aria-checked'),indeterminate:!!e.indeterminate,
 disabled:!!e.disabled||e.getAttribute('aria-disabled')==='true',
 readonly:!!e.readOnly,required:!!e.required,min:e.min||'',max:e.max||'',
 pattern:e.pattern||'',placeholder:e.getAttribute('placeholder')||'',
 max_length:e.maxLength??-1,multiple:!!e.multiple,
 options:e.tagName==='SELECT'?Array.from(e.options).map(o=>({label:o.label,value:o.value,disabled:o.disabled,selected:o.selected})):[]})"""


def menu_value(field):
    # innerText excludes text projected through nested web-component slots.
    return field.get_by_role("button").evaluate("""e=>{
      const read=n=>n.nodeType===Node.TEXT_NODE?n.textContent:
        n.nodeType===Node.ELEMENT_NODE&&['STYLE','SCRIPT','SVG'].includes(n.tagName.toUpperCase())?'':
        n.nodeType===Node.ELEMENT_NODE&&n.tagName==='SLOT'?
          n.assignedNodes({flatten:true}).map(read).join(''):
          Array.from((n.shadowRoot||n).childNodes).map(read).join('');
      return read(e).replace(/\\s+/g,' ').trim();
    }""")


def same(a, b, path=""):
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, list) or isinstance(b, list):
        return isinstance(a, list) and isinstance(b, list) and sorted(a) == sorted(b)
    if path.endswith(".phone"):
        return re.sub(r"[^+\d]", "", str(a)) == re.sub(r"[^+\d]", "", str(b))
    if path.endswith(".email"):
        return str(a).strip().casefold() == str(b).strip().casefold()
    return str(a).strip() == str(b).strip()


def radio_selection(field):
    """Read the other selected choice without changing the radio group."""
    return field.evaluate("""e => {
      const group=e.closest('[role="radiogroup"],[role="group"],fieldset');
      const pool=e.type==='radio' && e.name
        ? Array.from((e.form || e.getRootNode()).querySelectorAll('input[type="radio"]'))
            .filter(x=>x.name===e.name)
        : group ? Array.from(group.querySelectorAll('[role="radio"],input[type="radio"]')) : [];
      const other=pool.find(x=>x!==e && (x.checked || x.getAttribute('aria-checked')==='true'));
      return other ? (other.getAttribute('aria-label') ||
        Array.from(other.labels||[]).map(x=>x.innerText).join(' ') || other.value || other.innerText).trim() : null;
    }""")


def date_value(raw, meta, binding):
    raw = str(raw)
    match = re.fullmatch(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", raw)
    if not match:
        raise ValueError(
            "Date needs source-backed ISO year/month/day; ongoing dates require a separate explicit field"
        )
    year, month, day = match.groups()
    if not 1 <= int(year) <= 9999:
        raise ValueError("Invalid source year")
    if month and not 1 <= int(month) <= 12:
        raise ValueError("Invalid source month")
    if day:
        date(int(year), int(month), int(day))
    part = binding.get("date_part")
    if part:
        parts = {"year": year, "month": month, "day": day}
        if part not in parts or parts[part] is None:
            raise ValueError("Source has insufficient date precision for this selector")
        return parts[part]
    fmt = binding.get("date_format")
    if meta["type"] == "date":
        fmt = "YYYY-MM-DD"
    elif meta["type"] == "month":
        fmt = "YYYY-MM"
    elif not fmt:
        hint = meta["placeholder"].upper()
        fmt = (
            hint
            if hint in {"YYYY", "YYYY-MM", "MM/YYYY", "DD.MM.YYYY", "DD/MM/YYYY", "YYYY-MM-DD"}
            else None
        )
    if not fmt:
        raise ValueError("Date format is unknown; inspect site help and set date_format explicitly")
    if ("MM" in fmt and not month) or ("DD" in fmt and not day):
        raise ValueError("Source has insufficient date precision; no month/day will be invented")
    if fmt not in {"YYYY", "YYYY-MM", "MM/YYYY", "DD.MM.YYYY", "DD/MM/YYYY", "YYYY-MM-DD"}:
        raise ValueError("Unsupported explicit date format")
    return fmt.replace("YYYY", year).replace("MM", month or "").replace("DD", day or "")


def option_values(meta, value):
    values = value if isinstance(value, list) else [value]
    selected = []
    for desired in values:
        # Prefer exact visible labels. A reviewed binding may explicitly supply option values.
        matches = [
            o for o in meta["options"] if not o["disabled"] and o["label"].strip() == str(desired)
        ]
        if not matches:
            matches = [
                o for o in meta["options"] if not o["disabled"] and o["value"] == str(desired)
            ]
        if len(matches) != 1:
            raise ValueError("No unique exact dropdown option; review the available labels")
        selected.append(matches[0]["value"])
    if len(selected) > 1 and not meta["multiple"]:
        raise ValueError("Field does not support multiple selections")
    return selected


def empty(meta):
    if meta["tag"] == "select":
        selected = [o for o in meta["options"] if o["selected"]]
        return not selected or all(
            not o["value"]
            or o["disabled"]
            or re.fullmatch(
                r"(please )?(select|choose)( an?| your)?( option| country| language)?[ .…-]*|velg.*",
                o["label"],
                re.I,
            )
            for o in selected
        )
    if meta["role"] == "combobox":
        return not str(meta["value"]).strip() or meta["value"] == meta["placeholder"]
    return meta["value"] == "" or meta["value"] is None


class Engine:
    def __init__(self, page, profile, adapter, apply=False, audit=None):
        self.page, self.profile, self.adapter, self.apply = page, profile, adapter, apply
        self.page_url = page.url
        self.report = []
        self.audit = audit or (lambda _: None)
        validate_sources(profile)

    def guard(self):
        validate_sources(self.profile)
        if self.page.url != self.page_url:
            raise ValueError("Page URL changed; stop and inspect the new form before continuing")
        if not self.adapter.accepts(self.page.url):
            raise ValueError("Page left the approved application site; reopen the reviewed step")
        if re.search(r"/(?:login|signin|sign-in|auth)(?:/|\?|$)", self.page.url, re.I):
            raise ValueError("Authentication page: please log in manually")
        # Only visible challenges matter. Never interact with CAPTCHA or challenge frames.
        for frame in self.page.frames:
            if re.search(r"captcha|challenges\.cloudflare", frame.url, re.I):
                element = frame.frame_element() if frame != self.page.main_frame else None
                if element and element.is_visible():
                    raise ValueError("Security challenge visible; handle it manually")

    def record(self, path, status, reason="", **extra):
        item = {"path": path, "status": status, "reason": reason, **extra}
        self.report.append(item)
        self.audit(self.report)
        return item

    def fill_one(self, binding):
        path = binding["path"]
        try:
            self.guard()
            value = resolve(self.profile, path)
            field = locate(self.page, binding["locator"], self.adapter.accepts)
            field.scroll_into_view_if_needed(timeout=3000)
            self.guard()
            meta = field.evaluate(META)
            if meta["disabled"] or meta["readonly"]:
                return self.record(path, "review", "Field is disabled or read-only")
            if meta["checked"] == "mixed" or meta["indeterminate"]:
                return self.record(
                    path, "review", "Mixed/indeterminate checkbox requires manual review"
                )
            if meta["type"] in {"file", "password", "submit", "button", "reset", "hidden"}:
                return self.record(
                    path, "review", "Attachments and security/action fields require manual handling"
                )
            if path.endswith(("_date", ".date")) or binding.get("date_part"):
                value = date_value(value, meta, binding)
            if "option_map" in binding:
                # Explicitly reviewed translations, e.g. Native -> Mother tongue.
                value = binding["option_map"].get(str(value), value)
            if "choice_when" in binding:
                if value != binding["choice_when"]:
                    raise ValueError("Source does not support this explicit radio/checkbox choice")
                value = True
            expected = value
            current = meta["value"]
            if meta["tag"] == "select":
                deadline = time.monotonic() + (3 if self.apply else 0)
                while True:
                    try:
                        expected = option_values(meta, value)
                        break
                    except ValueError:
                        if time.monotonic() >= deadline:
                            raise
                        self.page.wait_for_timeout(100)
                        meta = field.evaluate(META)
                current = [o["value"] for o in meta["options"] if o["selected"]]
            if meta["role"] in {"checkbox", "radio"}:
                current = meta["checked"] == "true"
            if meta["role"] == "menu":
                current = field.get_attribute("button-text") or menu_value(field)
            if same(current, expected, path):
                return self.record(
                    path,
                    "unchanged",
                    "Existing value matches source",
                    current=current,
                    source_value=value,
                )
            is_check = meta["type"] in {"checkbox", "radio"} or meta["role"] in {
                "checkbox",
                "radio",
            }
            if is_check and not isinstance(value, bool):
                raise ValueError("Checkbox/radio requires an explicit source-backed boolean")
            other_choice = None
            if meta["type"] == "radio" or meta["role"] == "radio":
                other_choice = radio_selection(field)
                if other_choice and binding.get("replace_if") != other_choice:
                    return self.record(
                        path,
                        "conflict",
                        "Another radio choice is selected; retained for review",
                        current=other_choice,
                        source_value=value,
                    )
            elif (
                is_check
                and current is True
                and value is False
                and binding.get("replace_if") is not True
            ):
                return self.record(
                    path,
                    "conflict",
                    "Existing checked value differs; retained for review",
                    current=current,
                    source_value=value,
                )
            if not is_check and not empty(meta):
                approved = binding.get("replace_if")
                if approved is None or not same(current, approved, path):
                    return self.record(
                        path,
                        "conflict",
                        "Existing value differs; retained for review",
                        current=current,
                        source_value=value,
                    )
            if (
                not is_check
                and meta["tag"] != "select"
                and meta["role"] not in {"combobox", "menu"}
            ):
                if not isinstance(value, str):
                    value = str(value)
                if (
                    meta["max_length"] >= 0
                    and len(value.encode("utf-16-le")) // 2 > meta["max_length"]
                ):
                    raise ValueError("Source value exceeds maximum length; no truncation performed")
                # A detached clone validates native min/max/pattern/type/step constraints without modifying the page.
                valid = field.evaluate(
                    """(e,v) => { const c=e.cloneNode(true); c.value=v;
                  return !c.validity || c.validity.valid; }""",
                    value,
                )
                if not valid:
                    raise ValueError(
                        "Value violates site type, date range, pattern or numeric constraints"
                    )
            if not self.apply:
                return self.record(
                    path,
                    "planned",
                    "Source verified; field can be populated",
                    current=current,
                    source_value=value,
                )
            # Recheck existing value after preflight so concurrent user edits are preserved.
            self.guard()
            latest = field.evaluate(META)
            if latest != meta:
                raise ValueError("Field changed during preflight; inspect again")
            if (meta["type"] == "radio" or meta["role"] == "radio") and radio_selection(
                field
            ) != other_choice:
                raise ValueError("Radio group changed during preflight; inspect again")
            if is_check:
                if meta["type"] == "radio" or meta["role"] == "radio":
                    if not value:
                        raise ValueError("Cannot clear a radio choice automatically")
                field.set_checked(value, timeout=5000)
            elif meta["tag"] == "select":
                field.select_option(value=expected, timeout=5000)
            elif meta["role"] == "combobox":
                field.click(timeout=5000)
                if binding.get("searchable"):
                    field.fill(str(value), timeout=5000)
                option = self.page.get_by_role("option", name=str(value), exact=True).filter(
                    visible=True
                )
                option.wait_for(state="visible", timeout=5000)
                if option.count() != 1:
                    raise ValueError("Custom dropdown option is ambiguous")
                option.click(timeout=5000)
            elif meta["role"] == "menu":
                item = field.get_by_role("menuitem", name=str(value), exact=True)
                if not item.is_visible():
                    field.get_by_role("button").click(timeout=5000)
                item.wait_for(state="visible", timeout=5000)
                if item.count() != 1:
                    raise ValueError("Date menu option is ambiguous")
                item.click(timeout=5000)
                expect(field.get_by_role("button", name=str(value), exact=True)).to_be_visible(
                    timeout=5000
                )
                if field.get_attribute("button-text") is not None:
                    # The Vue-bound attribute must update too: the custom element
                    # can change its display before the enclosing form commits it.
                    expect(field).to_have_attribute("button-text", str(value), timeout=5000)
            else:
                field.fill(value, timeout=5000)
            # Blur triggers normal framework change handlers; never press Enter.
            field.evaluate("e => e.blur()")
            self.guard()
            after = field.evaluate(META)
            if meta["tag"] == "select":
                observed = [o["value"] for o in after["options"] if o["selected"]]
            elif is_check:
                observed = (
                    after["value"]
                    if meta["type"] in {"checkbox", "radio"}
                    else after["checked"] == "true"
                )
            elif meta["role"] == "menu":
                observed = menu_value(field)
            else:
                observed = after["value"]
            if not same(observed, expected, path):
                raise ValueError(
                    "Site transformed/rejected the value; review field before continuing"
                )
            return self.record(
                path,
                "filled",
                "Filled and read back against source",
                current=current,
                source_value=value,
            )
        except (ValueError, KeyError, IndexError, AssertionError, PlaywrightError) as exc:
            return self.record(path, "review", str(exc))

    def click_entry_action(self, spec, kind):
        self.guard()
        name = re.sub(r"^[^\w]+", "", spec["name"])
        if PROHIBITED.search(name) or not (ADD if kind == "add" else SAVE).search(name):
            raise ValueError("Only explicit Add/New and scoped Save entry actions are allowed")
        if kind == "save" and not spec.get("scope"):
            raise ValueError("Entry Save must be scoped to an accessible record editor/dialog")
        target = locate(self.page, {**spec, "by": "role", "role": "button"})
        if kind == "add" and target.evaluate("e=>e.type==='submit' && !!e.form"):
            raise ValueError("Add action is a form submit; open it manually")
        self.guard()
        target.click(timeout=5000)
        self.guard()

    def fill_repeater(self, config):
        """Explicit site-specific editors; refuse duplicates without a unique semantic identity."""
        collection = config["collection"]
        records = lookup(self.profile, collection)
        if not isinstance(records, list) or not all(isinstance(row, dict) for row in records):
            raise ValueError("Repeatable collection must resolve to a list of records")
        for index, row in enumerate(records):
            prefix = f"{collection}.{index}"
            try:
                self.guard()
                for key in config["fields"]:
                    if key not in row:
                        raise ValueError(f"Missing source-backed record field: {key}")
                identity = config["identity"]
                identity_text = identity["name"].format(
                    **{k: resolve(self.profile, f"{prefix}.{k}") for k in config["identity_fields"]}
                )
                identity_locator = self.page.get_by_role(
                    identity["role"], name=identity_text, exact=True
                ).filter(visible=True)
                if identity_locator.count() > 1:
                    raise ValueError(
                        "Multiple existing entries share this identity; review manually"
                    )
                exists = identity_locator.count() == 1
                if exists:
                    # Existing entry fields must be editable and individually checked against sources.
                    scope = {"role": identity["role"], "name": identity_text}
                else:
                    # A page fingerprint binds a reviewed existing-entry inventory to this run.
                    # Never infer an empty history simply because an accessible group is absent.
                    marker = config.get("existing_summary")
                    if not marker:
                        raise ValueError(
                            "Existing entries have not been inventoried; configure existing_summary before adding"
                        )
                    summary = self.page.get_by_role(marker["role"], name=marker["name"], exact=True)
                    if summary.count() != 1 or summary.inner_text() != marker["expected_text"]:
                        raise ValueError(
                            "Existing entry summary changed; inspect it to prevent duplicate records"
                        )
                    if not self.apply:
                        self.record(
                            prefix,
                            "planned",
                            "Would open a new record; editor inspected only during apply",
                        )
                        continue
                    self.click_entry_action(config["add"], "add")
                    scope = config["editor"]
                results = []
                for key, spec in config["fields"].items():
                    if key not in row:
                        continue
                    binding = {"path": f"{prefix}.{key}", **spec}
                    binding["locator"] = {**binding["locator"], "scope": scope}
                    results.append(self.fill_one(binding))
                problems = any(
                    r["status"] not in {"filled", "unchanged", "planned"} for r in results
                )
                if problems:
                    self.record(
                        prefix,
                        "review",
                        "Editor retained; resolve missing/conflicting values and save manually",
                    )
                    break
                if not exists and self.apply:
                    if not config.get("save"):
                        self.record(
                            prefix,
                            "review",
                            "Entry filled; save this record manually before continuing",
                        )
                        break
                    save = {**config["save"], "scope": scope}
                    self.click_entry_action(save, "save")
                    identity_locator.wait_for(state="visible", timeout=5000)
                    # Refresh only after the newly saved unique identity is visible.
                    marker["expected_text"] = summary.inner_text()
                    self.record(
                        prefix, "entry_saved", "Record saved; final form has not been submitted"
                    )
            except (ValueError, KeyError, PlaywrightError) as exc:
                self.record(prefix, "review", str(exc))
                break

    def run(self, mapping):
        if mapping.get("platform", self.adapter.name) != self.adapter.name:
            raise ValueError("Mapping belongs to a different platform")
        if mapping.get("page_url") != self.page.url:
            raise ValueError("Mapping belongs to another URL. Inspect this form step first.")
        self.guard()
        for binding in mapping.get("bindings", []):
            self.fill_one(binding)
        for config in mapping.get("repeaters", []):
            self.fill_repeater(config)
        return self.report
