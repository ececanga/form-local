# FormLocal

[![CI](https://github.com/ececanga/form-local/actions/workflows/ci.yml/badge.svg)](https://github.com/ececanga/form-local/actions/workflows/ci.yml)

**Local browser form automation with evidence, preview and human review.**

FormLocal uses Python and Playwright to inspect web forms and fill verified data.
Bring your own JSON, local documents and reviewed mappings. Keep source evidence,
profiles, reports and Chrome authentication on your machine. Final submission is manual.

Use it for event registrations, supplier intake, profile updates and other structured
data-entry workflows. Job applications are one supported use case through a dedicated
Jobbnorge adapter. This project was originally called ApplyLocal.

> Beta software. A form needs an approved host and reviewed mapping; FormLocal does
> not automatically understand every website. There is no LLM service, cloud OCR or telemetry.

![Local review workspace with fictional source data](docs/assets/review.png)

[Watch the earlier review walkthrough (v0.3 interface)](https://github.com/ececanga/form-local/releases/download/v0.3.0/formlocal-walkthrough.webm)
· [Release notes](CHANGELOG.md) · [Validation coverage](docs/validation.md)

## What it demonstrates

- A domain-independent `data` tree: nested fields, numeric and boolean values,
  multiple selections, and arbitrary repeatable records.
- Local JSON/PDF/DOCX/TXT/Markdown ingestion, source quotations and file hashes.
  Imported candidates require explicit review before they can be filled.
- Accessible Playwright locators and semantic group scopes, including open shadow roots.
- Dry runs by default, exact option matching, native constraints, date precision,
  dependent dropdowns and post-write readback.
- Existing-value conflict protection, reviewed replacements and duplicate prevention.
- A separate Chrome profile, manual login and final submission, and local audit reports.
- Platform adapters that customize discovery and editor workflows without changing
  the evidence or fill engine.

## Desktop beta

The desktop launcher bundles Python and the Playwright driver. A four-step guide
walks through opening the form, adding documents, reviewing details, and previewing
before filling. Paste a form URL and log in manually in the separate Chrome window;
connection ports are managed for you. Technical options live under Settings & help.
Use **Choose on page** to click a target field, review its semantic label/group,
and save the mapping explicitly. A fictional event form provides first-run practice.

The beta adds separate workspaces, encrypted backup/restore, profile deletion and
opt-in local pilot measurements with a redacted export. **Working files remain
plaintext**; encrypted backups do not provide an integrated local vault.

[Desktop setup and data controls](docs/desktop.md) ·
[Five-person pilot protocol](docs/beta-pilot.md) ·
[Native build workflow](https://github.com/ececanga/form-local/actions/workflows/desktop.yml)

Native macOS and Windows test installers are labeled **unsigned-testing**. Signed
public distribution requires code-signing credentials and macOS notarization.
Do not disable OS protections to run a test installer. Developers can run the
source UI or desktop launcher:

```sh
python -m pip install -e '.[dev]'
formlocal-desktop
```

Google Chrome must already be installed. The desktop app stores data in your OS
application-data directory, outside the installation; the CLI retains `.local-data/`.
See the desktop guide for exact locations, recovery limits and browser-data cleanup.

## Install and try the demo

Python 3.11+ is required. Google Chrome is used for real forms; isolated Chromium is
used for tests and the synthetic demo.

```sh
git clone https://github.com/ececanga/form-local.git
cd form-local
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m playwright install chromium
formlocal doctor
formlocal ui --workspace my-form
```

The local review workspace opens in a dedicated **Chrome** profile with sync
disabled. Follow the four steps: paste the form address, open Chrome and sign in,
find its fields, read your documents, and confirm each needed detail and field choice.
Preview the changes, then explicitly approve filling. Hostname approval and browser
ports are managed automatically; advanced options remain available. Final submission
stays manual.

Each named workspace keeps its own documents, profile, mappings and reports under
`.local-data/workspaces/<name>/`. Reopening it restores the reviewed data; applying
always requires a fresh preview. Keep the private UI URL local. The server binds
only to `127.0.0.1`, requires a session token for data access and rejects cross-origin
requests. `--no-open` prints the URL without opening a window.
See [the guided workflow](docs/review-ui.md) for field selection and mapping details.

On Windows, activate the environment with `.venv\Scripts\Activate.ps1`; on
macOS/Linux, use `source .venv/bin/activate` as shown above.

For an automatic fictional demonstration:

```sh
formlocal demo --headless
formlocal demo --headless --record
```

The demo serves a fictional event-registration form on loopback. It previews and
fills contact and registration data, selects two workshop records, preserves an
intentional surname conflict and runs again without adding duplicates. It checks
that the form is never submitted. Reports and a screenshot go to `.local-data/demo/`.

For an interactive demonstration, run `formlocal demo`. It opens a dedicated Chrome
window and prints preview/fill commands to use in a second terminal. Ctrl+C stops
the local server; Chrome stays open. No credentials or external service are needed.
The [supplier-intake fixture](tests/fixtures/vendor_intake.html) additionally exercises
numeric fields, multiple selections and dependent dropdowns in browser tests.

The [walkthrough recorder](scripts/record_walkthrough.py) reproduces the UI video
with fictional data and loopback-only traffic. Runtime videos remain Git-ignored;
the reviewed fictional recording is distributed as a release asset.

## Fill a form from your own data

**1. Import structured values or create an empty profile.**

```sh
formlocal extract '/path/to/company-data.json'
# Alternatively: formlocal init
```

A JSON source is an object with lowercase snake_case keys. It may contain nested
objects, scalar values, lists of scalar choices, or lists of record objects:

```json
{
  "company": {"legal_name": "Example Instruments", "registration_id": "EX-42"},
  "contact": {"email": "contact@example.test"},
  "services": {"tags": ["Calibration", "Maintenance"], "team_size": 12},
  "offices": [{"name": "Main office", "city": "Example City"}]
}
```

The profile places these values under `data`, so a field path is
`data.company.legal_name` or `data.offices.0.city`. Imported fields start as
`needs_review`. Missing values, conflicting sources and incompatible data shapes
are not guessed or silently combined.

PDF/DOCX/TXT/Markdown files are extracted locally. Text, Markdown and JSON sources
must use UTF-8 encoding. Common CV layouts have additional
recruitment-specific heuristics; arbitrary prose is retained for review rather than
advertised as automatic semantic extraction. Image-only PDFs need local OCR or
manual transcription. The supplied [vendor data](examples/vendor_data.json) is fictional.

**2. Confirm values against their sources.**

```sh
formlocal review data.company.legal_name 'Example Instruments' --note 'Checked against company record'
formlocal review data.services.team_size 12 --json-value --note 'Confirmed team size'
formlocal review data.services.tags '["Calibration", "Maintenance"]' --json-value --note 'Confirmed services'
```

Review `.local-data/profile.json` alongside the original documents. Confirm each
needed field, including every repeated record. `review` records local evidence and
retains previous values. It can also add omitted fields or records in index order.
Only confirm facts you know. Null remains missing information; year-only dates are
never expanded into invented months or days. Personal declarations and consent
choices require explicit boolean confirmation.

**3. Open the site and log in manually.**

```sh
formlocal browser --url 'https://forms.example.org/vendor' --allow-host forms.example.org
```

Approve the exact hostname on each browser/inspect/fill command. Wildcard domains
are refused. HTTPS is required except for loopback demo addresses. Known Jobbnorge
hosts are recognized automatically. Set `FORMLOCAL_CHROME` if Chrome is not found.

The default debugging port is `9223`. An ordinary Chrome session cannot be attached
retroactively. FormLocal never copies cookies from your regular profile. Keep sync
disabled in the dedicated profile; handle login, MFA and CAPTCHA yourself.
The launcher includes macOS, Linux and Windows paths; automated CI runs on all three.

**4. Inspect, review the mapping, then preview.**

```sh
formlocal inspect --page-url 'https://forms.example.org/vendor' --allow-host forms.example.org
formlocal fill --page-url 'https://forms.example.org/vendor' --allow-host forms.example.org
```

Inspection writes `.local-data/inventory.json` and `mapping.json`. When a profile is
available, suggestions use actual field keys and configured aliases. Duplicate leaf
names, unknown labels and repeatable-record editors require explicit mapping.
An existing mapping is preserved; new suggestions go to `mapping.suggested.json`.

The default fill command only produces `.local-data/dry_run_report.json`. A dependent
child dropdown may remain unresolved during preview until its parent is selected
in an applied run. Review sources, locators, field constraints and the report.

**5. Apply reviewed changes and finish yourself.**

```sh
formlocal fill --page-url 'https://forms.example.org/vendor' --allow-host forms.example.org --apply
```

Read `.local-data/fill_report.json` and inspect the visible form. Matching existing
values are skipped; conflicting values are preserved. Chrome stays open on normal
completion and errors. Upload attachments and perform final submission manually.
Saving a configured record may persist it on the site. Sites may also autosave on
normal input events, so `--apply` is always an explicit decision.

Every preview and applied run also writes a standalone private HTML report beside
its JSON report. Open it locally to see field-by-field outcomes and conflict values.
Convert an existing report with `formlocal report --input .local-data/fill_report.json`.

Exit codes: `0` completed; `1` stopped with details in a private error report;
`2` at least one field needs review or conflict resolution.

## Setup and configuration checks

```sh
formlocal doctor
formlocal doctor --endpoint http://127.0.0.1:9223
formlocal validate --profile .local-data/profile.json --mapping .local-data/mapping.json
```

`doctor` checks Python, installed dependencies, Chrome and demo Chromium; the optional
endpoint check is read-only. `validate` checks profile structure, source hashes and
quotations, mapped fields, semantic locators and repeater configuration without
connecting to a form. Errors identify the affected path. Unreviewed unmapped values
are warnings; a binding to an unresolved value is an error. Both commands support
`--json`; an unsuccessful check exits with code `2`.

## Mappings and repeated records

A binding ties a source field to an exact accessible locator:

```json
{
  "path": "data.company.legal_name",
  "locator": {
    "by": "label", "name": "Legal name",
    "scope": {"role": "group", "name": "Company"}
  }
}
```

A mapping belongs to one exact page URL. Process parents before dependent selectors.
Ambiguous labels need a unique group/dialog scope; there are no positional or CSS
action fallbacks. Custom searchable comboboxes may use `searchable: true`.
Cross-origin frames outside the adapter's approved hosts are excluded.

Native options must match exactly. Use `option_map` only for reviewed translations
or site terminology. Dates support `YYYY`, `YYYY-MM`, `MM/YYYY`, `DD.MM.YYYY`,
`DD/MM/YYYY`, `YYYY-MM-DD`, or a separate `date_part` for year/month/day controls.
No value is truncated to satisfy a site limit.

Replacing a conflict requires `replace_if` matching the exact current value (an
array of option values for native selects). For radio groups it must match the
selected choice's label; clearing an already checked checkbox needs `replace_if: true`.
Concurrent changes detected during preflight stop that write.

Repeaters accept any record-list path such as `data.workshops` or `data.offices`.
Configure an accessible identity, identity fields, a reviewed existing-summary marker,
Add action, editor scope, fields and optional scoped Save action. Unknown existing
records or a changed summary stop additions. Missing mapped source fields stop
before opening an editor. Without a Save mapping the record stays open for manual saving.
See [the working demo mapping](examples/mapping.json) and [adapter development](docs/adapters.md).

## Adapter support

| Workflow | Status |
| --- | --- |
| Generic accessible forms | Domain-independent data and reviewed semantic mappings; tested with fictional event registration and supplier intake. Each real site still needs inspection. |
| Jobbnorge | Dedicated CV editor used in a real application; education, employment, languages, certifications, references and commissions. See [the Jobbnorge guide](docs/jobbnorge.md). |
| Wikipedia public search | Live-verified in Chrome on 2026-12-20: search text, language selector, unchanged preview, applied readback, unchanged rerun and zero submit events. A small public-form check, not proof of complex editor support. |
| Varbi, ReachMee, Workday | Dedicated workflows are not implemented or live-tested. |

## Architecture

```mermaid
flowchart LR
    J[Local JSON and documents] --> E[Ingestion and source evidence]
    E --> P[Reusable data profile]
    U[User confirmation] --> P
    C[Chrome with manual login] --> I[Semantic form inventory]
    I --> A[Generic or platform adapter]
    A --> M[Reviewed mapping]
    P --> F[Validation and fill engine]
    M --> F
    F --> R[Local audit report]
    F --> C
    C --> H[Human review and final submission]
```

## Privacy and boundaries

- Runtime data stays under Git-ignored `.local-data/`. POSIX directories/files use
  `0700`/`0600`; Windows users should also use suitable account permissions and ACLs.
- Profile and mapping CLI paths must remain inside the data directory.
  `FORMLOCAL_DATA_DIR` changes it; keep custom directories private, outside synced
  folders and excluded from Git. `FORMLOCAL_CHROME` configures the browser executable.
- No original documents, personal profiles, sessions or production screenshots are
  in this repository. Public examples, fixtures and the screenshot are fictional.
- No model APIs, analytics or cloud OCR are called. Real browser traffic still goes
  to the site you opened. Tests and the demo do not use real recruitment accounts.
- CDP endpoints must be loopback-only. Local processes with port access can control
  that Chrome session. Close the dedicated browser when finished.
- Authentication, CAPTCHA, attachments and final submission remain manual. FormLocal
  does not bypass security controls, click final Submit/Send/Apply controls or call
  `form.submit()`. Record saves and a site's own autosave behavior are distinct.

## Development

```sh
python -m pytest -q
ruff check .
ruff format --check .
formlocal demo --headless
python -m build
```

CI runs browser regression tests, public-artifact checks, lint, the fictional demo
and packaging on Linux (Python 3.11 and 3.13), macOS and Windows (Python 3.13).
See [CONTRIBUTING.md](CONTRIBUTING.md) before
sharing a fixture or report. Never attach real data or browser profiles.

## Migrating from ApplyLocal

`formlocal` is the primary command; `applylocal` remains a compatible alias. Existing
schema-v1 profiles and Jobbnorge field paths still work. If `profile.json` does not
exist, CLI commands can find the old `.local-data/applicant_profile.json`. The old
`APPLYLOCAL_DATA_DIR` and `APPLYLOCAL_CHROME` variables remain fallback aliases.
The Python module is still `applylocal` so existing imports keep working.

An existing clone can keep its local folder name. Update its remote with:

```sh
git remote set-url origin https://github.com/ececanga/form-local.git
```

## Next steps

Signed distribution and the external pilot come next. A keychain-backed local vault,
a Chrome side panel with a local companion, more complex non-recruitment workflows,
additional platform editors, local OCR and commercial features remain future work.
Demand, repeat usage and willingness to pay have not been validated.

Independent software portfolio project; not affiliated with recruitment platforms.
