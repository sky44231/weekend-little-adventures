import json
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
from sources import scan, ROOT, domain
from source_report import enrich_report

if __name__ == "__main__":
    records, pages, missing = scan()
    result = dict(checked_at=datetime.now(ZoneInfo("Asia/Taipei")).isoformat(),
                  source_count=len(records), host_count=len({domain(r["url"]) for r in records}),
                  readable_hosts=len({domain(r["url"]) for r in records if r["checked_pages"]}), readable=sum(r["checked_pages"] > 0 for r in records),
                  status_counts=dict(Counter(r["status"] for r in records)),
                  transport_failure_counts=dict(Counter(r["failure_reason"] for r in records
                                                       if r.get("failure_reason") and not r["checked_pages"])),
                  discovered_candidate_pages=len(pages), keyword_only=missing, sources=records)
    enrich_report(result)
    from culture_feed import collect
    from publish_verified import weekend
    from network_diagnostics import diagnose
    _, feed = collect(weekend(datetime.now(ZoneInfo("Asia/Taipei")).date()))
    result["structured_feeds"] = [feed]
    result["network_diagnostics"] = diagnose(records)
    (ROOT / "source-audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print({k: v for k, v in result.items() if k != "sources"})
