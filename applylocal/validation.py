"""Offline configuration checks with field-specific errors, without browser writes."""

import math
import re
from string import Formatter

from .adapters import ADAPTERS
from .adapters.base import safe_url
from .engine import ADD, PROHIBITED, SAVE
from .sources import SECTIONS, is_cell, lookup, resolve, validate_sources


def profile_fields(profile):
    def walk(node, path):
        if is_cell(node):
            yield path, node
        elif isinstance(node, dict):
            for key, value in node.items():
                yield from walk(value, f"{path}.{key}")
        elif isinstance(node, list):
            for i, value in enumerate(node):
                yield from walk(value, f"{path}.{i}")

    for key in SECTIONS:
        if key in profile:
            yield from walk(profile[key], key)


def validate(profile, mapping=None):
    issues = []

    def issue(path, message, severity="error"):
        issues.append({"path": path, "severity": severity, "message": message})

    if not isinstance(profile, dict):
        issue("profile", "Expected a JSON object")
        return issues
    if type(profile.get("schema_version", 1)) is not int or profile.get(
        "schema_version", 1
    ) not in {1, 2}:
        issue("schema_version", "Supported versions are 1 and 2")
    if not isinstance(profile.get("sources"), dict):
        issue("sources", "Expected a source registry object")
        return issues
    try:
        validate_sources(profile)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        issue("sources", f"Source verification failed: {exc}")

    def walk(node, path):
        if is_cell(node):
            value = node["value"]
            values = value if isinstance(value, list) else [value]
            if any(
                isinstance(v, (dict, list)) or isinstance(v, float) and not math.isfinite(v)
                for v in values
            ):
                issue(path, "Field values must be finite scalars or lists of scalars")
            if node["status"] == "needs_review":
                issue(path, "Awaiting user confirmation", "warning")
            else:
                try:
                    resolve(profile, path)
                except (OSError, KeyError, TypeError, ValueError) as exc:
                    issue(path, str(exc))
        elif isinstance(node, dict):
            # A malformed cell must not be interpreted as a nested data object.
            if isinstance(node.get("status"), str) and node.get("status") in {
                "verified",
                "needs_review",
            }:
                issue(path, "Malformed field: expected value, status and evidence list")
                return
            for key, value in node.items():
                if not re.fullmatch(r"[a-z][a-z0-9_]*", key):
                    issue(path, "Data keys must use lowercase snake_case")
                walk(value, f"{path}.{key}")
        elif isinstance(node, list):
            for i, value in enumerate(node):
                if not isinstance(value, dict):
                    issue(f"{path}.{i}", "Repeated records must be objects")
                else:
                    walk(value, f"{path}.{i}")
        else:
            issue(path, "Expected an evidence-backed field, nested object or record list")

    for key in SECTIONS:
        if key in profile:
            walk(profile[key], key)
    if mapping is None:
        return issues
    if not isinstance(mapping, dict):
        issue("mapping", "Expected a JSON object")
        return issues
    if mapping.get("version") != 1:
        issue("mapping.version", "Expected mapping version 1")
    if mapping.get("platform") not in ADAPTERS:
        issue("mapping.platform", "Expected a registered platform: " + ", ".join(ADAPTERS))
    if not safe_url(mapping.get("page_url", "")):
        issue("mapping.page_url", "Expected an exact HTTPS URL; HTTP is only allowed on loopback")

    def locator(spec, path, action=False):
        if not isinstance(spec, dict):
            issue(path, "Expected a semantic locator object")
            return
        if not action and spec.get("by", "label") not in {"label", "role"}:
            issue(path, "Only label and role locators are supported")
        if not (spec.get("by") == "role" and not action) and (
            not isinstance(spec.get("name"), str) or not spec.get("name", "").strip()
        ):
            issue(path, "An exact accessible name is required")
        if "name" in spec and not isinstance(spec["name"], str):
            issue(path, "Accessible names must be strings")
        if spec.get("by") == "role" and (
            not isinstance(spec.get("role"), str) or not spec["role"].strip()
        ):
            issue(path, "A role locator needs a role")
        if "scope" in spec:
            scope = spec["scope"]
            if not isinstance(scope, dict) or not (
                isinstance(scope.get("section_link"), str)
                or isinstance(scope.get("role"), str)
                and isinstance(scope.get("name"), str)
            ):
                issue(path + ".scope", "Expected a named role scope or Jobbnorge section_link")
        if "frame_url" in spec and not safe_url(spec["frame_url"]):
            issue(path + ".frame_url", "Expected an approved absolute frame URL")

    def binding(item, path, source_path=None):
        if not isinstance(item, dict):
            issue(path, "Expected a binding object")
            return
        locator(item.get("locator"), path + ".locator")
        field_path = source_path or item.get("path")
        if not isinstance(field_path, str):
            issue(path + ".path", "Expected a profile field path")
            return
        try:
            resolve(profile, field_path)
        except (OSError, KeyError, TypeError, ValueError, IndexError) as exc:
            issue(path + ".path", f"{field_path}: {exc}")
        if "date_part" in item and item["date_part"] not in {"year", "month", "day"}:
            issue(path + ".date_part", "Expected year, month or day")
        if "option_map" in item and not isinstance(item["option_map"], dict):
            issue(path + ".option_map", "Expected an object of reviewed option translations")

    bindings = mapping.get("bindings", [])
    if not isinstance(bindings, list):
        issue("mapping.bindings", "Expected a list")
    else:
        for i, item in enumerate(bindings):
            binding(item, f"mapping.bindings.{i}")
    repeaters = mapping.get("repeaters", [])
    if not isinstance(repeaters, list):
        issue("mapping.repeaters", "Expected a list")
        return issues
    for i, repeater in enumerate(repeaters):
        path = f"mapping.repeaters.{i}"
        if not isinstance(repeater, dict):
            issue(path, "Expected a repeater object")
            continue
        try:
            records = lookup(profile, repeater["collection"])
            if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
                raise ValueError("Collection must be a list of records")
            fields = repeater["fields"]
            if not isinstance(fields, dict) or not fields:
                raise ValueError("Expected a nonempty fields object")
            identity = repeater["identity"]
            names = repeater["identity_fields"]
            if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
                raise ValueError("identity_fields must be a list of field names")
            template = identity["name"]
            if any(field not in names for _, field, _, _ in Formatter().parse(template) if field):
                raise ValueError("Identity template references an unlisted identity field")
            locator(identity, path + ".identity", action=True)
            locator(repeater["editor"], path + ".editor", action=True)
            marker = repeater["existing_summary"]
            locator(marker, path + ".existing_summary", action=True)
            if not isinstance(marker.get("expected_text"), str):
                raise ValueError("Existing summary requires reviewed expected_text")
            for kind, pattern in [("add", ADD), ("save", SAVE)]:
                if kind == "save" and kind not in repeater:
                    continue
                action = repeater[kind]
                locator(action, path + "." + kind, action=True)
                name = re.sub(r"^[^\w]+", "", action.get("name", ""))
                if PROHIBITED.search(name) or not pattern.search(name):
                    issue(
                        path + "." + kind,
                        "Only explicit Add/New and scoped Save record actions are supported",
                    )
            for index, row in enumerate(records):
                for key in names:
                    resolve(profile, f"{repeater['collection']}.{index}.{key}")
                for key, item in fields.items():
                    binding(
                        item,
                        f"{path}.fields.{key}[{index}]",
                        f"{repeater['collection']}.{index}.{key}",
                    )
        except (OSError, KeyError, TypeError, ValueError, IndexError) as exc:
            issue(path, str(exc))
    return issues
