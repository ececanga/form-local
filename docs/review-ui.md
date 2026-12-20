# Guided local review

Start with `formlocal ui --workspace my-form`. The UI opens in Chrome. To copy the
printed private URL yourself, use `--no-open`. A different UI port can be selected
with `--port 8788`; this is separate from Chrome's debugging port, normally `9223`.
The review screen opens in its own local Chrome profile with sync disabled. The
form's dedicated browser profile remains separate so site authentication stays there.

1. Save the exact form URL, approved hostnames and local Chrome endpoint. Open the
   dedicated browser and complete login yourself. Navigate to that exact URL in
   the dedicated window. A regular Chrome profile is a separate session.
2. Choose local JSON/PDF/DOCX/TXT/Markdown sources, up to 16 MB total in the UI.
   Importing copies documents into this workspace. Candidates remain unverified.
   Explicit replacement backs up the previous profile; source files are retained.
3. Read each source quotation and any conflicting alternatives. Correct the value
   if necessary, write a review note and choose **Confirm value**. For typed JSON
   values, keep valid JSON: `true`, `12`, or `["One", "Two"]`. String fields use text.
4. After manual login, choose **Inspect current form**. The UI shows accessible
   target names, scopes and values from that inspection. Review suggested bindings;
   choose a target and **Save target** to correct a binding. **Skip field** excludes
   a scalar binding without altering its evidence. It can be included again later.
5. Validate and **Preview changes**. Review the result table, particularly conflicts
   and unresolved fields. Preview does not fill or save records.
6. Tick the explicit confirmation and choose **Apply reviewed changes**. Inspect the
   actual site afterward; Chrome remains open. Upload attachments and submit yourself.

Each action runs locally. Browser work uses the same CLI and engine as terminal
commands, including source checks, exact page URL checks, semantic locators and
existing-value protection. The UI does not have a separate permissive fill path.

## Mapping details

An existing mapping is preserved on inspection. New suggestions are written to
`mapping.suggested.json` in the workspace; merge desired changes explicitly. A target
dropdown handles ordinary fields. The advanced JSON editor supports reviewed option
translations, dates and repeatable-record workflows. This remains a developer tool
for unfamiliar or unusually structured forms.

Repeated records require an explicit identity, existing-summary marker and editor
configuration. Skipping a field within a repeater blocks that repeater until its
mapping is edited; the UI never saves an incomplete record by silently dropping it.

Profile, mapping or source-file edits invalidate apply authorization. A new preview
is required after edits or after restarting the UI. Live form edits are also checked
by the engine immediately before each write. The UI's target values are a snapshot
from the last inspection; inspect again when the page changes.

## Files and privacy

Workspace files live in `.local-data/workspaces/<name>/`. Names use lowercase
letters, digits, hyphens and underscores. Use a separate name for each form. Do not
run two UI servers against the same workspace concurrently.

- `profile.json`, `documents/`, `extracted/` and `clarifications/`: reviewed source data.
- `mapping.json`, `inventory.json`, `workspace.json`: form configuration and choices.
- `dry_run_report.json` / `.html`, `fill_report.json` / `.html`: private results.
- `backups/`: previous profiles retained when explicitly replacing imported data.

The UI uses a random session token. It is read from the private URL fragment and
kept in the tab's session storage; browser requests use an authorization header.
The HTTP server refuses unexpected Host/Origin headers and sends no cross-origin
access permission. It does not serve the data directory as static files or log
private requests. Keep tokens, reports, workspaces and browser profiles out of Git.

Stop the UI with Ctrl+C. Close the dedicated Chrome session when finished. The
tool leaves Chrome open for review; it does not manage the site's own autosave.
