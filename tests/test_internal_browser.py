import unittest

from ui.internal_browser import browser_url


class InternalBrowserAddressTests(unittest.TestCase):
    def test_address_and_search(self):
        self.assertEqual(browser_url("example.com/path"), "https://example.com/path")
        self.assertEqual(browser_url("https://example.com/?q=a"), "https://example.com/?q=a")
        self.assertEqual(browser_url("fundos imobiliarios"), "https://www.google.com/search?q=fundos+imobiliarios")

    def test_non_web_schemes_cannot_execute_or_open_local_files(self):
        for text in ("javascript:alert(1)", "file:///C:/secret.txt", "data:text/html,test"):
            with self.subTest(text=text):
                self.assertTrue(browser_url(text).startswith("https://www.google.com/search?q="))
