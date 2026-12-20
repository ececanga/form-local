"""Offline extraction and explicit user review; no model APIs or telemetry."""

import hashlib
import json
import re
from pathlib import Path

from .storage import DATA, digest, private_dir, write_json

LEGACY_SECTIONS = (
    "personal",
    "education",
    "employment",
    "languages",
    "certifications",
    "references",
    "commissions",
    "application",
)
SECTIONS = (*LEGACY_SECTIONS, "data")
COLLECTIONS = set(LEGACY_SECTIONS) - {"personal", "application"}


def empty_profile(legacy=False):
    return {
        "schema_version": 2,
        "sources": {},
        "data": {},
        **({name: [] if name in COLLECTIONS else {} for name in LEGACY_SECTIONS} if legacy else {}),
        "issues": [],
    }


def extract_text(path):
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    if suffix == ".docx":
        from docx import Document

        doc = Document(path)
        return "\n".join(
            [p.text for p in doc.paragraphs]
            + [" | ".join(c.text for c in row.cells) for table in doc.tables for row in table.rows]
        )
    if suffix in {".txt", ".md"}:
        return path.read_text(encoding="utf-8")
    if suffix == ".json":
        values = structured_values(path)
        return (
            json.dumps(values, ensure_ascii=False, indent=2)
            + "\n\nDecoded values:\n"
            + "\n".join(str(value) for _, value in scalar_items(values))
        )
    raise ValueError(f"Unsupported document type: {suffix}")


def norm(value):
    return re.sub(r"\s+", " ", str(value)).strip().casefold()


def cell(value, source, quote, status="verified"):
    return {"value": value, "status": status, "evidence": [{"source": source, "quote": quote}]}


def is_cell(node):
    return (
        isinstance(node, dict)
        and "value" in node
        and isinstance(node.get("status"), str)
        and node["status"] in {"verified", "needs_review"}
        and isinstance(node.get("evidence"), list)
    )


def structured_values(path):
    def reject_constant(value):
        raise ValueError(f"Non-finite JSON number is unsupported: {value}")

    values = json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=reject_constant)
    if not isinstance(values, dict):
        raise ValueError("Structured form data must be a JSON object")
    list(scalar_items(values))
    return values


def scalar_items(node, prefix="data"):
    """Yield arbitrary scalar leaves; lists of scalars are single multi-select values."""
    if isinstance(node, dict):
        for key, value in node.items():
            if not re.fullmatch(r"[a-z][a-z0-9_]*", key):
                raise ValueError("JSON keys must use lowercase snake_case without dots")
            yield from scalar_items(value, f"{prefix}.{key}")
    elif isinstance(node, list) and node and any(isinstance(value, (dict, list)) for value in node):
        if not all(isinstance(value, dict) for value in node):
            raise ValueError("Repeatable JSON records must be a list of objects")
        for index, value in enumerate(node):
            yield from scalar_items(value, f"{prefix}.{index}")
    else:
        yield prefix, node


def lookup(profile, path):
    parts = path.split(".")
    if (
        not parts
        or parts[0] not in SECTIONS
        or not all(re.fullmatch(r"[a-z][a-z0-9_]*|\d+", part) for part in parts)
    ):
        raise ValueError("Use a data field path; source metadata cannot be mapped to forms")
    node = profile
    for part in parts:
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node


def merge_structured(profile, values, sid):
    def merge(target, incoming):
        for key, value in incoming.items():
            if isinstance(value, dict):
                old = target.setdefault(key, {})
                if not isinstance(old, dict) or is_cell(old):
                    raise ValueError("Conflicting structured data shapes; use separate profiles")
                merge(old, value)
            elif isinstance(value, list) and value and isinstance(value[0], dict):
                if key in target:
                    raise ValueError(
                        "Repeated records from multiple JSON files need explicit reconciliation"
                    )
                target[key] = [{} for _ in value]
                for record, original in zip(target[key], value):
                    merge(record, original)
            else:
                candidate = cell(value, sid, str(value), status="needs_review")
                old = target.get(key)
                if old and not is_cell(old):
                    raise ValueError("Conflicting structured data shapes; use separate profiles")
                if old and not typed_equal(old["value"], value):
                    old["status"] = "needs_review"
                    old.setdefault("alternatives", []).append(candidate)
                    profile["issues"].append(f"Conflicting structured field: {key}")
                elif not old:
                    target[key] = candidate

    merge(profile.setdefault("data", {}), values)


def typed_equal(left, right):
    """JSON booleans, numbers and array members retain their actual types."""
    if type(left) is not type(right):
        return False
    if isinstance(left, list):
        return len(left) == len(right) and all(typed_equal(a, b) for a, b in zip(left, right))
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(typed_equal(left[k], right[k]) for k in left)
    return left == right


def build_profile(paths):
    """Import structured data and suggest common CV layouts; user review is required."""
    profile = empty_profile(legacy=any(Path(path).suffix.lower() != ".json" for path in paths))
    extracted = private_dir(DATA / "extracted")

    def put(section, key, value, sid, quote):
        candidate = cell(value, sid, quote, status="needs_review")
        old = section.get(key)
        if old and norm(old["value"]) != norm(value):
            old.setdefault("alternatives", []).append(candidate)
            profile["issues"].append(f"Conflicting values for {key}; review source evidence.")
        elif old:
            old["evidence"].extend(candidate["evidence"])
        else:
            section[key] = candidate

    def add(collection, values, identity, sid, quote):
        existing = next(
            (
                r
                for r in profile[collection]
                if all(norm(r[k]["value"]) == norm(values[k]) for k in identity)
            ),
            None,
        )
        if existing is None:
            existing = {}
            profile[collection].append(existing)
        for key, value in values.items():
            put(existing, key, value, sid, quote)

    email_pattern = r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}"
    for original in paths:
        path = Path(original).expanduser().resolve(strict=True)
        sid = digest(path)[:16]
        text = extract_text(path)
        target = extracted / f"{sid}.txt"
        target.write_text(text, encoding="utf-8")
        target.chmod(0o600)
        profile["sources"][sid] = {
            "path": str(path),
            "sha256": digest(path),
            "text_path": str(target),
            "text_sha256": digest(target),
        }
        if path.suffix.lower() == ".json":
            merge_structured(profile, structured_values(path), sid)
            continue
        if len(text.strip()) < 40:
            profile["issues"].append(
                f"{path.name}: little usable text; use local OCR or manual transcription."
            )
        if any(word in path.stem.casefold() for word in ["motivation", "cover", "letter"]):
            put(profile["application"], "text", text.strip(), sid, text.strip())
            continue
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        header_end = next(
            (
                i
                for i, line in enumerate(lines[:12])
                if re.fullmatch(
                    r"(Research )?Profile|Education|.*Experience|.*References", line, re.I
                )
            ),
            12,
        )
        for line in lines[:header_end]:
            email = re.search(email_pattern, line)
            if email:
                put(profile["personal"], "email", email[0], sid, line)
            phone = re.search(r"(?<!\w)\+\d[\d ()-]{7,}\d", line)
            if phone:
                put(profile["personal"], "phone", re.sub(r"[^+\d]", "", phone[0]), sid, line)
            labelled = re.match(
                r"^(First name|Last name|Full name|City|Country|Address|Postcode):\s*(.+)$",
                line,
                re.I,
            )
            if labelled:
                key = labelled[1].lower().replace(" ", "_")
                put(profile["personal"], key, labelled[2], sid, line)
        section = ""
        for i, line in enumerate(lines):
            if re.fullmatch(r"(Academic (and Professional )?)?References|Referees", line, re.I):
                section = "references"
            elif re.fullmatch(
                r"(Professional |Work |Teaching )?Experience|Employment( History)?", line, re.I
            ):
                section = "employment"
            elif re.fullmatch(
                r"Education|Languages|Certifications|Certificates|Projects|Skills", line, re.I
            ):
                section = line.lower()
            degree = re.match(
                r"^(M\.?Sc\.?|B\.?Sc\.?|Ph\.?D\.?|Master|Bachelor|Associate Degree)\s+(?:in\s+)?(.+?),\s*(.+?)\s+(\d{4})\s*[-–]\s*(\d{4}|Present)$",
                line,
                re.I,
            )
            if degree:
                add(
                    "education",
                    dict(
                        zip(
                            ("degree", "subject", "institution", "start_date", "end_date"),
                            degree.groups(),
                        )
                    ),
                    ["institution", "degree"],
                    sid,
                    line,
                )
            job = re.match(
                r"^(.+?)\s*\|\s*(.+?)\s+(\d{2}/\d{4})\s*[-–]\s*(\d{2}/\d{4}|Present)$", line
            )
            if job and section == "employment":
                values = {
                    "title": job[1],
                    "employer": job[2],
                    "start_date": f"{job[3][3:]}-{job[3][:2]}",
                    "end_date": f"{job[4][3:]}-{job[4][:2]}" if job[4] != "Present" else "Present",
                }
                add("employment", values, ["title", "start_date"], sid, line)
            for language, level in re.findall(
                r"([\wÀ-ž]+(?:[ -][\wÀ-ž]+)?):\s*(Native(?: language)?|Mother tongue|[ABC][12]|Beginner|Intermediate|Advanced|Fluent)\b",
                line,
                re.I,
            ):
                add("languages", {"language": language, "level": level}, ["language"], sid, line)
            if section == "references" and "|" in line and i + 1 < len(lines):
                mail = re.search(email_pattern, lines[i + 1])
                if mail:
                    name, relationship = line.split("|", 1)
                    add(
                        "references",
                        {
                            "name": name.strip(),
                            "relationship": relationship.strip(),
                            "email": mail[0],
                        },
                        ["email"],
                        sid,
                        line + "\n" + lines[i + 1],
                    )
        profile["issues"].append(
            f"{path.name}: compare all candidates and omitted history with the source; arbitrary layouts are not fully parsed."
        )
    profile["issues"].extend(
        [
            "Extracted candidates require explicit review before filling.",
            "Missing dates, consent choices and credentials are never inferred.",
            "Year-only dates cannot fill month/day selectors. Confirm missing precision yourself.",
        ]
    )
    return profile


def validate_sources(profile):
    for sid, source in profile["sources"].items():
        for path_key, hash_key in [("path", "sha256"), ("text_path", "text_sha256")]:
            if digest(source[path_key]) != source[hash_key]:
                raise ValueError(f"Source {sid} changed; re-extract and review before filling.")


def resolve(profile, path):
    node = lookup(profile, path)
    if not isinstance(node, dict) or node.get("status") != "verified" or "value" not in node:
        raise ValueError("Missing or unresolved source value")
    evidence = node.get("evidence", [])
    if not evidence:
        raise ValueError("Value has no source evidence")
    for item in evidence:
        text = Path(profile["sources"][item["source"]]["text_path"]).read_text(encoding="utf-8")
        if norm(item["quote"]) not in norm(text):
            raise ValueError("Evidence quotation is absent from source")
    value = node["value"]
    if value is None:
        raise ValueError(
            "Null is missing information; provide a confirmed value or omit this binding"
        )
    quotes = " ".join(item["quote"] for item in evidence)
    supported = norm(value) in norm(quotes)
    if isinstance(value, (bool, int, float, list)):
        # Typed JSON values must match a complete quoted value, not a substring
        # (for example changing team size 12 to 1 must not pass evidence checks).
        supported = any(norm(value) == norm(item["quote"]) for item in evidence)
    if path.endswith(".phone"):
        digits = re.sub(r"[^\d]", "", str(value))
        supported = bool(digits) and digits in re.sub(r"[^\d]", "", quotes)
    if path.endswith(("_date", ".date")) and re.fullmatch(r"\d{4}-\d{2}", str(value)):
        supported = supported or str(value)[5:] + "/" + str(value)[:4] in quotes
    if not supported:
        raise ValueError(
            "Value is not supported by its quoted evidence; add a source document or correct the profile"
        )
    return value


def extract(paths, output):
    profile = build_profile(paths)
    write_json(output, profile)
    return profile


def review_value(profile, path, value, note):
    """Record an explicit user confirmation, including arbitrary data and repeated records."""
    parts = path.split(".")
    if (
        len(parts) < 2
        or parts[0] not in SECTIONS
        or not note.strip()
        or not all(re.fullmatch(r"[a-z][a-z0-9_]*|\d+", part) for part in parts)
    ):
        raise ValueError("Use a profile field path and a nonempty user confirmation note")
    node = profile
    for i, part in enumerate(parts[:-1]):
        if isinstance(node, list):
            index = int(part)
            if index > len(node):
                raise ValueError("Add repeatable entries in order; list indices cannot have gaps")
            if index == len(node):
                node.append({})
            node = node[index]
        else:
            if is_cell(node):
                raise ValueError(
                    "Path must identify a field, not its internal evidence or metadata"
                )
            if part not in node:
                node[part] = [] if parts[i + 1].isdigit() else {}
            node = node[part]
    if not isinstance(node, dict) or is_cell(node) or parts[-1].isdigit():
        raise ValueError("Path must identify a profile field")
    body = json.dumps(
        {"path": path, "value": value, "applicant_note": note}, ensure_ascii=False, indent=2
    )
    body += "\n\nConfirmed value:\n" + str(value) + "\n"
    key = hashlib.sha256(body.encode()).hexdigest()[:16]
    target = private_dir(DATA / "clarifications") / f"{key}.txt"
    target.write_text(body, encoding="utf-8")
    target.chmod(0o600)
    profile["sources"][key] = {
        "path": str(target),
        "sha256": digest(target),
        "text_path": str(target),
        "text_sha256": digest(target),
        "kind": "applicant clarification",
    }
    old = node.get(parts[-1])
    node[parts[-1]] = cell(value, key, str(value))
    node[parts[-1]]["review_note"] = note
    if old:
        node[parts[-1]]["previous"] = old
