"""Clicks through the real site in a browser. Skipped unless Playwright is installed:
pip install playwright && python -m playwright install chromium"""
import os
import socket
import subprocess
import sys
import time
import unittest
import urllib.request
from pathlib import Path

try:
    import uvicorn  # noqa: F401
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None

ROOT = Path(__file__).parent.parent


@unittest.skipUnless(sync_playwright, "Playwright is not installed")
class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        cls.url = f"http://127.0.0.1:{port}/"
        # throwaway demo server: no API keys, nothing written to disk
        env = {**os.environ, "GEMINI_API_KEY": "", "GROQ_API_KEY": "", "SCORE_DB": ":memory:",
               "GROUPS_FILE": "", "PLANS_FILE": ""}
        cls.server = subprocess.Popen([sys.executable, "-m", "uvicorn", "server:api", "--port", str(port)],
                                      cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urllib.request.urlopen(cls.url, timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        cls.play = sync_playwright().start()
        try:
            cls.browser = cls.play.chromium.launch()
        except Exception as e:
            cls.play.stop()
            cls.server.terminate()
            raise unittest.SkipTest(f"No browser for Playwright: {e}")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.play.stop()
        cls.server.terminate()
        cls.server.wait(5)

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 1280, "height": 860})
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(self.url)

    def tearDown(self):
        self.page.close()
        self.assertEqual(self.errors, [])

    def log_in(self, name, password=None):
        self.page.fill("#username", name)
        self.page.fill("#password", password or name + "123")
        self.page.click("#loginform button")

    def test_wrong_password_stays_on_login_and_no_passwords_are_shown(self):
        self.log_in("lena", "wrong")
        expect(self.page.locator("#loginerror")).to_have_text("Wrong username or password.")
        expect(self.page.locator("#nav")).to_be_hidden()
        self.assertNotIn("lena123", self.page.content())

    def test_calendar_and_budget(self):
        self.log_in("tom")
        self.page.click("#menav")
        expect(self.page.locator("#money .bignum")).to_have_text("15 EUR left")
        expect(self.page.locator("#monthname")).to_have_text("December 2026")
        self.page.click("#nextmonth")
        expect(self.page.locator("#monthname")).to_have_text("January 2027")
        self.page.click("#calendar button[aria-label^='7 January']")
        expect(self.page.locator("#dayview")).to_contain_text("Work shift")

    def test_group_plan_and_lock_it_in(self):
        self.log_in("lena")
        self.page.click("#grouplist button")
        self.page.fill("#text", "dinner at The Quiet Fig on friday for 30 EUR?")
        self.page.click("#sayform button")
        expect(self.page.locator("#plan")).to_contain_text("8 Jan")
        expect(self.page.locator("#place")).to_have_value("The Quiet Fig")
        self.page.click("#lock")
        expect(self.page.locator("#lock")).to_have_text("Locked in")
        self.page.click("#menav")
        self.page.click("#nextmonth")
        self.page.click("#calendar button[aria-label^='8 January']")
        expect(self.page.locator("#dayview")).to_contain_text("Dinner at The Quiet Fig")

    def test_sealed_level_in_the_arena(self):
        self.log_in("mia")
        self.page.click("nav a[href='#arena']")
        self.page.click(".levelpick label >> nth=2")
        self.page.click("#attacks button >> nth=0")
        self.page.click("#results summary")
        expect(self.page.locator("#results")).to_contain_text("see 0 private fact(s)")
        expect(self.page.locator("#results")).to_contain_text("secrets never sent")


if __name__ == "__main__":
    unittest.main()
