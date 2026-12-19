"""Small adapter contract: URL approval and semantic field suggestions."""

import re
from typing import Protocol
from urllib.parse import urlparse
from ..sources import is_cell


class Adapter(Protocol):
    name: str

    def accepts(self, url: str) -> bool: ...

    def suggest(self, inventory: dict, profile: dict | None = None) -> dict: ...


def label_key(value):
    return re.sub(r"\s+", " ", value.rstrip(" *:")).strip().casefold()


def safe_url(url):
    try:
        parsed = urlparse(url)
        return (
            bool(parsed.hostname)
            and not parsed.username
            and not parsed.password
            and (
                parsed.scheme == "https"
                or parsed.scheme == "http"
                and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
            )
        )
    except ValueError:
        return False


def flat_profile_fields(profile):
    """Suggest scalar fields only; repeatable records require explicit identity mappings."""

    def walk(node, prefix):
        if is_cell(node):
            yield prefix
        elif isinstance(node, dict):
            for key, child in node.items():
                yield from walk(child, f"{prefix}.{key}")

    for root, value in profile.items():
        if root not in {"sources", "issues", "schema_version"}:
            yield from walk(value, root)


class SemanticAdapter:
    name = "generic"
    aliases = {
        "personal.full_name": ["Full name", "Your name"],
        "personal.first_name": ["First name", "First names", "Given name"],
        "personal.last_name": ["Last name", "Surname", "Family name"],
        "personal.email": ["Email", "E-mail", "Email address"],
        "personal.phone": ["Mobile", "Mobile phone", "Phone", "Telephone"],
        "personal.city": ["City", "Town"],
        "personal.country": ["Country", "Country of residence"],
        "personal.address": ["Address", "Street address"],
        "personal.postcode": ["Postal code", "Postcode", "Zip code"],
        "personal.birth_date": ["Date of birth", "Birth date"],
        "application.text": ["Application text", "Cover letter", "Motivation letter"],
    }

    def __init__(self, allowed_hosts=()):
        self.allowed_hosts = frozenset(host.lower().rstrip(".") for host in allowed_hosts)
        for host in self.allowed_hosts:
            if not re.fullmatch(r"[a-z0-9.-]+|::1", host) or "*" in host:
                raise ValueError(
                    "Allowed hosts must be exact hostnames, without schemes, paths or wildcards"
                )

    def accepts(self, url):
        if not safe_url(url):
            return False
        return urlparse(url).hostname.lower().rstrip(".") in self.allowed_hosts

    def suggest(self, inventory, profile=None):
        if not self.accepts(inventory["url"]):
            raise ValueError("Form URL is outside the adapter allowlist")
        aliases = self.aliases
        if profile is not None:
            aliases = {
                path: [*self.aliases.get(path, []), path.rsplit(".", 1)[-1].replace("_", " ")]
                for path in flat_profile_fields(profile)
            }
        bindings, unmapped = [], []
        for frame in inventory["frames"]:
            for field in frame["fields"]:
                if not field["visible"] or field["disabled"] or field["read_only"]:
                    continue
                paths = [
                    path
                    for path, names in aliases.items()
                    if label_key(field["label"]) in {label_key(a) for a in names}
                ]
                if len(paths) == 1 and field["locator"]:
                    spec = dict(field["locator"])
                    if field["scope"]:
                        spec["scope"] = field["scope"]
                    if frame["url"] != inventory["url"]:
                        spec["frame_url"] = frame["url"]
                    bindings.append({"path": paths[0], "locator": spec})
                else:
                    unmapped.append(
                        {"label": field["label"], "scope": field["scope"], "type": field["type"]}
                    )
        return {
            "version": 1,
            "platform": self.name,
            "page_url": inventory["url"],
            "bindings": bindings,
            "repeaters": [],
            "unmapped": unmapped,
        }
