"""Map every configured catalog row to its observed scan outcome."""
import json
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent

def canonical(value):
    p = urlsplit(value)
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/"), p.query, ""))

def classify(record):
    status = record["status"]
    if status == "candidate_found":
        return "success_candidate", "candidate_only_not_verified"
    if status == "read_no_candidate":
        return "no_new_activity_detected", "no_date_candidate_in_read_pages"
    if status in {"robots_disallowed", "http_401", "http_403", "http_429", "access_wall_or_missing", "insufficient_text", "unsupported_content"}:
        return "restricted", status
    return "failed", record.get("failure_reason") or status

def enrich_report(report, catalog=None):
    if catalog is None:
        catalog = json.loads((ROOT / "research/activity-sources.json").read_text(encoding="utf-8"))
    lookup = {canonical(r["url"]): r for r in report["sources"]}
    rows = []
    for city, entries in catalog["sources"].items():
        for index, entry in enumerate(entries):
            url = entry.get("url")
            record = lookup.get(canonical(url)) if url else None
            state, reason = classify(record) if record else ("restricted", "missing_url") if not url else ("failed", "not_scanned")
            rows.append(dict(source_id=f"{city}:{entry.get('id', index+1)}", city=city, name=entry["name"], source_type=entry.get("category"), url=url, state=state, reason=reason, raw_status=record["status"] if record else None, replacement_readable=bool(record and record.get("replacement_checked_pages")), replacement_attempts=record.get("replacement_attempts", []) if record else []))
    report["replacement_readable_sources"] = sum(bool(r.get("replacement_checked_pages")) for r in report["sources"])
    report["effective_readable_catalog_rows"] = sum(r["state"] in {"success_candidate", "no_new_activity_detected"} or r["replacement_readable"] for r in rows)
    report["catalog_rows"] = rows
    report["catalog_status_counts"] = dict(Counter(r["state"] for r in rows))
    return report
