# Changelog

## 0.3.0 — 2026-12-20

### Added

- Loopback-only review UI: import local documents, inspect source quotations and
  alternatives, confirm or skip fields, edit semantic targets, preview and apply.
- Named workspaces, explicit import replacement with profile backups, and a fresh
  preview requirement after source or configuration changes.
- Standalone private HTML reports alongside JSON outcomes, plus `formlocal report`.
- Read-only `doctor` and offline, path-specific `validate` commands.
- Reproducible fictional UI walkthrough and `demo --headless --record`.
- macOS and Windows CI jobs alongside the Linux Python 3.11/3.13 matrix.
- Live Chrome verification of Wikipedia's public search text and language selector,
  including unchanged preview/rerun checks and zero submit events; opt-in script supplied.

### Fixed

- Preserve conflicts between JSON booleans and numbers instead of treating `false`
  as `0`, including typed list members.
- Stop on exact page URL changes throughout filling, preflight, readback and record
  actions, including navigation to another form on the same host.
- Correct the workshop-repeater description in the adapter guide.
- Use explicit UTF-8 for UI assets, child-process text and Unicode test fixtures
  across Windows, macOS and Linux.

### Boundaries

- Unknown forms and repeated editors still need reviewed mappings. Source parsing
  outside supported CV layouts remains conservative; no automatic prose understanding.
- Live non-recruitment validation covers Wikipedia's two-control public search form.
  Synthetic supplier and event workflows are identified explicitly in the validation matrix.
- Authentication, CAPTCHA, attachments and final submission remain manual.

## 0.2.0 — 2026-12-19

- Generalized ApplyLocal as FormLocal, with nested JSON profiles and arbitrary
  repeatable records, fictional event/supplier examples and retained Jobbnorge support.
- Kept the historical `applylocal` command, module and environment variables as aliases.

## 0.1.0

- Initial local Jobbnorge assistance, evidence checks, semantic mappings and
  conservative browser automation with manual final submission.
