"""Form filling against a made-up form on this computer. No real site is opened."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from agents import filler

FORM = """<form onsubmit="window.sent=true;return false">
<div class="application-question"><div class="application-label">Resume/CV *</div><input type="file" name="resume"></div>
<div class="application-question"><div class="application-label">Full name *</div><input name="name" required></div>
<div class="application-question"><div class="application-label">Email *</div><input type="email" name="email" required></div>
<label for="p">Phone</label><input id="p" type="tel"><label for="l">LinkedIn URL</label><input id="l" name="urls[LinkedIn]">
<label for="s">Expected salary *</label><input id="s" required>
<fieldset><legend>Do you need a visa? *</legend><input type="radio" name="v" required>Yes<input type="radio" name="v">No</fieldset>
<label for="d">Disability status</label><select id="d"><option></option><option>Yes</option><option>No</option></select>
<input name="trap" style="display:none"><button>Submit application</button></form>"""
ANSWERS = [{"question": "Full name", "answer": "Sample Person", "field": "full_name"},
           {"question": "Email", "answer": "a@b.c", "field": "email"},
           {"question": "Phone", "answer": "90000 00000", "field": "phone"},
           {"question": "LinkedIn profile", "answer": "https://www.linkedin.com/in/x", "field": "linkedin"},
           {"question": "Expected salary", "answer": "", "field": "expected_salary"}]


class FillerTests(unittest.TestCase):
    def test_fills_approved_answers_and_never_submits(self):
        with TemporaryDirectory() as folder, sync_playwright() as tool:
            resume = Path(folder) / "resume.docx"
            resume.write_bytes(b"x")
            browser = tool.chromium.launch(channel="msedge", headless=True)
            page = browser.new_page()
            page.set_content(FORM)
            done, left = filler.fill_page(page, ANSWERS, resume)
            values = page.evaluate("[...document.querySelectorAll('input:not([type=radio]),select')].map(e => e.value)")
            sent = page.evaluate("window.sent")
            page.set_content("<input type=password>")
            blocked = filler.blocked_by(page)
            page.set_content("<iframe src='data:text/html,captcha' title='captcha challenge' width=400 height=400></iframe>")
            captcha = filler.blocked_by(page)
            browser.close()
        self.assertEqual(values[1:], ["Sample Person", "a@b.c", "90000 00000", "https://www.linkedin.com/in/x", "", "", ""])
        self.assertTrue(values[0].endswith("resume.docx"))
        self.assertEqual(len(done), 5)
        self.assertEqual(left, ["Expected salary", "Do you need a visa?"])
        self.assertIsNone(sent)
        self.assertIn("login", blocked)
        self.assertIn("CAPTCHA", captcha)

    def test_only_real_lever_and_ashby_addresses(self):
        self.assertEqual(filler.form_address("lever", "https://jobs.lever.co/a/1"), "https://jobs.lever.co/a/1/apply")
        self.assertEqual(filler.form_address("ashby", "https://jobs.ashbyhq.com/a/1/application"),
                         "https://jobs.ashbyhq.com/a/1/application")
        for url in ("https://jobs.lever.co.evil.com/a", "http://jobs.lever.co/a", "https://linkedin.com/jobs"):
            self.assertIsNone(filler.form_address("lever", url))
