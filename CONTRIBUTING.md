# Contributing

Use Python 3.11+ and install with `python -m pip install -e '.[dev]'`.
Install test Chromium with `python -m playwright install chromium`.
Run `pytest`, `ruff check .`, `ruff format --check .` and `python -m build`.
Use `formlocal doctor` for setup checks and `formlocal validate` for local profile
and mapping diagnostics. The CI matrix includes Linux, macOS and Windows.

Use fictional examples and `.test` email addresses. Never include CVs, transcripts,
references, profile JSON, session cookies, browser folders, real inventories or
production screenshots in an issue, pull request or fixture. The demo uses no
credentials. Do not use real application pages for CI.

An adapter should approve exact domains, suggest semantic locators and stop on
ambiguity. Include tests for existing records, conflicting values and final-action
blocking. Keep CAPTCHA, authentication, file upload and final form submission
manual. Describe which platform version/locale was observed and which behavior is
only covered by synthetic tests.

Do not add fuzzy option selection, speculative source values or automatic
submission. Favor a clear review item over a guess.

UI changes must preserve token/Host/Origin checks, source evidence, preview
invalidation and explicit apply confirmation. The guided end-to-end test exercises
the same CLI subprocesses used by the review interface. Portfolio recordings must
use `scripts/record_walkthrough.py` with fictional inputs; runtime videos remain
Git-ignored and only reviewed synthetic clips belong in release assets.
