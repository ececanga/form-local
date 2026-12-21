"""Record the real local review UI with fictional data and loopback-only traffic.

Run from the repository root: python scripts/record_walkthrough.py
Artifacts stay private under .local-data/portfolio. No real profile is loaded.
"""

import json
import socket
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from applylocal.demo import DemoHandler
from applylocal.storage import DATA, private_dir
from applylocal.ui import make_server


def main():
    output = private_dir(DATA / "portfolio")
    # Use a new workspace for every take; never replace an existing user profile.
    directory = private_dir(
        Path(tempfile.mkdtemp(prefix="fictional-", dir=output)) / "event-registration"
    )
    demo = ThreadingHTTPServer(("127.0.0.1", 0), DemoHandler)
    review = make_server(directory, 0)
    servers = [demo, review]
    threads = [threading.Thread(target=s.serve_forever, daemon=True) for s in servers]
    for thread in threads:
        thread.start()
    try:
        with sync_playwright() as playwright:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            browser = playwright.chromium.launch(
                headless=True, args=[f"--remote-debugging-port={port}"]
            )
            context = browser.new_context(
                viewport={"width": 1440, "height": 960},
                record_video_dir=str(private_dir(directory / "recordings")),
                record_video_size={"width": 1440, "height": 960},
            )
            allowed = {f"http://127.0.0.1:{s.server_port}" for s in servers}
            context.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if any(route.request.url.startswith(origin + "/") for origin in allowed)
                    else route.abort()
                ),
            )
            form = context.new_page()
            form.goto(f"http://127.0.0.1:{demo.server_port}/")
            ui = context.new_page()
            ui.goto(f"http://127.0.0.1:{review.server_port}/#token={review.token}")
            ui.wait_for_timeout(1200)
            ui.screenshot(path=str(output / "welcome.png"))
            ui.set_viewport_size({"width": 390, "height": 844})
            ui.screenshot(path=str(output / "mobile.png"), full_page=True)
            ui.set_viewport_size({"width": 1440, "height": 960})
            ui.get_by_label("Form website address").fill(form.url)
            ui.get_by_text("Advanced connection settings", exact=True).click()
            ui.get_by_label("Approved hostnames, comma separated").fill("127.0.0.1")
            ui.get_by_label("Local Chrome endpoint").fill(f"http://127.0.0.1:{port}")
            ui.get_by_role("button", name="Save address", exact=True).click()
            expect(ui.get_by_role("status")).to_contain_text("connection saved")
            ui.get_by_role("button", name="2 Add documents", exact=False).click()
            source = directory / "fictional-event.json"
            values = {
                "contact": {
                    "first_name": "Alex",
                    "last_name": "Example",
                    "email": "alex@example.test",
                },
                "registration": {"notes": "Interested in reliable browser automation."},
            }
            source.write_text(json.dumps(values, indent=2), encoding="utf-8")
            source.chmod(0o600)
            ui.get_by_label("Source documents").set_input_files(source)
            ui.get_by_role("button", name="Read my documents", exact=True).click()
            expect(ui.get_by_role("status")).to_contain_text("Documents imported", timeout=15000)
            ui.wait_for_timeout(1200)
            for path in [
                "data.contact.first_name",
                "data.contact.last_name",
                "data.contact.email",
                "data.registration.notes",
            ]:
                card = ui.get_by_role("article").filter(has=ui.locator("code", has_text=path))
                card.get_by_label(
                    "Note for "
                    + path.removeprefix("data.").replace("_", " ").title().replace(".", " · "),
                    exact=True,
                ).fill("Checked fictional source record")
                ui.wait_for_timeout(650)
                card.get_by_role("button", name="Confirm value", exact=True).click()
                expect(card.locator(".badge")).to_have_text("Confirmed")
                ui.wait_for_timeout(650)
            ui.get_by_role("button", name="Find or refresh form fields", exact=True).click()
            expect(ui.get_by_role("status")).to_contain_text("Form fields found", timeout=15000)
            notes = ui.get_by_role("article").filter(
                has=ui.locator("code", has_text="data.registration.notes")
            )
            notes.get_by_role("combobox").select_option(label="Registration notes")
            notes.get_by_role("button", name="Save target", exact=True).click()
            expect(ui.get_by_role("status")).to_contain_text(
                "Form field choice saved", timeout=15000
            )
            ui.evaluate("window.scrollTo(0,0)")
            ui.wait_for_timeout(1200)
            ui.screenshot(path=str(output / "review.png"))
            ui.get_by_role("button", name="Continue to preview", exact=False).click()
            ui.get_by_role("button", name="Preview changes", exact=True).click()
            expect(ui.get_by_role("status")).to_contain_text("Preview complete:", timeout=15000)
            assert form.get_by_label("First name", exact=True).input_value() == ""
            ui.locator("#report").scroll_into_view_if_needed()
            ui.wait_for_timeout(1800)
            ui.get_by_label("I reviewed the preview", exact=False).check()
            ui.wait_for_timeout(900)
            ui.get_by_role("button", name="Fill approved fields", exact=True).click()
            expect(ui.get_by_role("status")).to_contain_text("Changes applied:", timeout=15000)
            ui.locator("#report").scroll_into_view_if_needed()
            ui.wait_for_timeout(2500)
            expect(form.get_by_label("First name", exact=True)).to_have_value("Alex")
            expect(form.get_by_label("Last name", exact=True)).to_have_value("Existing surname")
            assert not form.evaluate("window.submitted")
            video = ui.video
            context.close()
            video.save_as(str(output / "formlocal-walkthrough.webm"))
            (output / "formlocal-walkthrough.webm").chmod(0o600)
            browser.close()
        print(f"Fictional UI recording: {output / 'formlocal-walkthrough.webm'}")
        print(f"Fictional review screenshot: {output / 'review.png'}")
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()
        for thread in threads:
            thread.join(timeout=3)


if __name__ == "__main__":
    main()
