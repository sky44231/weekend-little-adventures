from copy import deepcopy
from datetime import date, timedelta
import unittest
from auto_verify import validate_evidence, source_blocks, supports_date, supports_time, verification_session, validate_candidate, keep_unreachable_sessions, merge_verified, recheck_candidates
from publish_verified import source_link
from sources import candidate_excerpt

SAT = date(2026,12,19)

def sample():
    return {"row":{"title":"親子手作活動","city":"屏東","district":"屏東市","venue":"測試場館","summary":"測試資料","sessions":[{"date":"2026-12-19","start":"10:00","end":"17:00","evidence_ids":[0]}]},"evidence":[0]}

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.blocks = source_blocks("屏東市　測試場館　親子・手作活動\n民國115年12月19日 上午10點 至 下午5點")
    def test_normalization_and_listing(self):
        row = validate_evidence(sample(),self.blocks,SAT,"https://example.org/")
        self.assertIn("#:~:text=",row["sessions"][0]["source_url"])
        with self.assertRaises(ValueError):
            source_link("https://example.org/")
    def test_shared_evidence(self):
        data = sample()
        data["row"]["sessions"].append({"date":"2026-12-20","start":"10:00","end":None,"evidence_ids":[0]})
        blocks = source_blocks("屏東市 測試場館 親子手作活動 2026/12/19~12/20 上午10點 至 下午5點")
        self.assertEqual(len(validate_evidence(data,blocks,SAT,"https://example.org/calendar")["sessions"]),2)
    def test_no_invented_fields_or_dates(self):
        for field,value in [("title","不存在"),("venue","不存在"),("city","高雄")]:
            with self.subTest(field=field):
                data = sample()
                data["row"][field] = value
                with self.assertRaises(ValueError):
                    validate_evidence(data,self.blocks,SAT,"https://example.org/event")
        data=sample()
        data["row"]["sessions"][0]["date"]="2026-12-20"
        with self.assertRaises(ValueError):
            validate_evidence(data,self.blocks,SAT,"https://example.org/event")
        data=sample()
        data["row"]["sessions"][0]["evidence_ids"]=[99]
        with self.assertRaises(ValueError):
            validate_evidence(data,self.blocks,SAT,"https://example.org/event")
    def test_dates_and_times(self):
        self.assertTrue(supports_date("２０２６．１２．１９",SAT))
        self.assertFalse(supports_date("2025/12/19",SAT))
        self.assertTrue(supports_time("下午5點","17:00"))
        self.assertFalse(supports_time("下午5點","05:00"))
        self.assertFalse(supports_time("下午5:30","05:30"))
    def test_retry(self):
        with verification_session() as s:
            self.assertIn(500,s.get_adapter("https://example.org").max_retries.status_forcelist)
            self.assertEqual(s.get_adapter("https://example.org").max_retries.total,2)

    def test_needs_matching_title_and_family_evidence(self):
        row = sample()
        row["family_evidence"] = "親子・手作活動"
        validate_candidate(row, {"title":"親子手作活動"}, self.blocks)
        with self.assertRaisesRegex(ValueError, "candidate_title_mismatch"):
            validate_candidate(row, {"title":"南區村史寫作分享會"}, self.blocks)
        with self.assertRaisesRegex(ValueError, "family_evidence_missing"):
            validate_candidate(row, {"title":"親子手作活動"}, source_blocks("測試場館 村史交流"))

    def test_family_activity_without_age_keywords_uses_source_context(self):
        result = sample()
        candidate = {"title": "親子手作活動"}
        result["family_evidence"] = "用軟陶捏出動物造型"
        blocks = source_blocks("測試場館 用軟陶捏出動物造型")
        validate_candidate(result, candidate, blocks)
        result["family_evidence"] = "用蠟筆畫出動物造型"
        with self.assertRaisesRegex(ValueError, "family_evidence_missing"):
            validate_candidate(result, candidate, blocks)

    def test_retains_only_unreachable_previous_slots(self):
        old = sample()["row"]
        for slot in old["sessions"]:
            slot["source_url"] = "https://example.org/event#:~:text=親子手作活動"
        old["sessions"].append({"date":"2026-12-20","start":"09:00",
                                "source_url":"https://example.org/other-event"})
        urls = {"https://example.org/event"}
        self.assertEqual(len(keep_unreachable_sessions([], [old], urls)[0]["sessions"]), 1)
        self.assertEqual(keep_unreachable_sessions([deepcopy(old)], [old], urls), [])
        self.assertEqual(keep_unreachable_sessions([], [old], set()), [])

    def test_target_dates_beyond_early_calendar_entries(self):
        body = "12/01 舊活動 " + "其他資料 " * 1400 + "12/19 週六親子場" + "內容 " * 800 + "12月20日 週日親子場"
        excerpt = candidate_excerpt(body, (SAT, SAT + timedelta(days=1)))
        self.assertIn("週六親子場", excerpt)
        self.assertIn("週日親子場", excerpt)
        self.assertNotIn("舊活動", excerpt)


class WeekendRecoveryTests(unittest.TestCase):
    def test_recurring_announcement_and_closure_exceptions(self):
        sat, sun = date(2026, 12, 26), date(2026, 12, 27)
        self.assertTrue(supports_date("115/11/6-116/1/3，每日17:30–22:00", sun))
        self.assertTrue(supports_date("2026/12/1-12/30，每日開放，週一休館", sun))
        self.assertTrue(supports_date("2026/12/1-12/30，每日開放，週日休館", sat))
        self.assertFalse(supports_date("2026/12/1-12/30，每日開放，週日休館", sun))
        self.assertFalse(supports_date("2026/12/1-12/30，每日開放，115/12/27休園", sun))
        self.assertFalse(supports_date("報名期間：2026/12/1-12/30，每日受理", sun))
        self.assertFalse(supports_date("展期2026/12/1-12/30，詳情另案公告", sun))

    def test_human_review_protects_slots_and_admits_new_events(self):
        old = sample()["row"]
        old["sessions"][0].update(source_url="https://example.org/program")
        changed = deepcopy(old)
        changed["sessions"][0]["start"] = "11:00"
        changed["sessions"].append({"date": "2026-12-20", "start": "11:00",
                                    "source_url": "https://example.org/program"})
        added = deepcopy(old)
        added["title"] = "另場體驗"
        events = merge_verified([changed, added], {"events": [old], "verification_mode": "reviewed"}, set())
        self.assertEqual(len(events), 2)
        self.assertEqual([slot["start"] for slot in events[0]["sessions"]], ["10:00", "11:00"])
        self.assertTrue(events[0]["sessions"][0]["reviewed"])
        self.assertNotIn("reviewed", events[0]["sessions"][1])

    def test_recheck_uses_previous_rejections_without_duplicate_requests(self):
        fresh = [{"source_url": "https://example.org/a", "title": "手作"}]
        prior = [
            {"url": "https://example.org/a", "title": "手作", "status": "rejected"},
            {"url": "https://example.org/b", "title": "繪本", "status": "rejected"},
            {"url": "https://example.org/c", "title": "已收活動", "status": "evidence_checked"},
        ]
        items, count, added = recheck_candidates(fresh, prior)
        self.assertEqual((count, added), (2, 1))
        self.assertEqual([item["title"] for item in items], ["手作", "繪本"])
