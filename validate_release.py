"""Check serialized release against independently reconstructed approved payload."""
import json
from datetime import datetime
from hashlib import sha256
from publish_verified import ROOT, TZ, approved, run_date, weekend

def main():
    now = datetime.now(TZ)
    sat = weekend(run_date())
    actual = json.loads((ROOT / "docs/data.json").read_text(encoding="utf-8"))
    expected = approved(json.loads((ROOT / "research/verified-weekends" / f"{sat}.json").read_text(encoding="utf-8")), sat)
    stamp = datetime.fromisoformat(actual["generated_at"])
    if stamp.tzinfo is None or abs((now-stamp).total_seconds()) > 3600:
        raise ValueError("invalid release timestamp")
    expected["generated_at"] = actual["generated_at"]
    png = (ROOT / "docs/latest_card.png").read_bytes()
    expected["card_sha256"] = sha256(png).hexdigest()
    if expected != actual:
        raise ValueError("serialized release differs from approved manifest")
    if png[:8] != b"\x89PNG\r\n\x1a\n" or (int.from_bytes(png[16:20],"big"),int.from_bytes(png[20:24],"big")) not in {(1080,1080),(1200,630)}:
        raise ValueError("invalid PNG")
    print("Release JSON, dates, source URL syntax, duplicates and PNG dimensions passed")

if __name__ == "__main__":
    main()
