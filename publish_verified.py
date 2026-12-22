"""Publish only the separately reviewed event records. Never consumes model output."""
import argparse
from hashlib import sha256
from datetime import date, datetime, time, timedelta
from html import escape
import json
import os
from pathlib import Path
import re
import unicodedata
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Taipei")
ROOT = Path(__file__).resolve().parent
DISTRICTS = {
    "台南": "中西 東 南 北 安平 安南 永康 歸仁 新化 左鎮 玉井 楠西 南化 仁德 關廟 龍崎 官田 麻豆 佳里 西港 七股 將軍 學甲 北門 新營 後壁 白河 東山 六甲 下營 柳營 鹽水 善化 大內 山上 新市 安定".split(),
    "高雄": "楠梓 左營 鼓山 三民 鹽埕 前金 新興 苓雅 前鎮 小港 旗津 鳳山 大寮 鳥松 林園 仁武 大樹 大社 岡山 路竹 橋頭 梓官 彌陀 永安 燕巢 田寮 阿蓮 茄萣 湖內 旗山 美濃 內門 杉林 甲仙 六龜 茂林 桃源 那瑪夏".split(),
    "屏東": "屏東 潮州 東港 恆春 萬丹 長治 麟洛 九如 里港 鹽埔 高樹 萬巒 內埔 竹田 新埤 枋寮 新園 崁頂 林邊 南州 佳冬 琉球 車城 滿州 枋山 霧臺 三地門 瑪家 泰武 來義 春日 獅子 牡丹".split(),
}
CITY = ("台南", "高雄", "屏東")
CATEGORIES = ("遊行", "農作", "展覽", "表演", "手作", "體驗", "節慶", "市集", "其他")
OUTSIDE = re.compile(r"新竹[縣市]|苗栗縣|彰化縣|南投縣|雲林縣|嘉義[縣市]|台中市|台東縣|台北市|新北市|桃園市|基隆市|宜蘭縣|花蓮縣|澎湖縣|金門縣|連江縣")


def weekend(today):
    return today - timedelta(days=1) if today.weekday() == 6 else today + timedelta(days=5 - today.weekday())


def run_date():
    pinned = os.environ.get("WEEKEND_RUN_DATE")
    return date.fromisoformat(pinned) if pinned else datetime.now(TZ).date()


def clean_identity(value):
    value = unicodedata.normalize("NFKC", value).replace("臺", "台")
    return re.sub(r"[\W_]", "", value.casefold())


def event_identity(row):
    return (row["city"], clean_identity(row["district"]).removesuffix("區").removesuffix("鎮")
            .removesuffix("鄉").removesuffix("市"), clean_identity(row["venue"]), clean_identity(row["title"]))


def required_text(v, maximum):
    if not isinstance(v, str) or not v.strip() or len(v) > maximum or re.search(r"待確認|未確認|未定|TBD", v, re.I):
        raise ValueError("缺少已確認的必要欄位")
    return v.strip()


def source_link(v, allow_listing=False):
    url = urlsplit(required_text(v, 900))
    if (url.scheme != "https" or not url.hostname or url.username or url.password
            or "." not in url.hostname or (not allow_listing and not url.fragment.startswith(":~:text=") and url.path.strip("/") in {"", "main", "home", "index.html", "promotion"}
                and not re.search(r"(?:^|&)(?:id|eventid|activityid|newsid|articleid|sn|p|no|cond)=[^&]+", url.query, re.I))):
        raise ValueError("必須填寫活動專屬 HTTPS 公告，不可填首頁")
    return v


def clock(v):
    if not isinstance(v, str) or not re.fullmatch(r"\d{2}:\d{2}", v):
        raise ValueError("場次使用 24 小時制 HH:MM")
    return time.fromisoformat(v)


def approved(raw, saturday):
    sunday = saturday + timedelta(days=1)
    if raw["weekend_start"] != str(saturday) or raw["weekend_end"] != str(sunday):
        raise ValueError("核驗檔日期不符，保留上一版")
    events, seen = [], set()
    for row in raw["events"]:
        city = row["city"]
        district = required_text(row["district"], 10)
        venue = required_text(row["venue"], 150)
        title = required_text(row["title"], 150)
        whole = (district + " " + venue).replace("臺", "台")
        if (city not in DISTRICTS or district.removesuffix("市").removesuffix("區").removesuffix("鎮").removesuffix("鄉") not in DISTRICTS[city]
                or OUTSIDE.search(whole) or any(f"{x}市" in whole or f"{x}縣" in whole for x in CITY if x != city)):
            raise ValueError(f"縣市與場地不相符：{title}")
        key = event_identity(row)
        if key in seen or not row["sessions"]:
            raise ValueError(f"活動重複或沒有已核驗場次：{title}")
        seen.add(key)
        sessions, slot_keys = [], set()
        for slot in row["sessions"]:
            day = date.fromisoformat(slot["date"])
            start = clock(slot["start"]) if slot.get("start") is not None else None
            end = clock(slot["end"]) if slot.get("end") is not None else None
            if day not in {saturday, sunday} or (end is not None and (start is None or end <= start)) or (day, start) in slot_keys:
                raise ValueError(f"場次重複、時間倒置或不屬指定週末：{title}")
            slot_keys.add((day, start))
            sessions.append({"date": str(day), "start": slot.get("start"), "end": slot.get("end"), "source_url": source_link(slot["source_url"])})
        sessions.sort(key=lambda s: (s["date"], s["start"] or "99:99"))
        labels = [
            f'{slot["date"][5:].replace("-", "/")} {slot["start"] or "時間未公告"}'
            + (f'–{slot["end"]}' if slot["end"] else "") for slot in sessions
        ]
        category = row.get("category", "其他")
        if category not in CATEGORIES:
            raise ValueError(f"活動類型無效：{title}")
        events.append({"title": title, "city": city, "location": f"{district}｜{venue}", "category": category,
                       "date": sessions[0]["date"], "date_label": "；".join(labels),
                       "summary": required_text(row["summary"], 180), "highlights": [],
                       "source_url": sessions[0]["source_url"], "sessions": sessions})
    if not events:
        raise ValueError("核驗檔沒有活動，保留上一版")
    return {"schema_version": 1, "generated_at": datetime.now(TZ).isoformat(timespec="seconds"),
            "weekend_start": str(saturday), "weekend_end": str(sunday),
            "events": sorted(events, key=lambda r: r["date"])}


def featured_events(events):
    return [matches[0] for city in CITY if (matches := [r for r in events if r["city"] == city])]


def render(payload, path, width, height):
    from playwright.sync_api import sync_playwright

    featured = featured_events(payload["events"])
    start, end = payload["weekend_start"], payload["weekend_end"]
    colors = [("#feeab4", "✦"), ("#c6ebdf", "✿"), ("#f7d6d1", "☀")]
    cards = []
    for row in featured:
        color, icon = colors[CITY.index(row["city"])]
        cards.append(f'<article style="--accent:{color}"><div class="stamp" aria-hidden="true">{icon}</div><div><b>{escape(row["city"])}</b><h2>{escape(row["title"])}</h2><p>{escape(row["date_label"])}<br>{escape(row["location"])}</p></div></article>')
    html = f"""<!doctype html><html lang="zh-Hant"><meta charset="utf-8">
    <style>
    *{{box-sizing:border-box}} body{{margin:0;background:#f7f4e9;color:#19362a;font:24px/1.45 'Noto Sans CJK TC',sans-serif}}
    main{{height:100vh;padding:44px 50px;border-top:14px solid #256047;display:flex;flex-direction:column;gap:20px}}
    h1{{font-size:66px;margin:0;line-height:1.16}} header p{{margin:8px 0;color:#365747}}
    section{{display:grid;gap:15px;flex:1;align-content:start}} article{{border:2px solid #d9e0cf;border-radius:25px;background:#fffef9;display:grid;grid-template-columns:112px 1fr;gap:20px;padding:22px;align-items:center;min-width:0}}
    .stamp{{background:var(--accent);border-radius:28px;display:grid;place-items:center;min-height:100px;font-size:62px}}
    b{{border-radius:20px;background:var(--accent);padding:3px 13px;font-size:.78em}} h2{{font-size:31px;line-height:1.25;margin:5px 0;overflow-wrap:anywhere}} p{{margin:0;overflow-wrap:anywhere}}
    footer{{color:#365747;font-size:19px}}
    @media(min-aspect-ratio: 3/2){{main{{padding:26px 36px;gap:14px}}h1{{font-size:58px}} section{{grid-template-columns:repeat({len(featured)},minmax(0,1fr))}} article{{display:block;padding:18px;font-size:19px}} .stamp{{min-height:62px;margin-bottom:13px;font-size:43px}} h2{{font-size:24px}}}}
    </style><main><header><h1>週末小探險</h1><p>{start} ～ {end}｜各地精選，完整場次見網站</p></header>
    <section>{"".join(cards)}</section><footer>網站共 {len(payload["events"])} 項已核活動｜名額及異動依主辦公告<br>更新：{escape(payload["generated_at"][:16].replace("T", " "))}（台灣時間）</footer></main>"""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None)
        try:
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            page.set_content(html)
            page.evaluate("document.fonts.ready")
            if not page.locator("main").evaluate("(el) => el.scrollHeight <= el.clientHeight && el.scrollWidth <= el.clientWidth"):
                raise ValueError("圖卡內容超出畫布，保留上一版")
            page.screenshot(path=path, animations="disabled")
        finally:
            browser.close()
    content = path.read_bytes()
    if content[:8] != b"\x89PNG\r\n\x1a\n" or (int.from_bytes(content[16:20], "big"), int.from_bytes(content[20:24], "big")) != (width, height):
        raise ValueError("圖卡尺寸驗證失敗")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--today", type=date.fromisoformat, default=run_date())
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--github-output", type=Path)
    cli = parser.parse_args()
    saturday = weekend(cli.today)
    manifest = ROOT / "research" / "verified-weekends" / f"{saturday}.json"
    if not manifest.is_file():
        print(f"尚無 {saturday} 已核驗活動檔，保留上一個已驗證部署")
        if cli.github_output:
            with cli.github_output.open("a") as f:
                print("ready=false", file=f)
        raise SystemExit("缺少本週核驗檔，停止發布")
    if (cli.width, cli.height) not in {(1080, 1080), (1200, 630)}:
        raise ValueError("不支援的圖卡尺寸")
    payload = approved(json.loads(manifest.read_text(encoding="utf-8")), saturday)
    docs = ROOT / "docs"
    with TemporaryDirectory(dir=docs) as folder:
        temp = Path(folder)
        render(payload, temp / "latest_card.png", cli.width, cli.height)
        payload["card_sha256"] = sha256((temp / "latest_card.png").read_bytes()).hexdigest()
        (temp / "data.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for name in ("data.json", "latest_card.png"):
            (temp / name).replace(docs / name)
    print(f'已核驗 {len(payload["events"])} 項活動，{sum(len(x["sessions"]) for x in payload["events"])} 個場次')
    if cli.github_output:
        with cli.github_output.open("a") as f:
            print("ready=true", file=f)


if __name__ == "__main__":
    main()
