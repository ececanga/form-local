# Guided local review

![Four-step welcome screen with a fictional project](assets/welcome.png)

Start with `formlocal ui --workspace my-form`. The UI opens in Chrome. To copy the
printed private URL yourself, use `--no-open`. A different UI port can be selected
with `--port 8788`; this is separate from Chrome's debugging port, normally `9223`.
The review screen opens in its own local Chrome profile with sync disabled. The
form's dedicated browser profile remains separate so site authentication stays there.

The interface guides you through four steps. Move between them using the numbered
navigation. **Settings & help** contains setup checks, backups, restore, deletion
and optional measurements. Use the project chooser to resume a task or create a
separate project; the mobile header has a **Projects** button.

1. **Open your form.** Paste its exact address and choose **Open form in Chrome**.
   Ports and hostname approval are managed automatically. Sign in yourself in that
   separate Chrome window and return to the form page. Choose **Find form fields**
   to read its available fields. Advanced connection options are optional.
2. **Add documents.** Choose local JSON/PDF/DOCX/TXT/Markdown sources, up to 20 files
   and 16 MB total. **Read my documents** copies them into the project and opens
   review. Explicit replacement backs up the previous profile; it does not merge
   documents. Scans and complex layouts may need a text version or preparation.
3. **Review details.** Read each source quotation, check its value, and choose
   **Confirm value**. An unchanged value can be confirmed without typing a note;
   the explicit confirmation records that you checked the shown source. Changes
   and conflicting alternatives require an explanatory note. For non-string values,
   retain valid JSON: `true`, `12`, or `["One", "Two"]`. Choose the corresponding
   website field and **Save target**, or use **Choose on page** to select it directly.
   Suggestions require explicit saving. **Skip this detail** leaves it out of filling.
   Edits to values and notes survive filtering and refresh within the current tab;
   confirm them to save permanently before closing or changing projects. Unsaved edits
   block preview and filling until saved or discarded.
4. **Preview & fill.** Choose **Preview changes** and review what will be filled,
   kept, or left for your attention. Preview does not fill or save records. Check
   the approval box and select **Fill approved fields**. Then check the actual site,
   complete remaining details, attach documents and submit yourself. Chrome stays open.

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
