"""Cover letters, PDF designs, interview questions, employers' replies and the browser extension.

The mailbox, the AI model and the job forms are pretend ones on this computer. Nothing is sent anywhere.
"""
import imaplib
import json
import shutil
import threading
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from unittest.mock import patch

import pdfplumber
import uvicorn
from docx import Document
from playwright.sync_api import Error as BrowserError
from playwright.sync_api import sync_playwright
from starlette.testclient import TestClient

import worker
from agents import filler, form_answers, letter
from services import applications, boards_rules, db, designs, extension, interview, job_store, keys, mail, paths, profile
from tests.base import TempHome
from tests.test_resume_workflow import JD, sample_resume
from tests.test_version2 import Server

DETAILS = {"full_name": "Sample Person", "email": "sample@example.com", "phone": "90000 00000", "years_experience": "4"}


class Home(TempHome):
    def setUp(self):
        super().setUp()
        sample_resume(paths.RESUME_DIR / "master_resume.docx")
        profile.save(DETAILS)

    def application(self, company="Acme", title="Data Scientist", link="https://jobs.lever.co/acme/1", kind="lever"):
        job_id, _ = job_store.save(title, company, JD * 3, "Chennai", [(company, link)], kind=kind, external_id=link)
        sample_resume(paths.OUTPUT_DIR / f"{company}.docx")
        answers = [{"question": "Full name", "answer": "Sample Person", "field": "full_name"},
                   {"question": "Email", "answer": "sample@example.com", "field": "email"},
                   {"question": "Are you fluent in Tamil?", "answer": "Yes", "field": ""},
                   {"question": "Cover note", "answer": "Dear hiring team,\n\nI built models.", "field": ""}]
        answers = [{**item, "required": False, "choices": [], "source": "profile"} for item in answers]
        return applications.prepare(job_id, answers, f"{company}.docx", {"problems": []})

    def read(self, number):
        with db.session() as s:
            application = s.get(db.Application, number)
            list(application.events)
            return application

    def approve(self, number):
        applications.approve(number, applications.fingerprint(self.read(number)))


class LetterTests(Home):
    JOB = {"title": "Data Scientist", "company": "Acme", "description": JD}
    LINE = "Built churn models in Python that reached 87% accuracy."

    def test_a_sentence_may_not_say_more_than_its_line(self):
        check = lambda text: letter.problems_with(self.LINE, text, profile.resume_text(), JD)
        self.assertEqual(check("I built churn models in Python that reached 87% accuracy."), [])
        self.assertEqual(check("In Python, I built churn models."), [])
        for text in ("I built churn models in Python and Docker.", "I built churn models that reached 95% accuracy.",
                     "I led a team that built churn models in Python.", "Built churn models in Python.",
                     "I built churn models in Python at Acme."):
            self.assertTrue(check(text), text)

    def test_unsupported_sentences_are_replaced_by_the_users_own_lines(self):
        bad = {"sentences": [{"line": 1, "text": "I deployed Docker for 50 clients."}, {"line": 99, "text": "I am great."}]}
        with patch.object(letter, "ask_json", return_value=bad):
            text = letter.write(self.JOB)
        self.assertNotIn("Docker", text)
        self.assertIn("I built churn models in Python that reached 87% accuracy.", text)
        self.assertIn("Data Scientist role at Acme", text)
        self.assertTrue(text.endswith("Sample Person"))

    def test_a_new_letter_cancels_the_approval_and_keeps_the_answers(self):
        number = self.application()
        self.approve(number)
        with patch.object(letter, "ask_json", side_effect=ValueError("no")):
            worker.run_letter(1, {"application_id": number}, lambda text: None)
        application = self.read(number)
        self.assertEqual(application.status, db.DRAFT)
        self.assertEqual(application.answers[0]["answer"], "Sample Person")
        self.assertIn("I am applying", applications.letter_of(application))


class DesignTests(Home):
    def test_every_design_keeps_every_word(self):
        source = paths.OUTPUT_DIR / "r.docx"
        sample_resume(source)
        for design in designs.DESIGNS:
            made = designs.resume_pdf(source, design)
            with pdfplumber.open(made) as pdf:
                text = " ".join("\n".join(page.extract_text() for page in pdf.pages).split())
            self.assertIn("reached 87% accuracy", text)
            self.assertIn("sample@example.com", text)
        with patch.object(designs, "resume_html", return_value="<p>Only this</p>"):
            document = Document(source)
            document.add_paragraph("Another line")
            document.save(paths.OUTPUT_DIR / "other.docx")
            with self.assertRaisesRegex(ValueError, "did not reach"):
                designs.resume_pdf(paths.OUTPUT_DIR / "other.docx", "modern")
        self.assertFalse(list(paths.OUTPUT_DIR.glob("other*.pdf")))

    def test_the_design_is_part_of_the_approval(self):
        number = self.application()
        self.approve(number)
        applications.set_design(number, "modern")
        self.assertEqual(self.read(number).status, db.DRAFT)
        self.approve(number)
        resume, written = applications.files_to_send(self.read(number))
        self.assertEqual((resume[0], written[0]), ("Sample_Person_Resume.pdf", "Sample_Person_Cover_letter.pdf"))
        self.assertTrue(resume[1].startswith(b"%PDF") and written[1].startswith(b"%PDF"))
        with self.assertRaises(ValueError):
            applications.set_design(number, "../x")

    def test_word_stays_the_default(self):
        resume, written = applications.files_to_send(self.read(self.application()))
        self.assertEqual(resume, ("Sample_Person_Resume.docx", (paths.OUTPUT_DIR / "Acme.docx").read_bytes()))
        self.assertTrue(written[1].startswith(b"PK"))


class InterviewTests(Home):
    FOUND = {"questions": [
        {"kind": "technical", "question": "How do you check a churn model in Python?", "line": 1,
         "points": ["Explain how you measured 87% accuracy as shown in line 1", "Mention your Kubernetes work", "Say you saved 500 hours"]},
        {"kind": "technical", "question": "How do you check a churn model in Python?", "line": 1, "points": []},
        {"kind": "experience", "question": "Which report are you proud of?", "line": 0, "points": ["Pick one"]},
        {"kind": "technical", "question": "How do you tune Kafka streams?", "line": 0, "points": []},
        {"kind": "experience", "question": "How do you explain results to others?", "line": 77, "points": ["Be brief"]}]}

    def test_questions_use_only_the_users_own_facts(self):
        number = self.application()
        job_id = self.read(number).job_id
        with patch.object(interview, "ask_json", return_value=self.FOUND):
            interview.make(job_id)
            interview.save_note(job_id, "Tell me about yourself.", "I am a data scientist.")
            interview.make(job_id)
        prep = interview.get(job_id)
        rows = {item["question"]: item for item in prep.questions}
        first = rows["How do you check a churn model in Python?"]
        self.assertIn("87%", first["example"])
        self.assertEqual(first["points"], ["Explain how you measured 87% accuracy"])
        self.assertNotIn("How do you tune Kafka streams?", rows)
        self.assertEqual(rows["How do you explain results to others?"]["example"], "")
        self.assertIn("How much have you worked with Docker?", rows)
        self.assertEqual(prep.notes["Tell me about yourself."], "I am a data scientist.")

    def test_it_starts_when_an_interview_is_recorded(self):
        db.set_setting("ai_provider", "ollama")
        number = self.application()
        applications.set_status(number, db.APPLIED, elsewhere=True)
        applications.set_status(number, db.INTERVIEW)
        with db.session() as s:
            self.assertEqual([task.kind for task in s.query(db.Task)], ["interview"])


def message(sender, subject, body, number, days_ago=0):
    mail_item = EmailMessage()
    mail_item["From"], mail_item["To"], mail_item["Subject"] = sender, "me@gmail.com", subject
    mail_item["Message-ID"] = f"<{number}@example>"
    mail_item["Date"] = (datetime.now() - timedelta(days=days_ago)).astimezone()
    mail_item.set_content(body)
    return mail_item.as_bytes()


class Mailbox:
    """A pretend IMAP server that refuses everything except reading."""
    mails, calls = [], []

    def __init__(self, server, port, timeout=0):
        self.calls.append(("server", server))

    def login(self, address, password):
        if password != "abcdefghijklmnop":
            raise imaplib.IMAP4.error(f"bad {address} {password}")

    def select(self, folder, readonly=False):
        self.calls.append(("readonly", readonly))
        return "OK", [b"1"]

    def uid(self, command, *args):
        self.calls.append((command, *args))
        if command == "SEARCH":
            return "OK", [b" ".join(str(n).encode() for n in range(1, len(self.mails) + 1))]
        assert command == "FETCH" and "PEEK" in args[1]
        rows = []
        for number in args[0].split(","):
            data = self.mails[int(number) - 1]
            rows += [(f"{number} (UID {number} BODY[] {{1}}".encode(), data.split(b"\n\n")[0] if "HEADER" in args[1] else data), b")"]
        return "OK", rows

    def logout(self):
        pass


class MailTests(Home):
    def setUp(self):
        super().setUp()
        Mailbox.mails, Mailbox.calls = [], []
        patcher = patch.object(imaplib, "IMAP4_SSL", Mailbox)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_sorting(self):
        for kind, body in (
                ("rejected", "Thank you for applying. Unfortunately, we will not be moving forward with your application."),
                ("rejected", "Thank you for your interest. We have decided to pursue other candidates whose skills fit better."),
                ("rejected", "We regret to inform you that you were not selected."),
                ("interview", "We would like to schedule a 30 minute call with you. What is your availability?"),
                ("interview", "Please complete the online assessment within 5 days."),
                ("offer", "We are delighted to offer you the position of Data Scientist."),
                ("received", "Thank you for applying. If your profile fits, we will schedule an interview with you."),
                ("received", "We have received your application. Unfortunately, we cannot reply to everyone."),
                ("other", "Our office moves to a new address next month.")):
            self.assertEqual(mail.sort_email("Your application", body), kind, body)
        quoted = "Thanks for the update, see you then.\n\nOn Mon, 1 Dec 2026 at 10:00, Asha wrote:\n> We regret to inform you"
        self.assertEqual(mail.sort_email("Hello", quoted), "other")

    def test_connecting(self):
        with self.assertRaisesRegex(ValueError, "16 letters"):
            mail.connect("me@gmail.com", "my real password")
        with self.assertRaises(mail.MailProblem) as caught:
            mail.connect("me@gmail.com", "aaaabbbbccccdddd")
        self.assertNotIn("aaaa", str(caught.exception))
        self.assertFalse(mail.connected())
        mail.connect("me@gmail.com", "abcd efgh ijkl mnop")
        self.assertTrue(mail.connected())
        self.assertEqual(keys.get(keys.MAIL), "abcdefghijklmnop")
        self.assertNotIn(b"abcdefghijklmnop", db.database_file().read_bytes())
        mail.disconnect()
        self.assertFalse(mail.connected())

    def test_only_matching_emails_are_kept_and_the_user_decides(self):
        number = self.application("Acme Analytics Pvt Ltd")
        other = self.application("Globex", link="https://jobs.lever.co/globex/1")
        applications.set_status(number, db.APPLIED, elsewhere=True, applied_on=date.today() - timedelta(days=5))
        self.approve(other)
        Mailbox.mails = [
            message("Acme Analytics Hiring <no-reply@hire.lever.co>", "Interview invitation", "We would like to schedule a call.", 1),
            message("Shop <news@shop.example>", "Big sale", "Interview our new shoes", 2),
            message("Globex <jobs@globex.com>", "Thank you", "We have received your application.", 3),
            message("Globex Store <deals@globex.com>", "50% off lamps", "Buy now", 4),
            message("Me <me@gmail.com>", "Acme Analytics application", "note to self", 5)]
        mail.connect("me@gmail.com", "abcdefghijklmnop")
        self.assertEqual(mail.check(), "2 new replies found")
        self.assertEqual(mail.check(), "No new replies")
        self.assertTrue(all(call[1] for call in Mailbox.calls if call[0] == "readonly"))
        self.assertLessEqual({call[0] for call in Mailbox.calls}, {"server", "readonly", "SEARCH", "FETCH"})
        self.assertEqual(self.read(number).status, db.APPLIED)  # nothing moves by itself
        found = {item.application_id: item for item in mail.new_replies()}
        self.assertEqual(mail.suggestion(found[number]), db.INTERVIEW)
        mail.accept(found[number].id)
        self.assertEqual(self.read(number).status, db.INTERVIEW)
        mail.accept(found[other].id)
        self.assertEqual(self.read(other).status, db.APPLIED)
        self.assertEqual(mail.new_replies(), [])

    def test_schedule(self):
        db.set_setting("last_backup", date.today().isoformat())
        worker.schedule()
        mail.connect("me@gmail.com", "abcdefghijklmnop")
        worker.schedule()
        worker.schedule()
        with db.session() as s:
            self.assertEqual([task.kind for task in s.query(db.Task)], ["mail"])


FORM = """<!doctype html><title>Data Scientist</title><main><h1>Data Scientist</h1><form onsubmit="document.title='SENT';return false">
<label for="n">Full name *</label><input id="n" required><label for="e">Email *</label><input id="e" type="email" required>
<label for="r">Resume *</label><input id="r" type="file" name="resume"><label for="c">Cover letter</label><input id="c" type="file" name="cover">
<div data-automation-id="formField-lang"><label for="t">Are you fluent in Tamil? *</label>
<button type="button" id="t" aria-haspopup="listbox" onclick="setTimeout(()=>document.getElementById('o').hidden=false,200)">Select One</button></div>
<ul id="o" role="listbox" hidden><li role="option" onclick="t.textContent='No'">No</li><li role="option" onclick="t.textContent='Yes'">Yes</li></ul>
<label for="q">Which shift suits you? *</label><input id="q" required>
<label><input type="checkbox" name="agree" required> I agree to the privacy policy *</label>
<button>Submit application</button></form></main>"""


class ExtensionTests(Home):
    def test_rules_for_each_site(self):
        for url in ("https://www.linkedin.com/jobs/1", "https://in.indeed.com/x", "https://www.naukri.com/a", "https://indeed.co.uk/a",
                    "https://my.greenhouse.io/x"):
            self.assertTrue(boards_rules.keep_out(url), url)
        for url in ("https://acme.wd3.myworkdayjobs.com/a", "https://job-boards.greenhouse.io/acme/jobs/1", "https://notlinkedin.com/a"):
            self.assertFalse(boards_rules.keep_out(url), url)
        self.assertEqual(boards_rules.form_address("greenhouse", "https://job-boards.greenhouse.io/a/jobs/1"),
                         "https://job-boards.greenhouse.io/a/jobs/1")
        number = self.application(link="https://job-boards.greenhouse.io/acme/jobs/1", kind="greenhouse")
        job = self.read(number).job
        self.assertIsNotNone(boards_rules.form_link(job))
        self.assertIsNone(boards_rules.form_link(job, boards_rules.AUTO))  # never sent by itself

    def test_requests_need_the_code_and_an_approval(self):
        import app
        client = TestClient(app.app._build_starlette_app(), base_url="http://localhost", follow_redirects=False)
        ask = lambda action, code="", data=None, **headers: client.post(f"/extension/{action}", json=data or {},
                                                                       headers={"x-autoapply-code": code, **headers})
        number = self.application()
        self.assertEqual(ask("status").status_code, 401)
        old, code = extension.new_code(), extension.new_code()
        self.assertEqual(ask("status", old).status_code, 401)
        self.assertEqual(ask("status", code, origin="https://evil.example").status_code, 403)
        self.assertEqual(ask("status", code, host="evil.example").status_code, 421)
        for path in ("/extension/status", "/extension/x", "/extension/_stcore/host-config"):
            self.assertEqual(client.get(path).status_code, 401, path)
        self.assertEqual(ask("status", code, {"url": "https://jobs.lever.co/acme/1/apply"}).json()["match"], number)
        field = {"index": 0, "tag": "input", "type": "text", "label": "Email", "name": "e", "visible": True}
        self.assertIn("not approved", ask("answers", code, {"application": number, "fields": [field]}).json()["error"])
        self.approve(number)
        found = ask("answers", code, {"application": number, "fields": [field]}).json()
        self.assertEqual(found["actions"], [{"index": 0, "label": "Email", "act": "text", "value": "sample@example.com"}])
        blocked = ask("answers", code, {"application": number, "fields": [field], "url": "https://www.linkedin.com/x"}).json()
        self.assertIn("restricts", blocked["error"])
        extension.disconnect()
        self.assertEqual(ask("status", code).status_code, 401)

    def test_private_details_never_leave_the_profile(self):
        profile.save({**DETAILS, "minimum_salary": "999", "expected_salary": "12"})
        fields = [{"index": i, "tag": "input", "type": "text", "label": label, "visible": True}
                  for i, label in enumerate(("Minimum salary you would accept", "Expected salary"))]
        found = extension.answers({"application": 0, "fields": fields})
        self.assertEqual([item["value"] for item in found["actions"]], ["12"])

    def test_the_extension_in_a_real_browser(self):
        import app
        number = self.application()
        self.approve(number)
        code = extension.new_code()
        site = Server(self, lambda method, path, body: (200, "text/html", FORM if path == "/apply" else "<h1>Application received</h1>"))
        website = uvicorn.Server(uvicorn.Config(app.app._build_starlette_app(), host="127.0.0.1", port=0, log_level="error"))
        threading.Thread(target=website.run, daemon=True).start()
        self.addCleanup(lambda: setattr(website, "should_exit", True))
        while not website.started:
            pass
        port = website.servers[0].sockets[0].getsockname()[1]
        # A press on the real icon opens the page to the extension. A test cannot press it, so this copy may open the form's site.
        copy = self.root / "extension"
        shutil.copytree(paths.CODE / "extension", copy)
        manifest = json.loads((copy / "manifest.json").read_text())
        manifest["host_permissions"].append("http://127.0.0.1/*")
        (copy / "manifest.json").write_text(json.dumps(manifest))
        with sync_playwright() as tool:
            try:
                context = tool.chromium.launch_persistent_context(
                    str(self.root / "browser"), channel="msedge", headless=False,
                    args=["--headless=new", f"--load-extension={copy}", f"--disable-extensions-except={copy}",
                          "--disable-features=DisableLoadExtensionCommandLineSwitch"])
            except BrowserError:
                self.skipTest("Microsoft Edge is not installed")
            form = context.new_page()
            form.goto(site.address + "/apply")
            page = context.new_page()
            page.goto("edge://extensions")
            page.wait_for_timeout(1500)
            own = page.evaluate("() => new Promise(done => chrome.developerPrivate.getExtensionsInfo({}, all => "
                                "done(all.filter(e => e.name.startsWith('AutoApply')).map(e => e.id)[0])))")
            if not own:
                context.close()
                self.skipTest("This browser does not load extensions from a test")
            page.add_init_script("if (window.chrome && chrome.tabs) { const real = chrome.tabs.query.bind(chrome.tabs); "
                                 "chrome.tabs.query = async () => (await real({})).filter(t => (t.url || '').includes('/apply')); }")
            page.goto(f"chrome-extension://{own}/popup.html")
            page.fill("#code", code)
            page.fill("#address", f"http://localhost:{port}")
            page.click("#connect button")
            page.wait_for_selector("#work:not([hidden])")
            page.select_option("#application", str(number))
            page.click("#fill")
            page.get_by_text("Filled in ").wait_for(timeout=30000)
            result = page.inner_text("#result")
            values = form.evaluate("[n.value, e.value, r.files[0].name, r.files[0].size, c.files[0].name, t.textContent, q.value, document.title]")
            form.wait_for_timeout(1500)
            self.assertEqual(self.read(number).status, db.APPROVED)  # the form is still open
            form.goto(site.address + "/done")
            for _ in range(20):
                form.wait_for_timeout(500)
                if self.read(number).status == db.APPLIED:
                    break
            context.close()
        size = (paths.OUTPUT_DIR / "Acme.docx").stat().st_size
        self.assertEqual(values, ["Sample Person", "sample@example.com", "Sample_Person_Resume.docx", size,
                                  "Sample_Person_Cover_letter.docx", "Yes", "", "Data Scientist"])
        self.assertIn("Which shift suits you?", result)
        self.assertIn("I agree to the privacy policy", result)  # agreeing stays with the user
        self.assertEqual(self.read(number).status, db.APPLIED)
        self.assertIn("Application received", self.read(number).proof)
        self.assertEqual(site.received, [])


class GreenhouseTests(Home):
    def test_a_list_without_the_answer_is_reported(self):
        with sync_playwright() as tool:
            browser = filler.open_browser(tool, headless=True)
            page = browser.new_page()
            page.set_content(FORM.replace(">Yes<", ">Fluent<"))
            answers = self.read(self.application()).answers
            done, left = filler.fill_page(page, answers, ("Resume.docx", b"x"), ("Letter.docx", b"y"))
            browser.close()
        self.assertIn("Are you fluent in Tamil?", [label for label, _ in left])
        self.assertNotIn("Are you fluent in Tamil?", done)
        self.assertIn("Letter", done)

    def test_auto_leaves_greenhouse_to_the_user(self):
        number = self.application(link="https://job-boards.greenhouse.io/acme/jobs/1", kind="greenhouse")
        self.approve(number)
        db.set_setting("apply_mode", db.AUTO)
        with self.assertRaisesRegex(ValueError, "does not lead"):
            filler.fill(number, lambda text: None, submit=True, headless=True)
