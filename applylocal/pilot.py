"""Opt-in, local pilot measurements. No values, URLs or source names are recorded."""

import math
import platform
from datetime import datetime, timezone
from collections import Counter

from .storage import read_json, write_json


def record(directory, payload):
    baseline, assisted = payload.get("manual_minutes"), payload.get("assisted_minutes")
    checked, correct = payload.get("checked_fields"), payload.get("correct_fields")
    if any(
        type(v) not in {int, float} or not math.isfinite(v) or v <= 0 for v in (baseline, assisted)
    ):
        raise ValueError("Enter positive measured times in minutes for both workflows")
    if (
        any(type(v) is not int or v < 0 for v in (checked, correct))
        or not 0 < checked
        or correct > checked
    ):
        raise ValueError("Enter how many fields you checked and how many were correct")
    category = payload.get("category")
    if category not in {"programme", "conference", "profile", "other"}:
        raise ValueError("Choose a form category")
    phase = payload.get("phase")
    if phase not in {"first_setup", "reuse"}:
        raise ValueError("Choose first setup or reuse")
    path = directory / "pilot.json"
    rows = read_json(path) if path.exists() else []
    rows.append(
        {
            "day": datetime.now(timezone.utc).date().isoformat(),
            "category": category,
            "phase": phase,
            "manual_minutes": baseline,
            "assisted_minutes": assisted,
            "checked_fields": checked,
            "correct_fields": correct,
        }
    )
    write_json(path, rows)
    return "Measured pilot result saved locally. Nothing was sent. Export only if you choose to share it."


def diagnostics(directory):
    # Return allowlisted facts only, never exception text, paths, hostnames or values.
    report = directory / "fill_report.json"
    counts = (
        Counter(r.get("status", "unknown") for r in read_json(report)) if report.exists() else {}
    )
    known = {
        "filled",
        "unchanged",
        "entry_saved",
        "review",
        "conflict",
        "planned",
        "entry_planned",
        "skipped",
    }
    return {
        "version": "0.4.0b1",
        "os": platform.system(),
        "results": {key: count for key, count in counts.items() if key in known},
        "pilot": read_json(directory / "pilot.json") if (directory / "pilot.json").exists() else [],
    }
