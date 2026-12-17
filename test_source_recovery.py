import unittest
from sources import recovery_urls, inspect_page

class RecoveryTests(unittest.TestCase):
    def test_dns_variant(self):
        r = {"url":"https://www.example.org/events","stage":"robots","status":"ConnectionError","failure_reason":"dns_resolution"}
        self.assertEqual(recovery_urls(r),["https://example.org/events"])
    def test_no_denial_bypass(self):
        for code in ("http_403","http_429","robots_disallowed"):
            self.assertEqual(recovery_urls({"url":"https://example.org/events","stage":"robots","status":code}),[])
    def test_obsolete_path(self):
        self.assertEqual(recovery_urls({"url":"https://example.org/events","stage":"entry","status":"http_404"}),["https://example.org/"])
    def test_thin_links_not_readable(self):
        raw = b"<html><body><a href='/events'>Events</a></body></html>"
        _, content, links = inspect_page(raw,"https://example.org/",allow_thin=True)
        self.assertLess(len(content),40)
        self.assertEqual(links,["https://example.org/events"])
        with self.assertRaisesRegex(ValueError,"insufficient_text"):
            inspect_page(raw,"https://example.org/")
    def test_real_content(self):
        raw = b"<html><main>x</main><body><article>"+b"Real public activity announcement. "*4+b"</article></body></html>"
        self.assertGreaterEqual(len(inspect_page(raw,"https://example.org/")[1]),40)

    def test_challenge_is_not_readable(self):
        raw = b"<html><title>Checking your browser</title><body>"+b"Please wait for verification. "*5+b"</body></html>"
        with self.assertRaisesRegex(ValueError,"access_wall_or_missing"):
            inspect_page(raw,"https://example.org/.within.website/")
