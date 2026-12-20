"""Standalone, escaped HTML reports; no scripts or external resources."""

import html
import json
from collections import Counter
from pathlib import Path

from .storage import private_dir


def report_html(report, title="FormLocal review report"):
    def escape(value):
        return html.escape(str(value), quote=True)

    counts = Counter(row.get("status", "unknown") for row in report)
    summary = " · ".join(
        f"{count} {escape(status.replace('_', ' '))}" for status, count in sorted(counts.items())
    )
    rows = []
    for row in report:
        status = row.get("status", "unknown")
        kind = (
            status
            if status in {"filled", "unchanged", "conflict", "review", "planned", "entry_saved"}
            else "review"
        )

        def value(key):
            return escape(json.dumps(row[key], ensure_ascii=False)) if key in row else "—"

        rows.append(
            f'<tr><td><code>{escape(row.get("path", ""))}</code></td><td><span class="{kind}">{escape(status.replace("_", " "))}</span></td><td>{escape(row.get("reason", ""))}</td><td>{value("current")}</td><td>{value("source_value")}</td></tr>'
        )
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{escape(title)}</title><style>
body{{font:16px/1.5 system-ui,sans-serif;max-width:1180px;margin:48px auto;padding:0 24px;color:#17243b;background:#f4f6fa}}
h1{{font-size:30px}}p{{color:#4d5d76}}.table{{overflow-x:auto;background:white;border:1px solid #dce3ef;border-radius:12px}}
table{{border-collapse:collapse;width:100%;text-align:left}}th,td{{padding:14px;border-bottom:1px solid #e5eaf2;vertical-align:top;overflow-wrap:anywhere}}
th{{font-size:13px;color:#4d5d76}}span{{display:inline-block;padding:3px 8px;border-radius:6px;white-space:nowrap;background:#e7edff}}
.filled,.unchanged,.entry_saved{{background:#e4f4ec;color:#175939}}.conflict,.review{{background:#fff1d9;color:#815000}}code{{font-size:13px}}
</style><h1>{escape(title)}</h1><p>{summary or "No fields processed."}</p>
<p>Final submission remains manual. Record saves and site autosave may persist changes. This report can contain private values; keep it local.</p>
<div class="table"><table><thead><tr><th>Profile field</th><th>Result</th><th>Explanation</th><th>Existing value</th><th>Source value</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div></html>"""


def write_report(path, report, title="FormLocal review report"):
    path = Path(path)
    private_dir(path.parent)
    path.write_text(report_html(report, title), encoding="utf-8")
    path.chmod(0o600)
    return path
