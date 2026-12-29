"""Form filling against a made-up form on this computer. No real site is opened."""
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from agents import filler
from services import applications, boards_rules, db, job_store, paths
from tests.base import TempHome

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
            done, left = filler.fill_page(page, ANSWERS, ("Sample_Person_Resume.docx", b"x"))
            values = page.evaluate("[...document.querySelectorAll('input:not([type=radio]),select')].map(e => e.value)")
            sent = page.evaluate("window.sent")
            page.set_content("<input type=password>")
            blocked = filler.blocked_by(page)
            page.set_content("<iframe src='data:text/html,captcha' title='captcha challenge' width=400 height=400></iframe>")
            captcha = filler.blocked_by(page)
            browser.close()
        self.assertEqual(values[1:], ["Sample Person", "a@b.c", "90000 00000", "https://www.linkedin.com/in/x", "", "", ""])
        self.assertTrue(values[0].endswith("Sample_Person_Resume.docx"))  # no job ID for the employer to see
        self.assertEqual(len(done), 6)  # the resume counts twice, once by its label
        self.assertEqual([label for label, _ in left], ["Expected salary", "Do you need a visa?"])
        self.assertIsNone(sent)
        self.assertIn("login", blocked)
        self.assertIn("CAPTCHA", captcha)

    def test_only_real_lever_and_ashby_addresses(self):
        self.assertEqual(boards_rules.form_address("lever", "https://jobs.lever.co/a/1"), "https://jobs.lever.co/a/1/apply")
        self.assertEqual(boards_rules.form_address("ashby", "https://jobs.ashbyhq.com/a/1/application"),
                         "https://jobs.ashbyhq.com/a/1/application")
        for url in ("https://jobs.lever.co.evil.com/a", "http://jobs.lever.co/a", "https://linkedin.com/jobs"):
            self.assertIsNone(boards_rules.form_address("lever", url))


class WholeRunTests(TempHome):
    """The complete run, with a pretend Lever site on this computer that records everything it receives."""

    def test_opens_fills_reports_and_sends_nothing(self):
        received = []

        class Site(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(FORM.encode())

            def do_POST(self):
                received.append(self.path)

            def log_message(self, *args):
                pass

        site = HTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        self.addCleanup(site.server_close)
        self.addCleanup(site.shutdown)
        with db.session() as s:
            source = db.Source(kind="lever", token="acme", name="Acme", mode="prepare")
            s.add(source)
            s.flush()
            source_id = source.id
        job_id, _ = job_store.save("Data Scientist", "Acme", "text", "Chennai", [("Acme", "https://jobs.lever.co/acme/1")],
                                   kind="lever", external_id="1", source_id=source_id)
        (paths.OUTPUT_DIR / "r.docx").write_bytes(b"x")
        answers = [{**item, "required": False, "choices": [], "source": ""} for item in ANSWERS]
        number = applications.prepare(job_id, answers, "r.docx", {"problems": []})

        def run():
            address = f"http://127.0.0.1:{site.server_port}/apply"
            with patch.object(boards_rules, "form_address", return_value=address), \
                    patch.dict(boards_rules.HOSTS, lever=("127.0.0.1",)):
                return filler.fill(number, lambda text: None, headless=True, keep_open=1)

        with self.assertRaisesRegex(ValueError, "not approved"):
            run()
        with db.session() as s:
            stamp = applications.fingerprint(s.get(db.Application, number))
        applications.approve(number, stamp)
        with self.assertRaisesRegex(ValueError, "turned off"):
            run()
        with db.session() as s:
            s.get(db.Source, source_id).mode = "manual"
        db.set_setting("apply_mode", db.SEMI)
        with self.assertRaisesRegex(ValueError, "by hand"):
            run()
        with db.session() as s:
            s.get(db.Source, source_id).mode = "prepare"
        self.assertIn("say whether you sent it", run())
        with db.session() as s:
            application = s.get(db.Application, number)
            self.assertIn("Expected salary", application.events[-1].text)
            self.assertEqual(application.status, db.APPROVED)  # filling in is not applying
        self.assertEqual(received, [])
