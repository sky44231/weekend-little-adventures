import unittest
from datetime import date
from culture_feed import parse_rows
from sources import DYNAMIC_HOSTS

SAT=date(2026,12,19)
def event():
    return {"UID":"123456789abcdef","category":"4","title":"親子繪本測試","descriptionFilterHtml":"親子共讀","showInfo":[{"time":"2026/12/19 10:00:00","endTime":"2026/12/19 11:00:00","location":"屏東縣屏東市測試路1號","locationName":"測試圖書館"}]}

class V24(unittest.TestCase):
    def test_structured_event(self):
        rows,_=parse_rows([event()],SAT)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["district"],"屏東市")
        self.assertIn("id=123456789abcdef",rows[0]["sessions"][0]["source_url"])
    def test_reject_missing_or_wrong_location(self):
        for address in ["屏東","台北市大安區測試路","台南市測試路"]:
            e=event();e["showInfo"][0]["location"]=address
            self.assertEqual(parse_rows([e],SAT)[0],[])
    def test_no_assumed_repeat_or_cancelled(self):
        e=event();e["showInfo"][0]["time"]="2026/12/18 10:00:00"
        self.assertEqual(parse_rows([e],SAT)[0],[])
        e=event();e["comment"]="活動取消"
        self.assertEqual(parse_rows([e],SAT)[0],[])
    def test_no_multiday_end(self):
        e=event();e["showInfo"][0]["endTime"]="2026/12/20 10:00:00"
        self.assertEqual(parse_rows([e],SAT)[0],[])
    def test_render_allowlist(self):
        self.assertEqual(len(DYNAMIC_HOSTS),5)
        self.assertNotIn("www.beclass.com",DYNAMIC_HOSTS)
