from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import unittest

from publish_verified import approved, featured_events, weekend

PREVIEW = Path(__file__).parent / "research/verified-weekends/2026-12-12.json"
SAT = date(2026, 12, 12)


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(PREVIEW.read_text(encoding="utf-8"))

    def test_all_cities_and_source_sessions(self):
        result = approved(self.data, SAT)
        self.assertEqual(len(result["events"]), 8)
        self.assertEqual(sum(len(e["sessions"]) for e in result["events"]), 14)
        self.assertEqual([x["city"] for x in featured_events(result["events"])], ["台南", "高雄", "屏東"])
        show = next(x for x in result["events"] if x["title"] == "聖誕魔法奇幻夜")
        self.assertEqual([s["date"] for s in show["sessions"]], ["2026-12-12", "2026-12-13"])
        self.assertEqual(len({s["source_url"] for s in show["sessions"]}), 2)

    def test_hsinchu_as_pingtung_is_rejected(self):
        r = self.data["events"][0]
        r.update(title="關西仙草節", city="屏東", district="恆春鎮", venue="新竹縣關西鎮")
        with self.assertRaisesRegex(ValueError, "縣市"):
            approved(self.data, SAT)

    def test_wrong_district_pending_missing_or_generic_source(self):
        for edit in ["district", "pending", "past", "homepage", "end", "missing"]:
            with self.subTest(edit=edit):
                data = deepcopy(self.data)
                r = data["events"][0]
                slot = r["sessions"][0]
                if edit == "district":
                    r.update(city="高雄", district="麻豆區")
                elif edit == "pending":
                    slot["start"] = "待確認"
                elif edit == "past":
                    slot["date"] = "2026-12-06"
                elif edit == "homepage":
                    slot["source_url"] = "https://www.nmmba.gov.tw/"
                elif edit == "end":
                    slot["end"] = "09:00"
                else:
                    r["sessions"] = []
                with self.assertRaises(ValueError):
                    approved(data, SAT)

    def test_known_date_does_not_require_announced_time(self):
        row = self.data["events"][0]
        row["category"] = "市集"
        slot = row["sessions"][0]
        slot.update(start=None, end=None)
        event = next(x for x in approved(self.data, SAT)["events"] if x["title"] == row["title"])
        self.assertEqual(event["category"], "市集")
        self.assertIn("時間未公告", event["date_label"])
        self.assertIsNone(event["sessions"][0]["start"])

    def test_normalized_duplicate(self):
        row = deepcopy(self.data["events"][0])
        row["title"] += "！"
        self.data["events"].append(row)
        with self.assertRaisesRegex(ValueError, "重複"):
            approved(self.data, SAT)

    def test_current_week_or_respect_weekend(self):
        self.assertEqual(weekend(date(2026, 12, 7)), SAT)
        self.assertEqual(weekend(date(2026, 12, 13)), SAT)
        with self.assertRaises(ValueError):
            approved(self.data, date(2026, 12, 19))


if __name__ == "__main__":
    unittest.main()
