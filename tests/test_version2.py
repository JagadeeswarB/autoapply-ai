"""Job IDs, upgrade, AI choice, spam check, learning, Naukri, questions, apply modes and MCP.

No real site, key, model or data is used. Forms and AI companies are pretend servers on this computer.
"""
import asyncio
import json
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from sqlalchemy import select

import worker
from agents import filler, finder, naukri, preparer
from services import (applications, autopilot, boards_rules, db, job_store, keys, learning, llm, paths, profile, questions,
                      setup, spam)
from services.matching import in_country, is_relevant, title_points
from tests.base import TempHome
from tests.test_resume_workflow import JD, sample_resume


class Server:
    """A small web server that records what it receives."""

    def __init__(self, case, answer):
        received = self.received = []

        class Handler(BaseHTTPRequestHandler):
            def reply(self, body=""):
                status, kind, text = answer(self.command, self.path, body)
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.end_headers()
                self.wfile.write(text.encode())

            def do_GET(self):
                self.reply()

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "replace")
                received.append((self.path, body, dict(self.headers)))
                self.reply(body)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        case.addCleanup(server.server_close)
        case.addCleanup(server.shutdown)
        self.address = f"http://127.0.0.1:{server.server_port}"


class UpgradeTests(TempHome):
    def test_an_old_database_keeps_its_data_and_gets_job_ids(self):
        for number in range(3):
            job_store.save(f"Role {number}", "Acme")
        db.close()
        with closing(sqlite3.connect(db.database_file())) as old:
            old.execute("DROP INDEX jobs_number")
            for table, name, _ in db.NEW_COLUMNS:
                old.execute(f"ALTER TABLE {table} DROP COLUMN {name}")
            old.commit()
        with db.session() as s:
            jobs = list(s.scalars(select(db.Job).order_by(db.Job.number)))
        self.assertEqual([(job.code, job.title) for job in jobs],
                         [("AA-0001", "Role 0"), ("AA-0002", "Role 1"), ("AA-0003", "Role 2")])
        self.assertEqual(len(list(db.database_file().parent.glob("before_upgrade_*.db"))), 1)
        job_id, _ = job_store.save("Role 3", "Acme")
        with db.session() as s:
            self.assertEqual(s.get(db.Job, job_id).code, "AA-0004")

    def test_an_earlier_user_skips_the_setup_and_a_new_one_does_not(self):
        self.assertFalse(setup.is_done())
        db.set_setting("setup_checked", None)
        sample_resume(paths.RESUME_DIR / "master_resume.docx")
        job_id, _ = job_store.save("Role", "Acme")
        applications.prepare(job_id, [], "x.docx", {})
        self.assertTrue(setup.is_done())
        self.assertEqual((llm.provider(), db.get_setting("apply_mode")), ("ollama", db.MANUAL))


class ModelTests(TempHome):
    schema = {"type": "object", "required": ["lines"], "properties": {
        "lines": {"type": "array", "minItems": 1, "maxItems": 2, "items": {"type": "string"}}}}

    def test_nothing_runs_without_a_model(self):
        with self.assertRaisesRegex(llm.NotReady, "Choose an AI model"):
            llm.ask_json("a", "b", self.schema)
        llm.choose("claude")
        with self.assertRaisesRegex(llm.NotReady, "Add your Claude key"):
            llm.ask_json("a", "b", self.schema)

    def test_claude(self):
        server = Server(self, lambda *_: (200, "application/json", json.dumps({
            "id": "m", "type": "message", "role": "assistant", "model": "x", "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1}, "content": [{"type": "text", "text": '{"lines": ["ok"]}'}]})))
        keys.save(keys.CLAUDE, "test-key")
        llm.choose("claude")
        with patch.dict("os.environ", ANTHROPIC_BASE_URL=server.address):
            self.assertEqual(llm.ask_json("sys", "user", self.schema), {"lines": ["ok"]})
        path, body, headers = server.received[0]
        sent = json.loads(body)
        self.assertEqual((path, sent["model"]), ("/v1/messages", "claude-opus-5-6"))
        self.assertNotIn("temperature", sent)
        self.assertEqual(sent["output_config"]["format"]["schema"], {
            "type": "object", "required": ["lines"], "additionalProperties": False,
            "properties": {"lines": {"type": "array", "items": {"type": "string"}}}})

    def test_chatgpt(self):
        server = Server(self, lambda *_: (200, "application/json", json.dumps({
            "id": "r", "object": "response", "status": "completed", "model": "x", "output": [{
                "type": "message", "id": "m", "role": "assistant", "status": "completed", "content": [
                    {"type": "output_text", "text": '{"lines": ["ok"]}', "annotations": []}]}]})))
        keys.save(keys.OPENAI, "test-key")
        llm.choose("openai", "some-model")
        with patch.dict("os.environ", OPENAI_BASE_URL=f"{server.address}/v1"):
            self.assertEqual(llm.ask_json("sys", "user", self.schema), {"lines": ["ok"]})
        path, body, _ = server.received[0]
        sent = json.loads(body)
        self.assertEqual((path, sent["model"], sent["store"], sent["text"]["format"]["strict"]),
                         ("/v1/responses", "some-model", False, True))

    def test_a_refused_key_gives_a_short_reason_without_the_key(self):
        for name, variable, path in (("claude", "ANTHROPIC_BASE_URL", ""), ("openai", "OPENAI_BASE_URL", "/v1")):
            server = Server(self, lambda *_: (401, "application/json", '{"error": {"message": "bad key SECRETKEY"}}'))
            keys.save(llm.PROVIDERS[name]["key"], "SECRETKEY")
            with patch.dict("os.environ", {variable: server.address + path}), self.assertRaises(llm.NotReady) as caught:
                llm.test(name, "some-model")
            self.assertIn("did not accept this key", str(caught.exception))
            self.assertNotIn("SECRETKEY", str(caught.exception))

    def test_keys_stay_in_the_env_file(self):
        keys.save(keys.CLAUDE, "abcdefghijklmnop1234")
        self.assertIn("abcdefghijklmnop1234", (paths.ROOT / ".env").read_text())
        self.assertEqual(keys.hint(keys.CLAUDE), "ends in 1234")
        llm.choose("claude")
        db.close()
        self.assertNotIn(b"abcdefghijklmnop1234", db.database_file().read_bytes())
        for bad in ("two words", "line\nbreak"):
            with self.assertRaises(ValueError):
                keys.save(keys.CLAUDE, bad)
        keys.save(keys.CLAUDE, "")
        self.assertEqual(keys.get(keys.CLAUDE), "")


class SpamTests(TempHome):
    def level(self, text, company="Acme", **more):
        return spam.check("Data Entry", company, text, **more)[0]

    def test_scams(self):
        for text in ("Pay a refundable security deposit of Rs 2000 to get your laptop.",
                     "Registration fee is Rs 500. Direct joining.",
                     "Share your bank account details and OTP to start.",
                     "No interview. Contact HR on WhatsApp +91 90000 00000."):
            self.assertEqual(self.level(text), "scam", text)

    def test_things_to_check(self):
        self.assertEqual(self.level("Send your CV on WhatsApp number 90000 00000."), "check")
        self.assertEqual(self.level("Earn 5000 per day from home"), "check")

    def test_honest_posts(self):
        for text in (JD, "Beware of fraud. Acme never asks for a registration fee or bank details.",
                     "We do not charge any application fee at any stage.", "Build WhatsApp chat features used by millions.",
                     "Design payment products such as card details storage and fee reports."):
            self.assertEqual(self.level(text), "ok", text)

    def test_a_scam_is_never_prepared_by_itself_until_the_user_trusts_it(self):
        job_id, _ = job_store.save("Data Scientist", "Acme", JD * 3 + " Registration fee is Rs 500.", "Chennai",
                                   [("x", "https://a.example/1")])
        db.set_setting("auto_prepare_min_score", 0)
        self.assertEqual(worker.queue_best_jobs(), 0)
        with db.session() as s:
            s.get(db.Job, job_id).spam_cleared = True
        self.assertEqual(worker.queue_best_jobs(), 1)


class MatchTests(TempHome):
    def test_roles_and_countries_other_than_data_science_in_india(self):
        self.assertEqual(title_points("Senior Accountant", ["Accountant"]), 100)
        self.assertLess(title_points("Data Scientist", ["Accountant"]), 50)
        self.assertEqual(title_points("Sales Manager", ["Sales Manager"]), 100)
        self.assertTrue(is_relevant("Accountant", "Austin, TX, United States", ["Accountant"], "Austin, Texas, United States"))
        self.assertFalse(is_relevant("Accountant", "Chennai, India", ["Accountant"], "Austin, Texas, United States"))
        self.assertTrue(in_country("London, UK", "London, England, United Kingdom"))
        self.assertFalse(in_country("Kyiv, Ukraine", "United Kingdom"))

    def test_daily_number(self):
        db.set_setting("auto_prepare_min_score", 0)
        for number in range(5):
            job_store.save(f"Data Scientist {number}", "Acme", JD * 3, "Chennai", [("x", f"https://a.example/{number}")])
        self.assertEqual(worker.queue_best_jobs(), 3)

    def test_learning(self):
        sample_resume(paths.RESUME_DIR / "master_resume.docx")
        db.set_setting("auto_prepare_min_score", 0)
        for number in range(2):
            job_store.save(f"Data Scientist {number}", "Acme", JD, "Chennai")
        found = {skill: count for skill, count, _ in learning.suggestions()}
        self.assertEqual((found["Docker"], found["PyTorch"]), (2, 2))
        self.assertNotIn("Python", found)
        learning.start("Docker")
        self.assertNotIn("Docker", [skill for skill, _, _ in learning.suggestions()])
        with patch.object(learning, "ask_json", return_value={"steps": [{"title": "Basics", "practice": "Run a container"}]}):
            learning.make_plan("Docker")
        self.assertEqual(learning.chosen()[0].plan[0]["title"], "Basics")


class NaukriTests(TempHome):
    result = {"title": "Data Scientist - Chennai - Acme Technology - 2 to 5 ...", "date": "4 days ago", "snippet": "We need Python.",
              "link": "https://www.naukri.com/job-listings-data-scientist-acme-technology-chennai-2-to-5-years-221226029349?src=x"}

    def test_reads_a_search_result(self):
        job = naukri.parse(self.result)
        self.assertEqual((job["title"], job["company"], job["location"], job["external_id"]),
                         ("Data Scientist", "Acme Technology", "Chennai", "221226029349"))
        self.assertIn("2 to 5 years of experience", job["description"])
        short = naukri.parse({"title": "Lead Data Scientist - Hyderabad,Chennai", "link": "https://www.naukri.com/job-listings-"
                              "lead-data-scientist-people-hire-consulting-hyderabad-chennai-10-to-20-years-221226011812"})
        self.assertEqual((short["title"], short["company"]), ("Lead Data Scientist", "People Hire Consulting"))
        for link in ("https://www.naukri.com/data-scientist-jobs", "https://evil.example/job-listings-a-221226029349"):
            self.assertIsNone(naukri.parse({"title": "x", "link": link}))

    def test_uses_one_search_and_never_opens_naukri(self):
        keys.save(keys.SERPAPI, "test-key")
        with patch.object(naukri, "web_search", return_value=[self.result]) as search, \
                patch("requests.get", side_effect=AssertionError):
            text = finder.search_naukri(lambda _: None, [], lambda _: None)
        self.assertEqual((search.call_count, finder.searches_used()), (1, 1))
        self.assertIn("1 new", text)
        with db.session() as s:
            job = s.scalar(select(db.Job))
        job_store.add_description(job.id, JD * 3)
        with db.session() as s:
            self.assertGreater(len(s.get(db.Job, job.id).description), 200)

    def test_pasted_page(self):
        page = "Jobs\nML Engineer\nAcme Labs\nPune\n" + JD * 3
        with patch.object(finder, "ask_json", return_value={"title": "ML Engineer", "company": "Acme Labs", "location": "Mars"}):
            job_id, _ = finder.add_page_text(page, "https://www.naukri.com/job-listings-1")
        with db.session() as s:
            job = s.get(db.Job, job_id)
        self.assertEqual((job.company, job.location, job.links[0].label), ("Acme Labs", "", "Naukri"))


class QuestionTests(TempHome):
    def test_asked_once_then_reused(self):
        self.assertEqual(preparer._item("Do you know Kannada?", True, ["Yes", "No"], {})["answer"], "")
        questions.note("Do you know Kannada?", ["Yes", "No"])
        self.assertEqual(len(questions.unanswered()), 1)
        questions.save("Do you know Kannada?", "No")
        self.assertEqual(preparer._item("Do you know Kannada", True, ["Yes", "No"], {})["answer"], "No")
        self.assertEqual(preparer._item("Do you know Kannada?", True, ["Fluent", "None"], {})["answer"], "")

    def test_company_questions_and_consent_are_never_saved(self):
        for question in ("Why do you want to work here?", "I agree to the privacy policy", "Have you worked for Acme before?",
                         "I certify that this is true"):
            questions.save(question, "Yes")
            self.assertEqual(questions.find(question), "", question)
        self.assertEqual(questions.everything(), [])


FORM = """<form method="post" action="/send" enctype="multipart/form-data">
<div class="application-question"><div class="application-label">Resume/CV *</div><input type="file" name="resume"></div>
<div class="application-question"><div class="application-label">Full name *</div><input name="name" required></div>
<div class="application-question"><div class="application-label">Email *</div><input name="email" required></div>[extra]
<button>Submit application</button></form>"""
VISA = """<fieldset><legend>Do you need a visa? *</legend><label><input type="radio" name="v" value="1" required>Yes</label>
<label><input type="radio" name="v" value="2">No</label></fieldset>"""
CONSENT = """<label><input type="checkbox" name="c" required>I agree to the privacy policy *</label>"""


class AutoApplyTests(TempHome):
    def setUp(self):
        super().setUp()
        self.extra, self.after = "", "Thank you for applying!"
        self.site = Server(self, lambda method, path, body: (
            200, "text/html", self.after if method == "POST" else FORM.replace("[extra]", self.extra)))
        for patcher in (patch.object(boards_rules, "form_address", return_value=f"{self.site.address}/apply"),
                        patch.dict(boards_rules.HOSTS, lever=("127.0.0.1",)), patch.object(filler, "CONFIRM_SECONDS", 3)):
            patcher.start()
            self.addCleanup(patcher.stop)
        autopilot.turn_on()
        self.number = self.application()

    def application(self, name="1", score=90):
        job_id, _ = job_store.save(f"Data Scientist {name}", "Acme", "text", "Chennai",
                                   [("Acme", f"https://jobs.lever.co/acme/{name}")], kind="lever", external_id=name)
        (paths.OUTPUT_DIR / "r.docx").write_bytes(b"x")
        with db.session() as s:
            s.get(db.Job, job_id).score = score
        return applications.prepare(job_id, [
            {"question": "Full name", "answer": "Sample Person", "field": "full_name", "required": True, "choices": [], "source": ""},
            {"question": "Email", "answer": "a@b.c", "field": "email", "required": True, "choices": [], "source": ""}],
            "r.docx", {"problems": []})

    def read(self, number=None):
        with db.session() as s:
            return s.get(db.Application, number or self.number)

    def later(self):
        return datetime.now() + timedelta(minutes=autopilot.WAIT_MINUTES + 1)

    def run_worker(self):
        real = filler.fill
        with patch.object(filler, "fill", lambda *args, **more: real(*args, **more, headless=True)):
            while worker.run_next():
                pass

    def test_waits_then_sends_once_and_records_it(self):
        self.assertEqual(autopilot.sweep(), 0)  # the wait is not over
        self.assertEqual(autopilot.sweep(self.later()), 1)
        self.run_worker()
        self.assertEqual(len(self.site.received), 1)
        self.assertIn("Sample_Person_Resume.docx", self.site.received[0][1])
        done = self.read()
        self.assertEqual((done.status, done.submit_state, done.approved_by), (db.APPLIED, "sent", "auto"))
        self.assertTrue((paths.JOBS_DIR.parent / "proof" / "AA-0001.png").exists())
        self.assertEqual(autopilot.sweep(self.later()), 0)

    def test_no_confirmation_is_never_sent_again(self):
        self.after = "Something happened"
        autopilot.sweep(self.later())
        self.run_worker()
        self.assertEqual((self.read().status, self.read().submit_state), (db.APPROVED, "unknown"))
        self.assertEqual(autopilot.sweep(self.later()), 0)
        with self.assertRaisesRegex(ValueError, "Submit was pressed"):
            applications.save_answers(self.number, ["a", "b"])
        with self.assertRaisesRegex(ValueError, "already pressed"):
            filler.fill(self.number, lambda _: None, headless=True)
        self.assertEqual(len(self.site.received), 1)
        applications.settle_submit(self.number, True)
        self.assertEqual(self.read().status, db.APPLIED)

    def test_a_new_question_comes_to_the_user_and_then_it_is_sent(self):
        self.extra = VISA
        autopilot.sweep(self.later())
        self.run_worker()
        self.assertEqual(self.site.received, [])
        self.assertEqual([(q.question, q.choices) for q in questions.unanswered()], [("Do you need a visa?", ["Yes", "No"])])
        self.assertEqual(self.read().status, db.DRAFT)
        self.assertEqual(autopilot.sweep(self.later()), 0)
        questions.save("Do you need a visa?", "No")
        self.assertEqual(applications.use_saved_answer("Do you need a visa?"), 1)
        self.assertEqual(autopilot.sweep(self.later()), 1)
        self.run_worker()
        self.assertEqual(len(self.site.received), 1)
        self.assertRegex(self.site.received[0][1], r'name="v"\s+2')

    def test_consent_login_and_captcha_stay_with_the_user(self):
        for extra in (CONSENT, "<input type=password>",
                      "<iframe src='about:blank' title='captcha challenge' width=400 height=400></iframe>"):
            self.extra = extra
            number = self.application(str(len(extra)))
            autopilot.sweep(self.later())
            self.run_worker()
            self.assertTrue(self.read(number).hold, extra)
        self.assertEqual(self.site.received, [])

    def test_reasons_not_to_send(self):
        def reasons():
            with db.session() as s:
                return " ".join(autopilot.blockers(s, s.get(db.Application, self.number)))

        def job(**values):
            with db.session() as s:
                for name, value in values.items():
                    setattr(s.get(db.Application, self.number).job, name, value)

        self.assertEqual(reasons(), "")
        for change, back, words in (({"score": 40}, {"score": 90}, "match"), ({"closed": True}, {"closed": False}, "closed"),
                                    ({"spam_level": "check"}, {"spam_level": "ok"}, "spam")):
            job(**change)
            self.assertIn(words, reasons())
            job(**back)
        applications.set_hold(self.number, True)
        self.assertIn("set it aside", reasons())
        applications.set_hold(self.number, False)
        with patch.object(boards_rules, "form_address", return_value=None):
            self.assertIn("does not allow", reasons())
        db.set_setting("apply_mode", db.SEMI)
        self.assertEqual(reasons(), "Auto apply is off")
        self.assertEqual(autopilot.sweep(self.later()), 0)

    def test_daily_number_and_older_applications(self):
        db.set_setting("daily_jobs", 2)
        for name in "234":
            self.application(name)
        self.assertEqual(autopilot.sweep(self.later()), 2)
        self.assertEqual(autopilot.sweep(self.later()), 0)
        self.run_worker()
        self.assertEqual(autopilot.sweep(self.later()), 0)
        self.assertEqual(len(self.site.received), 2)
        db.set_setting("daily_jobs", 10)
        db.set_setting("auto_since", (datetime.now() + timedelta(seconds=1)).isoformat())
        self.assertEqual(autopilot.sweep(self.later()), 0)  # prepared before Auto apply was turned on

    def test_turning_auto_off_stops_what_is_waiting(self):
        autopilot.sweep(self.later())
        autopilot.set_mode(db.MANUAL)
        self.run_worker()
        self.assertEqual(self.site.received, [])

    def test_a_restart_while_sending_is_not_repeated(self):
        applications.approve(self.number, applications.fingerprint(self.read()))
        applications.start_submit(self.number)
        with self.assertRaises(ValueError):
            applications.start_submit(self.number)
        worker.recover()
        self.assertEqual(self.read().submit_state, "unknown")

    def test_only_the_user_can_turn_auto_on(self):
        with self.assertRaises(ValueError):
            autopilot.set_mode(db.AUTO)


class ProfileTests(TempHome):
    def test_a_new_master_never_overwrites_the_old_one(self):
        file = paths.OUTPUT_DIR / "a.docx"
        sample_resume(file)
        profile.save_master(file.read_bytes(), "My CV.docx")
        first = paths.get_master_file().read_bytes()
        profile.save_master(file.read_bytes(), "new.docx")
        kept = list(paths.RESUME_DIR.glob("earlier_resume_*.docx"))
        self.assertEqual([path.read_bytes() for path in kept], [first])
        for data, name in ((b"broken", "x.docx"), (b"x", "x.exe")):
            with self.assertRaises(ValueError):
                profile.save_master(data, name)
        self.assertTrue(paths.get_master_file().exists())

    def test_details_from_the_model_must_be_in_the_resume(self):
        sample_resume(paths.RESUME_DIR / "master_resume.docx")
        with patch.object(profile, "ask_json", return_value={"current_title": "Data Scientist", "current_company": "Invented Ltd",
                                                             "current_city": "", "years_experience": "4 years"}) as ask:
            self.assertEqual(profile.read_details(), {"current_title": "Data Scientist", "years_experience": "4"})
        self.assertNotIn("sample@example.com", ask.call_args.args[1])
        self.assertNotIn("90000", ask.call_args.args[1])


class McpTests(TempHome):
    def test_tools(self):
        from mcp_server import autoapply_mcp as server
        names = {tool.name for tool in asyncio.run(server.mcp.list_tools())}
        listed = {tool for agent in server.AGENTS for tool in agent.tools}
        self.assertEqual(names, listed | {"agent_status", "pause_agent", "resume_agent"})
        self.assertFalse([name for name in names if any(word in name for word in ("approve", "submit", "send", "mode"))])
        row = server.add_job("Data Scientist", "Acme", JD * 3, "https://a.example/1", "Chennai")
        self.assertEqual(row["job_id"], "AA-0001")
        self.assertEqual(server.list_jobs("acme")[0]["job_id"], "AA-0001")
        self.assertIn("AA-0001 added", server.prepare_application("aa-0001"))
        self.assertIn("paused", server.pause_agent("Resume tailor"))
        self.assertFalse(worker.run_next())  # the task waits while its agent is paused
        self.assertIn("is on", server.resume_agent("Resume tailor"))
        server.pause_agent("Form filler")
        self.assertIn("Only you", server.resume_agent("Form filler"))
        self.assertIn("on the website", server.update_status("AA-0001", "Applied"))
        with self.assertRaises(ValueError):
            server.get_job("AA-9999")
