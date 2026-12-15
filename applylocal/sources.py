"""Offline extraction and explicit applicant review; no model APIs or telemetry."""

import hashlib
import json
import re
from pathlib import Path

from .storage import DATA, digest, private_dir, write_json

SECTIONS = (
    "personal",
    "education",
    "employment",
    "languages",
    "certifications",
    "references",
    "commissions",
    "application",
)
COLLECTIONS = set(SECTIONS) - {"personal", "application"}


def empty_profile():
    return {
        "schema_version": 1,
        "sources": {},
        **{name: [] if name in COLLECTIONS else {} for name in SECTIONS},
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
    raise ValueError(f"Unsupported document type: {suffix}")


def norm(value):
    return re.sub(r"\s+", " ", str(value)).strip().casefold()


def cell(value, source, quote, status="verified"):
    return {"value": value, "status": status, "evidence": [{"source": source, "quote": quote}]}


def build_profile(paths):
    """Suggest common CV layouts. Every extracted candidate requires applicant review."""
    profile = empty_profile()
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
    node = profile
    for part in path.split("."):
        node = node[int(part)] if isinstance(node, list) else node[part]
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
    quotes = " ".join(item["quote"] for item in evidence)
    supported = norm(value) in norm(quotes)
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
    """Record an explicit applicant correction, including previously omitted entries."""
    parts = path.split(".")
    if (
        len(parts) < 2
        or parts[0] not in SECTIONS
        or not note.strip()
        or not all(re.fullmatch(r"[a-z][a-z_]*|\d+", part) for part in parts)
    ):
        raise ValueError("Use a profile field path and a nonempty applicant confirmation note")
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
            if "value" in node:
                raise ValueError(
                    "Path must identify a field, not its internal evidence or metadata"
                )
            if part not in node:
                node[part] = [] if parts[i + 1].isdigit() else {}
            node = node[part]
    if not isinstance(node, dict) or "value" in node or parts[-1].isdigit():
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
