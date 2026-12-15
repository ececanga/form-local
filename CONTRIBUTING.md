# Contributing

Use Python 3.11+ and install with `python -m pip install -e '.[dev]'`.
Install test Chromium with `python -m playwright install chromium`.
Run `pytest`, `ruff check .`, `ruff format --check .` and `python -m build`.

Use fictional examples and `.test` email addresses. Never include CVs, transcripts,
references, profile JSON, session cookies, browser folders, real inventories or
production screenshots in an issue, pull request or fixture. The demo uses no
credentials. Do not use real application pages for CI.

An adapter should approve exact domains, suggest semantic locators and stop on
ambiguity. Include tests for existing records, conflicting values and final-action
blocking. Keep CAPTCHA, authentication, file upload and final application submission
manual. Describe which platform version/locale was observed and which behavior is
only covered by synthetic tests.

Do not add fuzzy option selection, speculative applicant information or automatic
submission. Favor a clear review item over a guess.
