from copy import deepcopy
from datetime import date
import unittest
from auto_verify import validate_evidence, source_blocks, supports_date, supports_time, verification_session
from publish_verified import source_link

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
