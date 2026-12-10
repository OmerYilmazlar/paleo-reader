"""Verify actual browser downloads against the independently retrieved NOAA tables."""
import csv
import io
import os
import threading
import unittest
from pathlib import Path
from urllib.request import urlopen


@unittest.skipUnless(os.getenv("NOAA_BROWSER") == "1", "Set NOAA_BROWSER=1 for live CSV checks")
class CsvBrowserTests(unittest.TestCase):
    def test_table_and_downloads(self):
        from playwright.sync_api import sync_playwright
        from werkzeug.serving import make_server
        from app import app

        site = os.getenv("PAGES_TEST_URL")
        if not site:
            server = make_server("127.0.0.1", 0, app)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            site = f"http://127.0.0.1:{server.server_port}"
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel=os.getenv("BROWSER_CHANNEL") or None)
            page = browser.new_page()
            page.goto(site)
            if page.locator("#lookup").count():
                page.get_by_role("button", name="Sanbao Cave").click()
            page.locator("#result").wait_for(timeout=90000)
            self.assertEqual(page.locator(".measurements").count(), 6)
            page.locator(".measurements summary").first.click()
            first_rows = page.locator(".measurements").first.locator("tbody tr")
            first_rows.first.wait_for()
            self.assertEqual(first_rows.count(), 25)
            total = 0
            for i in range(6):
                page.locator("#dataset").select_option(str(i))
                section = page.locator(".measurements")
                url = page.locator("#source").get_attribute("href")
                with urlopen(url, timeout=30) as source:
                    lines = source.read().decode("utf-8-sig").splitlines()
                start = lines.index("# Data:")
                expected = [line.split("\t") for line in lines[start+1:] if line and not line.startswith("#")]
                section.get_by_role("button", name="Next").click()
                self.assertEqual(section.locator("tbody tr").first.locator("td").all_text_contents(), expected[26])
                section.get_by_role("button", name="Previous").click()
                self.assertEqual(section.locator("tbody tr").first.locator("td").all_text_contents(), expected[1])
                with page.expect_download() as download:
                    section.get_by_role("button", name="Download CSV").click()
                with Path(download.value.path()).open(encoding="utf-8", newline="") as f:
                    self.assertEqual(list(csv.reader(f)), expected)
                total += len(expected) - 1
            self.assertEqual(total, 1433)
            special = ['a,b', 'quote "here"', 'two\nlines', '', '1.2300000000000000001']
            record = page.evaluate("fields => fields.map(csvField).join(',')", special)
            self.assertEqual(next(csv.reader(io.StringIO(record))), special)
            browser.close()
