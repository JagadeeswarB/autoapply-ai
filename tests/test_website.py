"""Saved jobs, search, approval rules, worker and login. No network, model or real data is used."""
import json
from datetime import date, datetime, timedelta
from unittest.mock import patch

import requests
from docx import Document
from sqlalchemy import func, select
from starlette.testclient import TestClient

import job_search
import worker
from agents import boards, finder, preparer, tailor
from orchestration import resume_workflow as workflow
from services import applications, auth, backup, db, job_store, keys, paths, profile
from services.matching import is_relevant, required_years, score_job
from tests.base import TempHome
from tests.test_resume_workflow import JD, fake_model, sample_resume


def count(table):
    with db.session() as s:
        return s.scalar(select(func.count()).select_from(table))


def google_job(**changes):
    return {"title": "Data Scientist", "company_name": "Acme", "location": "Chennai, Tamil Nadu", "job_id": "g1",
            "description": JD, "apply_options": [{"title": "LinkedIn", "link": "https://linkedin.com/jobs/1"},
                                                 {"title": "Naukri", "link": "https://naukri.com/1"}], **changes}


class JobTests(TempHome):
    def links(self, job_id):
        with db.session() as s:
            return [link.url for link in s.get(db.Job, job_id).links]

    def test_keeps_every_site_and_link(self):
        job_id, new = finder.save_google_job(google_job())
        self.assertTrue(new)
        self.assertEqual(self.links(job_id), ["https://linkedin.com/jobs/1", "https://naukri.com/1"])

    def test_merges_the_same_job_from_two_places(self):
        first, _ = finder.save_google_job(google_job())
        again, new = finder.save_google_job(google_job(job_id="g2"))
        self.assertEqual((again, new), (first, False))
        third, new = job_store.save("Data Scientist", "ACME", JD, "Chennai", [("Acme", "https://jobs.lever.co/acme/1")],
                                    kind="lever", external_id="1")
        self.assertEqual((third, new, len(self.links(first))), (first, False, 3))

    def test_two_openings_on_one_page_stay_separate(self):
        for number in ("1", "2"):
            job_store.save("Data Scientist", "Acme", JD, "Chennai", [("Acme", f"https://jobs.lever.co/acme/{number}")],
                           kind="lever", external_id=number)
        self.assertEqual(count(db.Job), 2)
        job_store.save("Data Scientist", "Acme", JD, "Pune", [], kind="google")
        self.assertEqual(count(db.Job), 3)

    def test_refuses_unsafe_links(self):
        job_id, _ = job_store.save("A", "B", links=[("x", "javascript:alert(1)"), ("y", "file:///c:/x")])
        self.assertEqual(self.links(job_id), [])

    def test_scoring(self):
        resume = "Python SQL Docker machine learning PyTorch"
        good, _ = score_job("Data Scientist", "Chennai", "Python, SQL, Docker. 3-5 years of experience", resume, 4)
        bad, reasons = score_job("Sales Director", "Berlin", "Java, Scala, Azure. 10+ years of experience", resume, 4)
        self.assertEqual(good, 100)
        self.assertLess(bad, 20)
        self.assertTrue(any("Java" in reason for reason in reasons))
        self.assertEqual(required_years("Over 25 years of history. Needs 4+ years of experience"), (4, None))
        self.assertTrue(is_relevant("ML Engineer", "Remote - India"))
        self.assertFalse(is_relevant("Account Director - AI", "Noida"))
        self.assertFalse(is_relevant("Data Scientist", "Berlin"))

    def test_old_files_are_imported_once(self):
        (paths.JOBS_DIR / "1eb199c7.json").write_text(json.dumps(
            {"id": "1eb199c7", "title": "ML", "company": "Acme", "description": JD}), encoding="utf-8")
        self.assertEqual((job_store.import_old_files(), job_store.import_old_files(), count(db.Job)), (1, 0, 1))


class SearchTests(TempHome):
    def test_search_counts_quota_and_skips_finished_queries(self):
        db.set_setting("monthly_search_limit", 3)
        keys.save(keys.SERPAPI, "test-key")
        ran, done = [], []
        with patch.object(finder, "search_jobs", lambda query, place: ran.append(query) or [google_job()]):
            finder.search_google(lambda text: None, {"Data Scientist"}, done.append)
        self.assertEqual(ran, db.get_setting("search_queries")[1:])
        with patch.object(finder, "search_jobs", side_effect=AssertionError):
            self.assertIn("limit", finder.search_google(lambda text: None, set(), done.append))
        self.assertEqual(finder.searches_used(), 3)

    def test_api_key_never_appears_in_errors(self):
        failure = requests.ConnectionError("https://serpapi.com/search.json?api_key=SECRET")
        with patch.dict("os.environ", SERPAPI_KEY="SECRET"), patch.object(job_search.requests, "get", side_effect=failure):
            with self.assertRaises(RuntimeError) as caught:
                job_search.search_jobs("x")
        self.assertNotIn("SECRET", str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)

    def test_company_page(self):
        listed = [{"external_id": "1", "title": "Data Scientist", "location": "Chennai", "url": "https://jobs.lever.co/a/1",
                   "posted": "", "description": JD, "salary": "", "employment_type": "", "company": ""},
                  {"external_id": "2", "title": "Chef", "location": "Chennai", "url": "https://jobs.lever.co/a/2",
                   "posted": "", "description": "", "salary": "", "employment_type": "", "company": ""}]
        with patch.object(boards, "list_jobs", return_value=listed):
            source_id, _ = finder.add_company("https://jobs.lever.co/acme/")
            finder.check_company(source_id, lambda text: None)
            finder.check_company(source_id, lambda text: None)
            self.assertEqual(count(db.Job), 1)
            with self.assertRaises(ValueError):
                finder.add_company("jobs.lever.co/acme")
        with patch.object(boards, "list_jobs", return_value=[]):
            finder.check_company(source_id, lambda text: None)
        with db.session() as s:
            self.assertTrue(s.scalar(select(db.Job)).closed)

    def test_a_failed_page_closes_nothing(self):
        job = {"external_id": "1", "title": "Data Scientist", "location": "Chennai", "url": "https://jobs.lever.co/a/1",
               "posted": "", "description": JD, "salary": "", "employment_type": "", "company": ""}
        with patch.object(boards, "list_jobs", return_value=[job]):
            source_id, _ = finder.add_company("https://jobs.lever.co/acme")
            finder.check_company(source_id, lambda text: None)
        with patch.object(boards, "list_jobs", side_effect=RuntimeError("error 500")):
            self.assertIn("Problem", finder.check_company(source_id, lambda text: None))
        with db.session() as s:
            self.assertFalse(s.scalar(select(db.Job)).closed)

    def test_links(self):
        self.assertEqual(boards.parse_link("https://job-boards.greenhouse.io/sigmoid/jobs/8622021002"),
                         ("greenhouse", "sigmoid", "8622021002"))
        self.assertEqual(boards.parse_link("https://boards.greenhouse.io/embed/job_app?for=acme&token=12345"),
                         ("greenhouse", "acme", "12345"))
        self.assertEqual(boards.parse_link("jobs.lever.co/acme"), ("lever", "acme", None))
        self.assertIsNone(boards.parse_link("https://evil.com/jobs.lever.co/acme"))
        self.assertIsNone(boards.parse_link("https://www.linkedin.com/jobs/view/1"))


class AnswerTests(TempHome):
    def test_only_the_profile_answers(self):
        details = {"full_name": "Sample Person", "email": "a@b.c", "years_experience": "4", "expected_salary": "",
                   "minimum_salary": "SECRET", "relocate": "Yes"}
        for question, answer in (("First Name", "Sample"), ("Last name *", "Person"), ("Email", "a@b.c"),
                                 ("Years of experience", "4"), ("Years of experience in Java", ""),
                                 ("Expected CTC", ""), ("Do you have a disability?", ""), ("Referrer email", ""),
                                 ("Are you willing to relocate?", "Yes"), ("Minimum salary", "")):
            self.assertEqual(preparer.answer_for(question, details)[0], answer, question)
        item = preparer._item("Are you willing to relocate?", True, ["Yes, now", "No"], details)
        self.assertEqual(item["answer"], "")


class ApplicationTests(TempHome):
    def setUp(self):
        super().setUp()
        sample_resume(paths.RESUME_DIR / "master_resume.docx")
        self.job_id, _ = finder.save_google_job(google_job())
        with patch.object(workflow, "ask_json", fake_model):
            worker.run_prepare(0, {"job_id": self.job_id}, lambda text: None)
        self.id = applications.for_job(self.job_id)

    def read(self):
        with db.session() as s:
            return s.get(db.Application, self.id)

    def approve(self):
        applications.approve(self.id, applications.fingerprint(self.read()))

    def test_answers_come_from_the_resume_and_stay_blank_otherwise(self):
        answers = {item["question"]: item["answer"] for item in self.read().answers}
        self.assertEqual((answers["Email"], answers["Phone"], answers["Expected salary"]),
                         ("sample@example.com", "90000 00000", ""))
        self.assertNotIn("Docker", answers["Cover note"])  # asked for, but not in the resume

    def test_search_to_applied(self):
        with self.assertRaises(ValueError):
            applications.set_status(self.id, db.APPLIED)
        self.approve()
        self.assertTrue(applications.is_approved(self.read()))
        applications.set_status(self.id, db.APPLIED, "Ref 1")
        saved = self.read()
        self.assertEqual((saved.applied_on, saved.follow_up_on), (date.today(), date.today() + timedelta(days=7)))
        with self.assertRaises(ValueError):
            applications.save_answers(self.id, ["x"] * len(saved.answers))

    def test_an_edit_cancels_the_approval(self):
        self.approve()
        values = [item["answer"] for item in self.read().answers]
        self.assertFalse(applications.save_answers(self.id, values))
        self.assertTrue(applications.is_approved(self.read()))
        values[-1] += " More."
        applications.save_answers(self.id, values)
        self.assertFalse(applications.is_approved(self.read()))
        with self.assertRaises(ValueError):
            applications.set_status(self.id, db.APPLIED)

    def test_a_changed_resume_file_cancels_the_approval(self):
        self.approve()
        path = applications.resume_path(self.read().resume)
        path.write_bytes(path.read_bytes() + b"x")
        self.assertFalse(applications.is_approved(self.read()))

    def test_approval_needs_the_version_that_was_shown(self):
        with self.assertRaises(ValueError):
            applications.approve(self.id, "0" * 64)

    def test_daily_limit(self):
        db.set_setting("daily_application_limit", 0)
        with self.assertRaises(ValueError):
            self.approve()

    def test_restoring_a_line(self):
        self.approve()
        resume = self.read().resume
        index = next(i for i, change in enumerate(resume.report["changes"])
                     if change["accepted"] and change["section"] == "experience")
        name, report = tailor.restore_line(resume.file, resume.report, index)
        text = "\n".join(paragraph.text for paragraph in Document(paths.OUTPUT_DIR / name).paragraphs)
        self.assertIn(report["changes"][index]["before"], text)
        self.assertEqual(report["problems"], [])
        applications.use_resume(self.id, name, report, "line restored")
        self.assertFalse(applications.is_approved(self.read()))

    def test_typed_answers_survive_a_new_resume(self):
        values = [item["answer"] for item in self.read().answers]
        values[-1] = "My own note"
        applications.save_answers(self.id, values)
        with patch.object(workflow, "ask_json", fake_model):
            worker.run_prepare(0, {"job_id": self.job_id}, lambda text: None)
        self.assertEqual(self.read().answers[-1]["answer"], "My own note")


class WorkerTests(TempHome):
    def test_schedule_runs_once_a_day_and_catches_up(self):
        db.set_setting("setup_done", True)
        worker.schedule(datetime(2027, 1, 1, 6, 0))
        self.assertEqual(count(db.Task), 1)  # the backup only
        worker.schedule(datetime(2027, 1, 1, 13, 0))
        worker.schedule(datetime(2027, 1, 1, 14, 0))
        self.assertEqual(count(db.Task), 2)

    def test_restart(self):
        with db.session() as s:
            s.add_all([db.Task(kind="prepare", state="running", attempts=1),
                       db.Task(kind="fill", state="running", attempts=1)])
        worker.recover()
        with db.session() as s:
            self.assertEqual([task.state for task in s.scalars(select(db.Task).order_by(db.Task.id))], ["waiting", "failed"])

    def test_failure_is_recorded_and_the_worker_goes_on(self):
        db.add_task("prepare", job_id="00000000")
        db.add_task("prepare", job_id="00000000")
        self.assertEqual(count(db.Task), 1)
        self.assertTrue(worker.run_next())
        self.assertFalse(worker.run_next())
        with db.session() as s:
            self.assertEqual(s.scalar(select(db.Task)).state, "failed")

    def test_backup(self):
        (paths.OUTPUT_DIR / "a.docx").write_text("x")
        profile.save({"full_name": "A"})
        backup.run()
        self.assertTrue((backup.folder() / date.today().isoformat() / "autoapply.db").exists())
        self.assertTrue((backup.folder() / "generated_resumes" / "a.docx").exists())


class LoginTests(TempHome):
    def setUp(self):
        super().setUp()
        import app
        self.client = TestClient(app.app._build_starlette_app() if hasattr(app.app, "_build_starlette_app") else
                                 app.LoginWall(app.app), base_url="http://localhost", follow_redirects=False)

    def test_everything_needs_a_login(self):
        auth.set_password("a long password")
        for path in ("/", "/media/x.docx", "/_stcore/host-config", "/_stcore/upload_file/a/b"):
            self.assertIn(self.client.get(path).status_code, (303, 401), path)
        self.assertEqual(self.client.post("/login", data={"password": "wrong"}).status_code, 401)
        answer = self.client.post("/login", data={"password": "a long password"})
        self.assertEqual(answer.status_code, 303)
        self.assertIn("HttpOnly", answer.headers["set-cookie"])
        self.assertTrue(auth.valid_session(self.client.cookies[auth.COOKIE]))
        token = self.client.cookies[auth.COOKIE]
        self.client.get("/logout")
        self.assertFalse(auth.valid_session(token))

    def test_browsers_may_send_this_site_as_the_origin(self):
        # With "no-referrer", browsers send "Origin: null" and nobody could sign in.
        self.assertEqual(self.client.get("/login").headers["referrer-policy"], "same-origin")

    def test_foreign_addresses_and_sites_are_refused(self):
        self.assertEqual(self.client.get("/login", headers={"host": "evil.example"}).status_code, 421)
        auth.set_password("a long password")
        self.assertEqual(self.client.post("/login", data={"password": "a long password"},
                                          headers={"origin": "https://evil.example"}).status_code, 403)

    def test_setup_only_on_the_computer_and_only_once(self):
        db.set_setting("private_address", "https://pc.example.ts.net")
        self.assertEqual(self.client.get("/setup", headers={"host": "pc.example.ts.net"}).status_code, 403)
        form = {"password": "a long password", "again": "a long password"}
        self.assertEqual(self.client.post("/setup", data=form).status_code, 303)
        self.client.post("/setup", data={"password": "another password", "again": "another password"})
        self.assertTrue(auth.check_password("a long password"))

    def test_wrong_attempts_are_slowed_down(self):
        auth.set_password("a long password")
        for _ in range(5):
            auth.check_password("wrong")
        with self.assertRaises(PermissionError):
            auth.check_password("a long password")
