import unittest
from source_report import enrich_report

class ReportTests(unittest.TestCase):
    def test_all_rows(self):
        catalog = {"sources":{"台南":[{"id":1,"name":"a","url":"https://a.tw/"},{"id":2,"name":"b"},{"id":3,"name":"c","url":"https://c.tw"}]}}
        report = {"sources":[{"url":"https://a.tw","status":"read_no_candidate"}]}
        result = enrich_report(report, catalog)
        self.assertEqual(len(result["catalog_rows"]), 3)
        self.assertEqual([r["state"] for r in result["catalog_rows"]], ["no_new_activity_detected","restricted","failed"])
