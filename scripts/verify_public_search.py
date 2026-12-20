"""Opt-in live check of Wikipedia's public search form. Never submits a search.

Run python scripts/verify_public_search.py --live. Uses a new headless Chrome
context, fictional non-personal values and the production fill engine. No login,
regular Chrome profile or private applicant data is used. Not run in CI.
"""

import argparse
import json
from datetime import datetime, timezone

from playwright.sync_api import sync_playwright

from applylocal.adapters.base import SemanticAdapter
from applylocal.browser import chrome_executable
from applylocal.engine import Engine
from applylocal.inventory import inspect
from applylocal.reports import write_report
from applylocal.sources import cell, empty_profile
from applylocal.storage import DATA, digest, private_dir, write_json
from applylocal.validation import validate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Explicitly allow access to the public Wikipedia page"
    )
    args = parser.parse_args()
    if not args.live:
        parser.error("Pass --live to run this external-site check; it is never part of CI")
    directory = private_dir(DATA / "live-verification" / "wikipedia")
    values = {"query": "Web accessibility", "language": "Español"}
    source = directory / "fictional-search.json"
    source.write_text(json.dumps(values, ensure_ascii=False, indent=2), encoding="utf-8")
    source.chmod(0o600)
    profile = empty_profile()
    profile["sources"]["fictional"] = {
        "path": str(source),
        "text_path": str(source),
        "sha256": digest(source),
        "text_sha256": digest(source),
        "kind": "author-confirmed fictional search values",
    }
    profile["data"] = {key: cell(value, "fictional", value) for key, value in values.items()}
    adapter = SemanticAdapter(["www.wikipedia.org"])
    mapping = {
        "version": 1,
        "platform": "generic",
        "page_url": "https://www.wikipedia.org/",
        "bindings": [
            {
                "path": "data.query",
                "locator": {"by": "role", "role": "searchbox", "name": "Search Wikipedia"},
            },
            # The language selector's accessible name changes with its selection.
            # A role-only locator remains semantic and is required to resolve uniquely.
            {
                "path": "data.language",
                "locator": {"by": "role", "role": "combobox"},
                "replace_if": ["en"],
            },
        ],
    }
    assert not [i for i in validate(profile, mapping) if i["severity"] == "error"]
    write_json(directory / "profile.json", profile)
    write_json(directory / "mapping.json", mapping)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chrome_executable(), headless=True)
        context = browser.new_context(locale="en-US")
        page = context.new_page()
        page.goto(mapping["page_url"], wait_until="domcontentloaded", timeout=30000)
        inventory = inspect(page, adapter.accepts)
        write_json(directory / "inventory.json", inventory)
        page.evaluate(
            "window.formlocalSubmissions=0;document.addEventListener('submit',()=>window.formlocalSubmissions++,true)"
        )

        def read():
            return page.get_by_role("search").evaluate(
                "e=>Array.from(e.querySelectorAll('input,select')).map(e=>[e.value,e.checked])"
            )

        before = read()
        preview = Engine(page, profile, adapter).run(mapping)
        assert before == read(), "Preview changed the real form"
        assert all(row["status"] == "planned" for row in preview), preview
        report = Engine(page, profile, adapter, apply=True).run(mapping)
        assert all(row["status"] == "filled" for row in report), report
        assert (
            page.get_by_role("searchbox", name="Search Wikipedia", exact=True).input_value()
            == values["query"]
        )
        assert page.get_by_role("combobox").input_value() == "es"
        rerun = Engine(page, profile, adapter, apply=True).run(mapping)
        assert all(row["status"] == "unchanged" for row in rerun), rerun
        assert page.url == mapping["page_url"]
        assert page.evaluate("window.formlocalSubmissions") == 0
        page.screenshot(path=str(directory / "live.png"), full_page=True)
        summary = {
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "url": page.url,
            "chrome": browser.version,
            "fields": 2,
            "dry_run_unchanged": True,
            "filled": 2,
            "rerun_unchanged": 2,
            "submit_events": 0,
            "scope": "public search form only; no account, complex editor or additional platform claim",
        }
        context.close()
        browser.close()
    for name, rows in [("dry_run", preview), ("fill", report), ("rerun", rerun)]:
        write_json(directory / (name + "_report.json"), rows)
        write_report(directory / (name + "_report.html"), rows)
    write_json(directory / "verification.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
