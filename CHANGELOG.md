# Changelog

## 0.4.0b3 — 2026-12-21

- Guided four-step interface: open the form, add documents, review details, preview
  and fill. Plain-language field names, progress, reports and next-step hints.
- Existing project chooser, document selection summary and mobile navigation.
- Move technical settings, recovery controls and optional measurements out of the
  main workflow. Keep setup results and errors visible inside the settings dialog.
- Preserve unsaved detail edits across filtering and refresh. Explicitly confirming
  an unchanged value records a source-check note; changed or conflicting values
  still require an explanation. Unsaved edits block preview and filling until
  saved or discarded.
- Disable filling until a fresh preview and explicit approval, with visible guidance
  for missing documents, form inspection and field matching.

## 0.4.0b2 — 2026-12-21

- Fix the macOS desktop appearing as Not Responding: keep Cocoa's event loop on
  the main thread and serve the local UI in a background thread.
- Handle Finder/Dock reopening and provide native Open FormLocal and Quit actions.

## 0.4.0b1 — 2026-12-20

- Desktop launcher with bundled Python/Playwright driver, OS application-data storage,
  one running desktop instance and a visible Quit action.
- Managed Chrome ports and URL-derived hostname approval; advanced connection settings
  remain available. Chrome stays open for manual review.
- Visual field selection creates unique semantic label/group mappings, blocks normal
  field activation during selection and requires an explicit Save target action.
- First-run fictional example and separate reusable workspaces.
- Encrypted portable backups, recovery into an empty workspace, profile/document deletion
  and redacted diagnostics. Working files remain plaintext; no integrated vault yet.
- Optional local pilot measurements distinguish first setup from reuse. A five-person,
  three-form protocol is prepared; no external research results are claimed.
- Native macOS arm64/x64 and Windows x64 installer workflow with packaged-worker/UI
  smoke checks. Current installers are unsigned test builds; signed launch needs credentials.
- Private file-based worker requests keep reviewed values out of process arguments and
  work when a frozen executable has no Python interpreter or terminal available.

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
