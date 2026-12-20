# Validation coverage

This file distinguishes local regression coverage from observed live behavior.

| Workflow | Evidence | Limits |
| --- | --- | --- |
| Jobbnorge CV editor | Used in a real application; synthetic regression fixtures cover repeated education, employment, languages, references, certifications and commissions. | Site updates and locale changes require inspection. No real accounts in CI. |
| Fictional event registration | Local browser demo and guided UI end-to-end test: source review, dry run, apply, conflict preservation, repeated workshops, duplicate prevention and zero final submissions. | A controlled fixture, not independent live-site validation. |
| Fictional supplier intake | Browser fixture with nested company/contact data, numbers, booleans, multi-select and dependent dropdowns. | A controlled fixture. |
| Wikipedia public search | Live-verified at https://www.wikipedia.org/ on 2026-12-20 with Google Chrome 159.0.8154.110. Two fields filled and read back; preview left them unchanged, rerun skipped both and no submit event occurred. | Public search text and language selector only; no account settings, complex editors or broad site compatibility claim. |

CI runs Linux on Python 3.11/3.13 and macOS/Windows on Python 3.13. It exercises
headless Chromium, the review HTTP API, CLI workflows, validation, packaging and
public-artifact checks. This does not establish compatibility with every installed
Chrome version or each OS-specific interactive launcher configuration.

## Optional live public-form check

```sh
python scripts/verify_public_search.py --live
```

This explicitly accesses Wikipedia in a new headless Chrome context with no login,
regular Chrome cookies or private profile data. It enters a non-personal example
query and changes the language to Spanish using a reviewed replacement for the
default English selection. It never clicks Search or presses Enter. The production
engine verifies the dry run, applied readback, unchanged rerun, exact URL and zero
submit events. Reports, inventory and screenshot remain private under
`.local-data/live-verification/wikipedia/`. This check is never part of CI.

The selector's accessible name changes with its selected language. Its reviewed
mapping therefore uses the unique `combobox` role without a name; ambiguous role
matches are still refused by the engine. This is semantic discovery, not a CSS
action fallback. A site update may require reinspection rather than a guessed fix.

## Correctness regressions

- Boolean and numeric JSON values remain distinct, including within multi-select lists.
- Exact form URLs are checked throughout filling and record actions, including
  same-host navigation triggered by an input handler.
- Existing values are preserved unless an explicit reviewed replacement matches.
- Source hashes, quoted evidence, date precision and field constraints are checked.
- Changed preview inputs require a new explicit review before UI apply.
- UI data access requires a session token; cross-origin and rebound-host requests fail.
- HTML reports escape values and contain no scripts or remote resources.

## Reproduce the portfolio recording

From a development installation, run:

```sh
python scripts/record_walkthrough.py
```

The script starts new loopback-only form and review servers, creates a new fictional
workspace, imports a generated example JSON document and operates the real UI.
Browser requests outside those loopback origins are blocked. It checks the dry run,
preserved surname conflict, filled value and lack of submission. Output is under
`.local-data/portfolio/`; no real profile or authentication session is read.
