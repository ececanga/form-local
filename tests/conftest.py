import pytest
from playwright.sync_api import sync_playwright

from applylocal.sources import cell
from applylocal.storage import digest


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, timeout=15000)
        yield b
        b.close()


@pytest.fixture
def page(browser):
    context = browser.new_context()
    page = context.new_page()
    page.set_default_timeout(5000)
    page.route(
        "**/*",
        lambda route: route.fulfill(
            status=200, content_type="text/html", body="<html><body></body></html>"
        ),
    )
    page.goto("https://jobseeker.jobbnorge.no/client/apply/123/cv")
    yield page
    context.close()


@pytest.fixture
def profile(tmp_path):
    text = "Alex Example alex@example.test +123456789 2024 2024-05 05/2024 M.Sc. Computer Science Test University true Native Turkish"
    source = tmp_path / "source.txt"
    source.write_text(text)
    p = {
        "sources": {
            "test": {
                "path": str(source),
                "sha256": digest(source),
                "text_path": str(source),
                "text_sha256": digest(source),
            }
        },
        "personal": {},
        "education": [],
        "employment": [],
        "languages": [],
        "certifications": [],
        "references": [],
    }
    for k, v in {
        "first_name": "Alex",
        "last_name": "Example",
        "email": "alex@example.test",
        "phone": "+123456789",
        "birth_date": "2024",
        "country": "Turkish",
    }.items():
        p["personal"][k] = cell(v, "test", text)
    p["education"] = [
        {
            k: cell(v, "test", text)
            for k, v in {
                "institution": "Test University",
                "degree": "M.Sc.",
                "subject": "Computer Science",
                "start_date": "2024",
                "end_date": "2024-05",
            }.items()
        }
    ]
    return p
