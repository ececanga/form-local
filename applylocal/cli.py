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
        description="ApplyLocal: local, source-backed form assistance. Never submits applications."
    )
    root.add_argument("--version", action="version", version="apply-local 0.1.0")
    sub = root.add_subparsers(dest="command", required=True)
    start = sub.add_parser("browser", help="Launch dedicated Chrome for manual login")
    start.add_argument(
        "--url", required=True, help="Application URL; no applicant-specific default"
    )
    start.add_argument("--port", type=int, default=9223)
    init = sub.add_parser("init", help="Create an empty local applicant profile")
    init.add_argument("--output", type=Path, default=DATA / "applicant_profile.json")
    ext = sub.add_parser(
        "extract", help="Extract PDF/DOCX/TXT/Markdown candidates locally; review required"
    )
    ext.add_argument("documents", nargs="+", type=Path)
    ext.add_argument("--output", type=Path, default=DATA / "applicant_profile.json")
    ext.add_argument("--replace", action="store_true", help="Replace an existing extracted profile")
    review = sub.add_parser(
        "review", help="Record an applicant-confirmed value with local evidence"
    )
    review.add_argument("path", help="For example: personal.first_name or education.0.institution")
    review.add_argument("value")
    review.add_argument("--note", required=True)
    review.add_argument(
        "--json-value", action="store_true", help="Parse value as JSON, e.g. true or false"
    )
    review.add_argument("--profile", type=Path, default=DATA / "applicant_profile.json")
    commands = [start]
    for command in ["inspect", "fill", "cv"]:
        child = sub.add_parser(command)
        commands.append(child)
        child.add_argument("--endpoint", default=ENDPOINT)
        child.add_argument("--page-url", required=True, help="Exact URL of the application step")
        child.add_argument("--mapping", type=Path, default=DATA / "mapping.json")
        if command in {"fill", "cv"}:
            child.add_argument("--profile", type=Path, default=DATA / "applicant_profile.json")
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
        "demo", help="Run a fictional application without credentials or external services"
    )
    demo.add_argument(
        "--headless", action="store_true", help="Run an automated synthetic demonstration and exit"
    )
    demo.add_argument("--port", type=int, default=8765, help="Loopback demo server port")
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        for attr in ["output", "profile", "mapping"]:
            if hasattr(args, attr):
                setattr(args, attr, private_destination(getattr(args, attr)))
        if args.command == "demo":
            from .demo import run_demo

            return run_demo(headless=args.headless, port=args.port)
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
                "Applicant confirmation recorded locally. Prior values are preserved in the audit trail."
            )
            return 0
        url = args.url if args.command == "browser" else args.page_url
        adapter = adapter_for(url, args.platform, args.allow_host)
        if args.command == "browser":
            print(f"Chrome ready: {launch(url, args.port)}. Log in manually. Chrome stays open.")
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
            if args.command == "inspect":
                snapshot = inspect(page, adapter.accepts)
                write_json(DATA / "inventory.json", snapshot)
                mapping = adapter.suggest(snapshot)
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
                audit=lambda report: write_json(report_path, report),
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
            write_json(report_path, results)
            print(f"{dict(Counter(r['status'] for r in results))}\nReport: {report_path}")
            print("Chrome remains open. Review your application and submit it yourself.")
            return 2 if any(r["status"] in {"review", "conflict"} for r in results) else 0
    except Exception as exc:
        # Browser exception messages may contain values; details never go to stdout or telemetry.
        write_json(DATA / "last_error.json", {"type": type(exc).__name__, "message": str(exc)})
        print(
            f"Stopped safely ({type(exc).__name__}). Private details: {DATA / 'last_error.json'}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
