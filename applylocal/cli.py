"""Command line workflow: inspect, review, preview, then explicitly write."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from playwright.sync_api import sync_playwright

from .adapters import ADAPTERS, adapter_for
from .browser import ENDPOINT, launch, local_endpoint, select_page
from .engine import Engine
from .inventory import inspect
from .sources import empty_profile, extract, review_value
from .storage import DATA, private_destination, read_json, write_json


def parser():
    root = argparse.ArgumentParser(
        description="FormLocal: local, source-backed browser form automation. Final submission stays manual."
    )
    root.add_argument("--version", action="version", version="form-local 0.4.0b1")
    sub = root.add_subparsers(dest="command", required=True)
    diagnostic = sub.add_parser(
        "doctor", help="Check Python, dependencies, Chrome and optional local connection"
    )
    diagnostic.add_argument(
        "--endpoint", help="Optionally check a running loopback Chrome endpoint"
    )
    diagnostic.add_argument("--json", action="store_true", help="Print machine-readable checks")
    validation = sub.add_parser(
        "validate", help="Validate profile evidence and an optional mapping without browser writes"
    )
    validation.add_argument("--profile", type=Path, default=DATA / "profile.json")
    validation.add_argument("--mapping", type=Path)
    validation.add_argument(
        "--json", action="store_true", help="Print field-specific validation results"
    )
    report = sub.add_parser("report", help="Render a private standalone HTML report")
    report.add_argument("--input", type=Path, default=DATA / "fill_report.json")
    report.add_argument("--output", type=Path, default=DATA / "review_report.html")
    ui = sub.add_parser("ui", help="Open the loopback-only guided review workspace in Chrome")
    ui.add_argument(
        "--workspace",
        default="default",
        help="Separate named profiles, mappings, documents and reports",
    )
    ui.add_argument("--port", type=int, default=8787)
    ui.add_argument(
        "--no-open", action="store_true", help="Print the private URL without opening Chrome"
    )
    start = sub.add_parser("browser", help="Launch dedicated Chrome for manual login")
    start.add_argument("--url", required=True, help="Exact URL of the form to open")
    start.add_argument("--port", type=int, default=9223)
    start.add_argument(
        "--open-page",
        action="store_true",
        help="Open the reviewed URL in an owned session if absent",
    )
    init = sub.add_parser("init", help="Create an empty local data profile")
    init.add_argument("--output", type=Path, default=DATA / "profile.json")
    ext = sub.add_parser(
        "extract", help="Extract JSON/PDF/DOCX/TXT/Markdown locally; review required"
    )
    ext.add_argument("documents", nargs="+", type=Path)
    ext.add_argument("--output", type=Path, default=DATA / "profile.json")
    ext.add_argument("--replace", action="store_true", help="Replace an existing extracted profile")
    review = sub.add_parser("review", help="Record a user-confirmed value with local evidence")
    review.add_argument("path", help="For example: data.company.name or data.offices.0.city")
    review.add_argument("value")
    review.add_argument("--note", required=True)
    review.add_argument(
        "--json-value", action="store_true", help="Parse value as JSON, e.g. true or false"
    )
    review.add_argument("--profile", type=Path, default=DATA / "profile.json")
    commands = [start]
    for command in ["inspect", "fill", "cv", "pick"]:
        child = sub.add_parser(command)
        commands.append(child)
        child.add_argument("--endpoint", default=ENDPOINT)
        child.add_argument("--page-url", required=True, help="Exact URL of the form step")
        child.add_argument("--mapping", type=Path, default=DATA / "mapping.json")
        child.add_argument("--profile", type=Path, default=DATA / "profile.json")
        if command in {"fill", "cv"}:
            child.add_argument(
                "--apply", action="store_true", help="Write verified values; default is dry run"
            )
        if command == "cv":
            child.add_argument(
                "--sections",
                nargs="+",
                choices=[
                    "education",
                    "employment",
                    "languages",
                    "references",
                    "certifications",
                    "commissions",
                ],
            )
    for child in commands:
        child.add_argument("--platform", choices=["auto", *ADAPTERS], default="auto")
        child.add_argument(
            "--allow-host",
            action="append",
            default=[],
            help="Exact hostname approved for the generic adapter; repeatable",
        )
    demo = sub.add_parser(
        "demo",
        help="Run a fictional event-registration form without credentials or external services",
    )
    demo.add_argument(
        "--headless", action="store_true", help="Run an automated synthetic demonstration and exit"
    )
    demo.add_argument("--port", type=int, default=8765, help="Loopback demo server port")
    demo.add_argument(
        "--record", action="store_true", help="Record the fictional headless demo as WebM"
    )
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if (
            getattr(args, "profile", None) == DATA / "profile.json"
            and not args.profile.exists()
            and (DATA / "applicant_profile.json").exists()
        ):
            args.profile = DATA / "applicant_profile.json"
        for attr in ["output", "profile", "mapping", "input"]:
            if getattr(args, attr, None) is not None:
                setattr(args, attr, private_destination(getattr(args, attr)))
        if args.command == "doctor":
            from .diagnostics import doctor

            checks = doctor(args.endpoint)
            print(
                json.dumps(checks, indent=2)
                if args.json
                else "\n".join(
                    f"{'OK' if c['ok'] else 'FIX'} {c['check']}: {c['detail']}" for c in checks
                )
            )
            return 0 if all(c["ok"] for c in checks) else 2
        if args.command == "validate":
            from .validation import validate

            issues = validate(
                read_json(args.profile), read_json(args.mapping) if args.mapping else None
            )
            print(
                json.dumps(issues, indent=2)
                if args.json
                else "\n".join(
                    f"{i['severity'].upper()} {i['path']}: {i['message']}" for i in issues
                )
                or "Profile and mapping checks passed."
            )
            return 2 if any(i["severity"] == "error" for i in issues) else 0
        if args.command == "report":
            from .reports import write_report

            report = read_json(args.input)
            if not isinstance(report, list) or not all(isinstance(r, dict) for r in report):
                raise ValueError("Report JSON must be a list of field result objects")
            print(f"Private HTML report: {write_report(args.output, report)}")
            return 0
        if args.command == "ui":
            from .ui import run_ui

            return run_ui(args.workspace, args.port, not args.no_open)
        if args.command == "demo":
            from .demo import run_demo

            return run_demo(headless=args.headless, port=args.port, record=args.record)
        if args.command in {"init", "extract"}:
            if args.output.exists() and not getattr(args, "replace", False):
                raise ValueError(
                    "Profile exists; preserve reviewed edits before explicitly using --replace"
                )
            profile = (
                empty_profile() if args.command == "init" else extract(args.documents, args.output)
            )
            write_json(args.output, profile)
            print(f"Profile: {args.output}\nReview issues: {len(profile['issues'])}")
            return 0
        if args.command == "review":
            profile = read_json(args.profile)
            value = json.loads(args.value) if args.json_value else args.value
            review_value(profile, args.path, value, args.note)
            write_json(args.profile, profile)
            print(
                "User confirmation recorded locally. Prior values are preserved in the audit trail."
            )
            return 0
        url = args.url if args.command == "browser" else args.page_url
        adapter = adapter_for(url, args.platform, args.allow_host)
        if args.command == "browser":
            endpoint = launch(url, args.port)
            if args.open_page:
                with sync_playwright() as playwright:
                    connected = playwright.chromium.connect_over_cdp(endpoint, no_defaults=True)
                    pages = [
                        p for context in connected.contexts for p in context.pages if p.url == url
                    ]
                    target = pages[0] if pages else connected.contexts[0].new_page()
                    if not pages:
                        target.goto(url)
                    target.bring_to_front()
            print(f"Chrome ready: {endpoint}. Log in manually. Chrome stays open.")
            return 0
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp(
                local_endpoint(args.endpoint), no_defaults=True
            )
            # Stopping Playwright disconnects; never close this externally owned Chrome.
            page = select_page(browser, args.page_url, adapter)
            if page.url != args.page_url:
                raise ValueError("The selected tab URL differs from the exact reviewed --page-url")
            page.set_default_timeout(5000)
            if args.command == "pick":
                from .picker import pick_field

                write_json(DATA / "picked-field.json", pick_field(page, adapter))
                print("Field selected. Review its semantic target before saving the mapping.")
                return 0
            if args.command == "inspect":
                snapshot = inspect(page, adapter.accepts)
                write_json(DATA / "inventory.json", snapshot)
                profile = read_json(args.profile) if args.profile.exists() else None
                mapping = adapter.suggest(snapshot, profile)
                destination = args.mapping
                if destination.exists():
                    destination = destination.with_name(destination.stem + ".suggested.json")
                write_json(destination, mapping)
                print(
                    f"Inventory: {DATA / 'inventory.json'}\nMapping suggestions: {destination}\n"
                    f"Mapped: {len(mapping['bindings'])}; unmapped: {len(mapping['unmapped'])}. No form values changed."
                )
                return 0
            profile = read_json(args.profile)
            report_path = DATA / ("fill_report.json" if args.apply else "dry_run_report.json")
            engine = Engine(
                page,
                profile,
                adapter,
                apply=args.apply,
                audit=lambda report: save_reports(report_path, report),
            )
            if args.command == "cv":
                if adapter.name != "jobbnorge":
                    raise ValueError(
                        "The CV editor command is specific to Jobbnorge; use fill with reviewed repeaters elsewhere"
                    )
                from .adapters.jobbnorge_cv import JobbnorgeCV

                results = JobbnorgeCV(engine).run(args.sections)
            else:
                results = engine.run(read_json(args.mapping))
            save_reports(report_path, results)
            print(f"{dict(Counter(r['status'] for r in results))}\nReport: {report_path}")
            print(f"Readable report: {report_path.with_suffix('.html')}")
            print("Chrome remains open. Review the form; final submission remains manual.")
            return 2 if any(r["status"] in {"review", "conflict"} for r in results) else 0
    except Exception as exc:
        # Browser exception messages may contain values; details never go to stdout or telemetry.
        write_json(DATA / "last_error.json", {"type": type(exc).__name__, "message": str(exc)})
        print(
            f"Stopped safely ({type(exc).__name__}). Private details: {DATA / 'last_error.json'}",
            file=sys.stderr,
        )
        return 1


def save_reports(path, report):
    from .reports import write_report

    write_json(path, report)
    write_report(path.with_suffix(".html"), report)


if __name__ == "__main__":
    raise SystemExit(main())
