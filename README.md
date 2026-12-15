# ApplyLocal

[![CI](https://github.com/ececanga/apply-local/actions/workflows/ci.yml/badge.svg)](https://github.com/ececanga/apply-local/actions/workflows/ci.yml)

**Source-backed application form assistance, with the applicant in control.**

ApplyLocal uses Python and Playwright to inspect recruitment forms, preview changes,
fill verified information and leave the browser open for review. Documents, applicant
profiles, reports and browser authentication stay on your machine. No LLM service or
cloud document processing is required.

Built from a real PhD application workflow on Jobbnorge, then separated into a reusable
engine and platform adapters. The original applicant data is not included.

> Alpha software: use the dry run, inspect the mapping and review every application.
> ApplyLocal never clicks the final application submission control.

![Synthetic application demo](docs/assets/demo.png)

## Why this project

Application forms repeat the same information but rarely use the same controls.
The hard parts are safe reuse, uncertain source data, existing user edits, dynamic
dropdowns and repeated histories. ApplyLocal treats each proposed value as a claim
that needs evidence, rather than assuming every blank should be filled.

- Extract PDF, DOCX, TXT and Markdown locally; extracted candidates require review.
- Keep a reusable applicant profile with source quotations, hashes and review history.
- Discover form controls through labels, roles, semantic groups and open shadow roots.
- Preview by default; use `--apply` to write and read back verified values.
- Preserve differing existing values; replacements require the exact reviewed old value.
- Handle native dates, custom menus, dependent dropdowns and configured repeated entries.
- Save supported CV records without submitting the application.
- Stop for missing evidence, ambiguity, changed sources, authentication or visible challenges.

## Platform support

| Platform | Status |
| --- | --- |
| Jobbnorge | Dedicated adapter for the observed CV editor; education, employment, languages, certifications, references and commissions. Used in a real application. Site changes or other locales may require updates. |
| Other accessible forms | Generic adapter with exact hostname approval and a reviewed mapping. Field filling is reusable; platform workflows are not automatically understood. |
| Varbi, ReachMee, Workday | Dedicated adapters are planned, not implemented or live-tested. |

## Install

Python 3.11+ and Google Chrome are required for real applications.

```sh
git clone https://github.com/ececanga/apply-local.git
cd apply-local
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m playwright install chromium
```

Chromium is used for tests and the synthetic demo. Real applications use a separate
Google Chrome profile. Set `APPLYLOCAL_CHROME` if Chrome is not found automatically.
The launcher includes macOS, Linux and Windows paths; automated CI runs on Linux.

## Try it without an account

```sh
applylocal demo --headless
```

This serves a local fictional form, previews the changes, fills verified synthetic
values, saves two education entries and runs again to check duplicate prevention.
It intentionally preserves one conflicting surname. Reports and a screenshot go to
`.local-data/demo/`. Nothing is sent to a recruitment service.

For an interactive demonstration:

```sh
applylocal demo
```

The command opens a dedicated Chrome window and keeps the local server running until
Ctrl+C. The synthetic profile and mapping remain separate from your applicant profile.
Use the printed commands in a second terminal to preview and fill the demo.

## Use your own application

**1. Open Chrome and log in yourself.** Replace the example ID with your application.

```sh
applylocal browser --url 'https://jobseeker.jobbnorge.no/client/apply/123456/cv'
```

The default debugging port is `9223`. An ordinary Chrome session cannot be attached
retroactively. ApplyLocal does not copy cookies from your regular Chrome profile.
Do not enable Chrome sync in the dedicated profile. Handle login, MFA and CAPTCHA
manually. Keep the application tab open.

**2. Extract your documents and review the candidates.**

```sh
applylocal extract '/path/to/CV.pdf' '/path/to/motivation-letter.docx'
applylocal review personal.first_name Alex --note 'Confirmed by applicant'
applylocal review personal.last_name Example --note 'Confirmed by applicant'
applylocal review education.0.start_date 2022-09 --note 'Applicant confirmed September 2022'
```

Review `.local-data/applicant_profile.json` and the original documents. The parser
recognizes common layouts, not arbitrary CVs. Candidates start as `needs_review`
and cannot be filled until confirmed. Conflicts preserve alternatives. Confirm each
field needed by the form, including descriptions and separate language levels.
Dates are never expanded from a year into invented months or days.

To start without extraction, use `applylocal init`, then `review` to add fields and
ordered entries such as `employment.0.employer`. Personal declarations and consent
choices require explicit confirmation; a boolean can be recorded with `--json-value`.
A scheduled exam is not an awarded certification.

**3. Inspect and preview.**

```sh
applylocal inspect --page-url 'https://jobseeker.jobbnorge.no/client/apply/123456/cv'
applylocal fill --page-url 'https://jobseeker.jobbnorge.no/client/apply/123456/cv'
```

Inspection writes `.local-data/inventory.json` and suggested `mapping.json`. It
preserves an existing mapping and writes new suggestions to `mapping.suggested.json`.
Review the exact labels, sources and scopes before proceeding. The fill command
writes `.local-data/dry_run_report.json` and does not alter field values.

For Jobbnorge's repeated CV editors:

```sh
applylocal cv --page-url 'https://jobseeker.jobbnorge.no/client/apply/123456/cv'
applylocal cv --page-url 'https://jobseeker.jobbnorge.no/client/apply/123456/cv' --sections education employment --apply
```

A local journal ties saved entries to source fingerprints and section snapshots.
Existing entries without a journal require reconciliation; they are never assumed
correct or overwritten. Keep `cv_progress.json` with the profile. Custom month
controls are checked against both their bound value and the persisted summary.
The dedicated CV adapter currently expects closed month/year periods; ongoing
education or employment remains for manual review until its current-role controls
have been inspected and mapped. The generic engine supports explicit boolean mappings.

**4. Fill reviewed fields and finish manually.**

```sh
applylocal fill --page-url 'https://jobseeker.jobbnorge.no/client/apply/123456/cv' --apply
```

Review `.local-data/fill_report.json` and the visible form. File uploads are manual.
Navigate between steps yourself and keep a separate mapping per step using
`--mapping .local-data/personal-mapping.json`. Submit the application yourself.
Chrome is left open on normal completion and errors.

Exit codes: `0` completed; `1` stopped with a private error report; `2` one or more
fields need review or conflict resolution. A preview may report an unresolved
child dropdown until its parent has been selected during an explicitly applied run.

## Generic forms and mappings

For another site, explicitly approve its exact host on **each browser/inspect/fill command**:

```sh
applylocal browser --url 'https://careers.example.org/application' --platform generic --allow-host careers.example.org
applylocal inspect --page-url 'https://careers.example.org/application' --platform generic --allow-host careers.example.org
applylocal fill --page-url 'https://careers.example.org/application' --platform generic --allow-host careers.example.org
```

Inspect that platform's actual editor before applying. No wildcard domains or fuzzy
option matching are used. HTTP is accepted only for loopback demo addresses.

```json
{
  "path": "personal.first_name",
  "locator": {
    "by": "label",
    "name": "First name",
    "scope": {"role": "group", "name": "Personal information"}
  }
}
```

Mappings bind one exact page URL. Fields are processed in order, so a dependent
selector follows its parent. Ambiguous labels need a unique semantic scope; there
are no positional or CSS action fallbacks. Native select options must match exactly.
Custom comboboxes can specify `searchable: true`. Cross-origin frames outside the
adapter's approved hosts are excluded.

Date options: `date_format` supports `YYYY`, `YYYY-MM`, `MM/YYYY`, `DD.MM.YYYY`,
`DD/MM/YYYY` and `YYYY-MM-DD`; `date_part` supports separate year/month/day controls.
Use `option_map` for explicitly reviewed site terminology. To replace a conflicting
value, set `replace_if` to the exact reviewed current value (an array of option
values for native selects). If it changes before filling, replacement is refused. For an already selected radio group, `replace_if` must match the existing choice's label; clearing a checked checkbox requires `replace_if: true`.

Generic repeated entries need reviewed `identity`, `identity_fields`, `existing_summary`,
`add`, `editor`, `fields` and optional `save` configuration. See
[the synthetic mapping](examples/mapping.json) and [adapter development](docs/adapters.md).
A missing save mapping leaves the entry open for manual saving.

## Architecture

```mermaid
flowchart LR
    D[Local documents] --> E[Offline extraction]
    E --> P[Applicant profile + evidence]
    R[Applicant review] --> P
    C[Chrome / manual login] --> I[Semantic inventory]
    I --> A[Platform adapter]
    A --> M[Reviewed mapping]
    P --> F[Validation and fill engine]
    M --> F
    F --> T[Local audit report]
    F --> C
    C --> U[Applicant review and manual submission]
```

Document parsing, evidence verification, browser connection, DOM inventory, write
policy and platform editor workflows are separate modules. New adapters implement
URL approval and mapping suggestions without changing the core fill engine.

## Privacy and boundaries

- No applicant data, original documents, sessions or production screenshots are in this repository.
- Runtime artifacts live under Git-ignored `.local-data/`, with POSIX `0700` directories
  and `0600` files. Windows users should also use a private OS account and suitable ACLs.
- Profile/mapping CLI paths must remain within the configured local data directory.
  `APPLYLOCAL_DATA_DIR` can change it; keep that directory outside synced or public folders
  and add your own Git ignore rule if using a custom location.
- There are no model APIs, analytics or cloud OCR calls. Browser traffic still goes to
  the site you opened. The demo and tests use only fictional information.
- Debugging endpoints are loopback-only. Local processes with access to the debugging
  port can control that Chrome session; close the dedicated browser when finished.
- ApplyLocal does not bypass authentication, CAPTCHA or site restrictions. It does
  not click final Submit/Send/Apply controls or call `form.submit()`.
- Entry saves can persist records on the recruitment site. Sites may also autosave on
  normal input events. This is why `--apply` and review remain explicit.

## Development

```sh
python -m pytest -q
ruff check .
ruff format --check .
python -m build
```

Tests cover dry runs, conflict preservation, evidence tampering, date precision,
dynamic dropdowns, duplicate labels, custom month controls, repeated entries and
submission blocking. The CI workflow runs the synthetic browser tests on Linux.

Read [CONTRIBUTING.md](CONTRIBUTING.md) before sharing fixtures or reports. Use only
fictional data and never attach your real applicant profile or Chrome directory.

## Roadmap

- Dedicated Varbi, ReachMee and Workday adapters, backed by synthetic fixtures and
  inspection of each platform's actual workflows.
- Broader document layouts and optional fully local OCR.
- More adapter locales and stronger persisted-record reconciliation.

This is an independent portfolio project and is not affiliated with recruitment platforms.
