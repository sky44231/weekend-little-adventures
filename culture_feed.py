"""Licensed public culture feed; deterministic weekend/location verification."""
from datetime import datetime, timedelta
from collections import Counter
from urllib.parse import urlencode
import re
import requests
from bs4 import BeautifulSoup
from publish_verified import DISTRICTS, approved, source_link
from sources import AGENT

FEED = "https://cloud.culture.tw/frontsite/trans/SearchShowAction.do?category=4&method=doFindTypeJ"
DETAIL = "https://cloud.culture.tw/frontsite/opendata/activityOpenDataJsonAction.do"
CANCEL = re.compile(r"活動取消|取消辦理|取消舉辦|延期辦理|暫停辦理|停辦|活動延期")
MAX_BYTES = 20_000_000

def clean(value):
    return " ".join(BeautifulSoup(str(value or ""), "html.parser").stripped_strings)

def dt(value):
    if not isinstance(value, str):
        raise ValueError("missing_time")
    return datetime.fromisoformat(value.replace("/", "-"))

def location(value):
    address = clean(value).replace("臺", "台")
    for city, districts in DISTRICTS.items():
        prefix = city + ("縣" if city == "屏東" else "市")
        if prefix not in address:
            continue
        rest = address.split(prefix, 1)[1].lstrip()
        for district in sorted(districts, key=len, reverse=True):
            match = re.match(re.escape(district) + r"[區鄉鎮市]", rest)
            if match:
                return city, match.group()
    raise ValueError("outside_or_missing_district")

def parse_rows(items, sat):
    rows, reasons = {}, Counter()
    for item in items:
        if not isinstance(item, dict):
            reasons["invalid_record"] += 1
            continue
        uid = str(item.get("UID", ""))
        title = clean(item.get("title"))
        desc = clean(item.get("descriptionFilterHtml"))
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", uid) or str(item.get("category")) != "4" or not title:
            reasons["invalid_or_not_family"] += 1
            continue
        if CANCEL.search(title + " " + clean(item.get("comment")) + " " + desc):
            reasons["cancel_or_postpone"] += 1
            continue
        detail = DETAIL + "?" + urlencode({"id":uid,"method":"doFindActivityById"})
        for slot in item.get("showInfo") or []:
            try:
                start = dt(slot.get("time"))
                if start.date() not in (sat, sat + timedelta(days=1)):
                    raise ValueError("outside_weekend")
                # Midnight without explicit time is often a placeholder; never invent hours.
                if start.hour == 0 and start.minute == 0:
                    raise ValueError("ambiguous_midnight")
                city, district = location(slot.get("location"))
                venue = clean(slot.get("locationName")) or clean(slot.get("location"))
                end = dt(slot["endTime"]) if slot.get("endTime") else None
                if end and (end.date() != start.date() or end <= start):
                    raise ValueError("multi_day_or_invalid_end")
                entry = {"date":str(start.date()),"start":start.strftime("%H:%M"),"source_url":detail}
                if end:
                    entry["end"] = end.strftime("%H:%M")
                summary = ((desc[:145] + ("…" if len(desc)>145 else "")) if desc else "活動內容請參考文化部公開資料。") + "｜資料：文化部"
                key = (uid,city,district,venue)
                row = rows.setdefault(key,{"title":title,"city":city,"district":district,"venue":venue,"summary":summary,"sessions":[]})
                if not any(s["date"]==entry["date"] and s["start"]==entry["start"] for s in row["sessions"]):
                    row["sessions"].append(entry)
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                reasons[str(exc)[:100]] += 1
    valid = []
    for row in rows.values():
        try:
            approved({"weekend_start":str(sat),"weekend_end":str(sat+timedelta(days=1)),"events":[row]},sat)
            valid.append(row)
        except ValueError:
            reasons["publisher_validation"] += 1
    return valid, dict(reasons)

def collect(sat):
    report = {"url":FEED,"dataset":"https://data.gov.tw/dataset/6014","status":"failed","count":0}
    try:
        with requests.get(FEED,headers={"User-Agent":AGENT},timeout=(10,35),stream=True,allow_redirects=False) as resp:
            resp.raise_for_status()
            if resp.status_code != 200:
                raise ValueError("non_200")
            data = bytearray()
            for chunk in resp.iter_content(65536):
                data.extend(chunk)
                if len(data)>MAX_BYTES:
                    raise ValueError("feed_too_large")
        import json
        items=json.loads(data)
        if not isinstance(items,list):
            raise ValueError("unexpected_feed_schema")
        rows, reasons=parse_rows(items,sat)
        report.update(status="candidate_found" if rows else "read_no_candidate",count=len(rows),received=len(items),rejections=reasons,by_city=dict(Counter(x["city"] for x in rows)))
        return rows,report
    except (requests.RequestException, ValueError, TypeError, AttributeError) as exc:
        report["reason"]=type(exc).__name__ + ": " + str(exc)[:160]
        return [],report
