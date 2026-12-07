"""Optional local end-to-end check using Playwright and a running server."""
import json
import os
import unittest
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen


@unittest.skipUnless(os.getenv("NOAA_BROWSER") == "1", "Set NOAA_BROWSER=1 for a live browser test")
class BrowserTests(unittest.TestCase):
    def test_exports(self):
        from playwright.sync_api import sync_playwright

        base = os.getenv("PALEO_URL", "http://127.0.0.1:8765")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel=os.getenv("BROWSER_CHANNEL") or None)
            context = browser.new_context(permissions=["clipboard-read", "clipboard-write"])
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base)
            page.get_by_role("button", name="Sanbao Cave").click()
            page.locator("#result").wait_for(timeout=90000)
            with urlopen(base + "/api/studies/10445", timeout=90) as response:
                api = json.load(response, parse_float=Decimal)
            for index in range(-1, 6):
                with self.subTest(selection=index):
                    page.locator("#dataset").select_option(str(index))
                    with page.expect_download() as download:
                        page.locator("#download").click()
                    content = Path(download.value.path()).read_text(encoding="utf-8")
                    page.locator("#copy").click()
                    page.get_by_text("Copied", exact=True).wait_for()
                    clipboard = page.evaluate("navigator.clipboard.readText()")
                    self.assertEqual(clipboard.replace("\r\n", "\n"), content)
                    expected = api if index == -1 else api["datasets"][index]
                    self.assertEqual(json.loads(content, parse_float=Decimal), expected)
                    self.assertEqual(page.locator("#preview").text_content(), content[:8000])
            page.set_viewport_size({"width":390, "height":844})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            page.locator("#study").fill("invalid")
            page.locator("#retrieve").click()
            page.get_by_text("Retrieval failed").wait_for()
            self.assertFalse(errors)
            browser.close()
