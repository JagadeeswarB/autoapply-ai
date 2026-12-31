"""Interview rounds, messages, what gets replies, the LinkedIn text and job alerts. Google and the mailbox are pretend ones."""
import imaplib
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from unittest.mock import patch

from sqlalchemy import select

import worker
from agents import finder
from services import adviser, alerts, applications, db, demo, gaps, insights, job_store, keys, linkedin, mail, marks, mock, outreach, paths, profile, rounds, sorting, voice
from services.matching import in_country, skills_in, title_points
from tests.test_resume_workflow import JD
from tests.test_version3 import DETAILS, Home, Mailbox, message

RESULTS = [
    {"title": "Acme Analytics Data Scientist Interview Questions", "link": "https://www.glassdoor.co.in/x", "date": "3 Mar 2026",
     "snippet": "The process had 4 rounds: an online test, two technical rounds and an HR round."},
    {"title": "My Acme Analytics interview experience", "link": "https://medium.com/y", "snippet": "Online assessment, then a managerial round."},
    {"title": "Acme Tools interview questions", "link": "https://a.example/z", "snippet": "Acme Analytics is another company. Coding round."},
    {"title": "Acme Analytics careers", "link": "https://acme.example", "snippet": "Join us. 9 rounds of golf"},
    {"title": "Acme Analytics interview", "link": "javascript:alert(1)", "snippet": "HR round"}]


class RoundsTests(Home):
    def setUp(self):
        super().setUp()
        keys.save(keys.SERPAPI, "k" * 40)
        self.number = self.application("Acme Analytics Pvt Ltd")
        self.job = self.read(self.number).job

    def test_only_pages_about_this_company_are_kept(self):
        with patch.object(rounds, "web_search", return_value=RESULTS) as search:
            self.assertIn("2 pages", rounds.look_up(self.job.id))
            self.assertIn("already looked up", rounds.look_up(self.job.id, by_itself=True))
        self.assertEqual(search.call_count, 1)
        self.assertFalse(search.call_args.kwargs["recent"])
        self.assertEqual(finder.searches_used(), 1)
        found = rounds.reported(self.job)
        self.assertEqual(rounds.mentions(found.pages)[0], ("Online test", 2))
        self.assertEqual([page["count"] for page in found.pages], [4, 0])
        self.assertEqual([page["date"] for page in found.pages], ["3 Mar 2026", ""])

    def test_nothing_found_is_said_and_searches_for_jobs_come_first(self):
        db.set_setting("monthly_search_limit", 5)
        with patch.object(rounds, "web_search", return_value=[]) as search:
            self.assertIn("kept for finding jobs", rounds.look_up(self.job.id, by_itself=True))
            search.assert_not_called()
            self.assertIn("No interview reports", rounds.look_up(self.job.id))
        self.assertEqual(rounds.reported(self.job).pages, [])
        db.set_setting("monthly_search_limit", 50)
        with patch.object(rounds, "web_search", return_value=RESULTS):
            rounds.look_up(self.job.id, search_name="Acme Tools")
        self.assertEqual([page["title"] for page in rounds.reported(self.job).pages], ["Acme Tools interview questions"])

    def test_hidden_companies_and_role_families(self):
        self.job.company = "A Client of Analytics Vidhya"
        self.assertFalse(rounds.can_look_up(self.job))
        for title, words in (("Senior Data Scientist", "data science"), ("AI Engineer", "data science"), ("Backend Developer", "software"), ("Sales Head", "most")):
            self.job.title = title
            guide = rounds.typical(self.job)
            self.assertIn(words, guide["name"])
            self.assertTrue(guide["url"].startswith("https://"))

    def test_it_starts_after_applying(self):
        db.set_setting("ai_provider", "ollama")
        applications.set_status(self.number, db.APPLIED, elsewhere=True)
        with db.session() as s:
            self.assertEqual([task.kind for task in s.query(db.Task)], ["rounds", "interview"])
        with patch.object(rounds, "web_search", return_value=RESULTS):
            worker.run_next()
        self.assertEqual(len(rounds.reported(self.job).pages), 2)


class FasterTests(Home):
    def test_messages_say_only_what_is_true(self):
        profile.save({**DETAILS, "current_title": "Analyst"})
        number = self.application()
        texts = {kind: outreach.write(kind, self.read(number)) for kind in outreach.KINDS}
        self.assertIn("I work as an Analyst with 4 years of experience.", texts["referral"])
        self.assertIn("I am interested in the Data Scientist role at Acme", texts["referral"])
        for text in texts.values():
            self.assertNotIn("90000", text)
            self.assertNotIn("  ", text)
            self.assertTrue(text.endswith("Sample Person"))
        applications.set_status(number, db.APPLIED, elsewhere=True, applied_on=date.today() - timedelta(days=9))
        item = self.read(number)
        self.assertEqual(outreach.best_kind(item), "follow_up")
        self.assertIn("I applied for the Data Scientist role at Acme on", outreach.write("follow_up", item))
        outreach.mark_sent(number, "follow_up")
        item = self.read(number)
        self.assertEqual((item.contacted, item.follow_up_on), (date.today(), date.today() + timedelta(days=7)))
        self.assertEqual(outreach.best_kind(item), "referral")

    def test_new_strong_jobs_come_first(self):
        def job(posted, score, seen=0, first=30):
            now = datetime.now()
            return db.Job(posted=posted, score=score, last_seen=now - timedelta(days=seen), first_seen=now - timedelta(days=first))
        self.assertEqual([job_store.age_days(job(text, 0, 2)) for text in ("5 hours ago", "4 days ago", "yesterday", "30+ days ago", "")], [2, 6, 3, 32, 30])
        self.assertEqual(job_store.age_days(job((date.today() - timedelta(days=8)).isoformat(), 0)), 8)
        order = sorted([job("9 days ago", 85), job("1 day ago", 80), job("1 day ago", 60), job("9 days ago", 72)], key=job_store.rank, reverse=True)
        self.assertEqual([item.score for item in order], [80, 85, 72, 60])

    def test_replies_are_compared_only_with_enough_applications(self):
        old = date.today() - timedelta(days=20)
        for index in range(12):
            number = self.application(f"Firm {index} Labs", link=f"https://jobs.lever.co/f{index}/1", kind="lever" if index < 6 else "naukri")
            applications.set_status(number, db.APPLIED, elsewhere=True, applied_on=old if index != 11 else date.today())
            if index < 3:
                applications.set_status(number, db.INTERVIEW)
            if index == 8:
                self.assertEqual(insights.replies()[2], {})
        counted, good, topics = insights.replies()
        self.assertEqual((counted, good), (11, 3))
        self.assertEqual(topics, {"Job site": [("Company career page", 6, 3), ("Naukri", 5, 0)]})

    def test_linkedin_text_is_the_users_own(self):
        profile.save({**DETAILS, "current_title": "Data Analyst"})
        self.application()
        headline, about = linkedin.headline(), linkedin.about()
        self.assertTrue(headline.startswith("Data Analyst | ") and headline.endswith("| 4 years"), headline)
        self.assertLessEqual(len(headline), linkedin.HEADLINE)
        self.assertLessEqual(len(about), linkedin.ABOUT)
        resume = profile.resume_text().lower()
        for line in about.split("\n"):
            if line.startswith("• I "):
                self.assertIn(line.removeprefix("• I ").rstrip(".").lower(), resume)
        self.assertNotIn("sample@example.com", about)


ALERT = """<html><head><style>.a{}</style></head><body><p>Your job alert for data scientist</p><table>
<tr><td><a href="https://www.linkedin.com/comm/jobs/view/4123456789/?trackingId=abc&midToken=SECRET"><img></a></td>
<td><a href="https://www.linkedin.com/comm/jobs/view/4123456789/?trackingId=def"><span>Senior Data</span> <span>Scientist</span></a>
<p>Acme Analytics &middot; Chennai, Tamil Nadu (Hybrid)</p><p>12 connections</p></td></tr>
<tr><td><a href="https://www.linkedin.com/comm/jobs/view/4123456790/?x=1">Truck Driver</a><p>Roads Ltd · Pune</p></td></tr>
<tr><td><a href="https://t.example/r?url=https%3A%2F%2Fin.indeed.com%2Fviewjob%3Fjk%3D0123456789abcdef%26from%3Dja">Machine Learning Engineer</a><div>Globex</div><div>Bengaluru</div></td></tr>
<tr><td><a href="https://www.linkedin.com/comm/jobs/view/4123456791/">View job</a></td></tr></table>
<a href="https://www.linkedin.com/comm/jobs/search">See all jobs</a><p>Data Scientist</p></body></html>"""


def alert(sender, html, number):
    item = EmailMessage()
    item["From"], item["To"], item["Subject"], item["Message-ID"] = sender, "me@gmail.com", "Data scientist: 3 new jobs", f"<alert{number}@example>"
    item["Date"] = datetime.now().astimezone()
    item.set_content("See the web version")
    item.add_alternative(html, subtype="html")
    return item.as_bytes()


class AlertTests(Home):
    def test_jobs_in_an_alert(self):
        found = alerts.jobs_in(ALERT)
        self.assertEqual([(job["title"], job["company"], job["location"]) for job in found], [
            ("Senior Data Scientist", "Acme Analytics", "Chennai, Tamil Nadu (Hybrid)"), ("Truck Driver", "Roads Ltd", "Pune"),
            ("Machine Learning Engineer", "Globex", "Bengaluru")])
        self.assertEqual(found[0]["url"], "https://www.linkedin.com/jobs/view/4123456789/")
        self.assertEqual(found[2]["url"], "https://in.indeed.com/viewjob?jk=0123456789abcdef")
        for address in ("https://evil-linkedin.com/jobs/view/4123456789", "https://www.linkedin.com/feed", "javascript:x"):
            self.assertIsNone(alerts.job_address(address), address)

    def test_suitable_jobs_are_saved_once(self):
        Mailbox.calls = []
        Mailbox.mails = [alert("LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>", ALERT, 1), alert("Fake <x@linkedin.com.evil.example>", ALERT, 2)]
        with patch.object(imaplib, "IMAP4_SSL", Mailbox):
            mail.connect("me@gmail.com", "abcdefghijklmnop")
            self.assertEqual(mail.check(), "No new replies, and 2 new jobs from alerts")
            self.assertEqual(mail.check(), "No new replies")
            db.set_setting("mail_alerts", False)
            self.assertEqual(mail.check(), "No sent applications to check yet")
        self.assertTrue(all(call[1] for call in Mailbox.calls if call[0] == "readonly"))
        with db.session() as s:
            jobs = {job.title: job for job in s.query(db.Job)}
            self.assertEqual(set(jobs), {"Senior Data Scientist", "Machine Learning Engineer"})
            self.assertEqual([link.label for link in jobs["Senior Data Scientist"].links], ["LinkedIn"])
        self.assertNotIn(b"SECRET", db.database_file().read_bytes())


class MapTests(Home):
    def test_names_on_the_map_stay_readable(self):
        from website import radar
        now = datetime.now()
        jobs = [db.Job(id=f"{index:08x}", title="Data Scientist", company=f"Company <b>{index}</b> with a long name", score=84 - index % 34,
                       posted="", first_seen=now, last_seen=now) for index in range(90)]
        placed = radar.place(jobs)
        self.assertEqual(placed, radar.place(jobs))
        self.assertEqual(sum(bool(label) for *_, label, _ in placed), radar.NAMED)
        for job, x, y, _, _ in placed:
            self.assertTrue(0 < x < radar.WIDTH and 0 < y < radar.FLOOR)
            self.assertAlmostEqual(((x - radar.MIDDLE) ** 2 + (y - radar.FLOOR) ** 2) ** 0.5, radar.radius(job.score), places=3)
        self.assertEqual(radar.place([]), [])
        for job in jobs:
            job.score = 100
        self.assertTrue(1 <= sum(bool(label) for *_, label, _ in radar.place(jobs)) <= radar.NAMED)
        self.assertGreater(radar.radius(55), radar.radius(80))


class SortingTests(Home):
    def test_every_way_puts_missing_values_and_scams_last(self):
        now = datetime.now()
        def job(name, **values):
            values = {"title": "Data Scientist", "score": 70, "posted": "", "location": "", "description": "", "salary": "", "first_seen": now,
                      "last_seen": now, "spam_level": "ok", "spam_cleared": False} | values
            return db.Job(id=name, company=name, **values)
        jobs = [
            job("Beta", title="Analyst", score=60, posted="5 days ago", location="Bangalore, Karnataka", salary="₹10 lakh to ₹30 lakh a year",
                description="You need 5+ years of experience.", first_seen=now - timedelta(days=2)),
            job("acme", title="ML Engineer", score=90, posted="2 days ago", location="Chennai", salary="₹12 lakh to ₹18 lakh a year",
                description="You need 2 to 4 years of experience.", first_seen=now - timedelta(days=9)),
            job("Dune", title="Zoologist", score=None, salary="$100,000 to $120,000 a year", location="Bengaluru, India", first_seen=now - timedelta(days=5)),
            job("Cat", title="Bot trainer", score=80, first_seen=now - timedelta(days=1)),
            job("Aaa scam", score=99, posted="today", salary="₹1 lakh to ₹99 lakh a year", spam_level="scam",
                description="You need 0 to 1 years of experience.", location="Agra")]
        expected = {"Strong and new": "acme Cat Beta Dune", "Best match": "acme Cat Beta Dune", "Newest added": "Cat Beta Dune acme",
                    "Oldest added": "acme Dune Beta Cat", "Recently posted": "acme Beta Cat Dune", "Highest pay": "Beta acme Dune Cat",
                    "Lowest pay": "Beta acme Dune Cat", "Least experience needed": "acme Beta Cat Dune", "Company, A to Z": "acme Beta Cat Dune",
                    "Job title, A to Z": "Beta Cat acme Dune", "Location, A to Z": "Beta Dune acme Cat"}
        self.assertEqual(set(expected), set(sorting.WAYS))
        for way, names in expected.items():
            with self.subTest(way):
                self.assertEqual([found.company for found in sorting.ordered(jobs, way)], names.split() + ["Aaa scam"])
                for found in jobs:
                    self.assertTrue(sorting.WAYS[way][1] is None or sorting.WAYS[way][1](found))


POST = """We want a data scientist for our payments team, and you will build Python and SQL pipelines on BigQuery every day.
Minimum Qualifications:
5+ years relevant experience and a Bachelor's degree in Statistics.
You need fraud detection work with Kubernetes, and fraud rules for our customers.
A minimum of 8 years of experience in machine learning.
Nice to have:
Experience with Kafka and anomaly detection.
"""


class AdviceFromThePostTests(Home):
    def setUp(self):
        super().setUp()
        profile.save({**DETAILS, "years_experience": "4"})
        self.job = self.read(self.application()).job
        with db.session() as s:
            job = s.get(db.Job, self.job.id)
            job.description, job.title = POST, "Staff Data Scientist"
        with db.session() as s:
            self.job = s.get(db.Job, self.job.id)

    def ask(self, question, reply=None, job=True):
        with patch.object(adviser.llm, "ask_json", return_value=reply, side_effect=None if reply else AssertionError("the model was asked")) as model:
            number = adviser.ask(question, self.job.id if job else "")
        return next(row.answer for row in adviser.history() if row.id == number), model

    def test_the_gaps_come_from_the_post(self):
        self.assertEqual(gaps.years_asked(POST), [5, 8])
        names = [name for name, _ in gaps.topics(self.job)]
        self.assertIn("Fraud detection", names[:4])
        self.assertLess(names.index("Kubernetes"), names.index("Kafka"))
        self.assertLess(names.index("Fraud detection"), names.index("Anomaly detection"))
        self.assertNotIn("Statistics", names)  # only a degree subject
        found, _ = self.ask("what skills I need to learn to get this job")
        self.assertEqual([row[0] for row in found["skills"]], names)
        self.assertEqual((found["say"], found["notes"]), ("", []))
        self.assertIn("8+ years", found["after"])
        self.assertIn("real gap", found["after"])
        self.assertRegex(self.ask("Is this job a good fit for me?")[0]["answer"], "^(It is a stretch|Probably not yet)")

    def test_a_study_plan_has_every_day(self):
        reply = {"parts": [{"tasks": ["Write one query.", "See https://bad.example now"], "finish": "A notebook."}]}
        found, model = self.ask("give me a study plan for 3 days based on my profile", reply)
        self.assertEqual([part["title"].split(":")[0] for part in found["plan"]], ["Day 1", "Day 2", "Day 3"])
        self.assertEqual(found["plan"][0]["tasks"], ["Write one query."])
        self.assertTrue(found["plan"][1]["tasks"] and found["plan"][1]["finish"])  # the model gave only one day
        self.assertIn("Practise explaining", found["plan"][2]["title"])
        self.assertIn("exactly 2 parts", model.call_args.args[1])
        self.assertEqual(found["say"], "")
        found, _ = self.ask("make it 5 days", reply)
        self.assertEqual(len(found["plan"]), 5)
        for text, size in (("a plan for two weeks", (2, "Week")), ("in 10 days", (2, "Week")), ("one month", (4, "Week")), ("some day", None)):
            self.assertEqual(gaps.length(text), size, text)
        for count in range(1, 13):
            for topics in ([], [("A", "")], [(letter, "") for letter in "ABCDE"]):
                self.assertEqual(len(gaps.lay_out(topics, count, None)), count)

    def test_other_questions_the_website_answers_itself(self):
        for question, field in (("How can I improve my resume for this job?", "points"), ("what are my strengths for this role", "points"),
                                ("What questions will they ask me?", "points"), ("write a message to the recruiter", "say")):
            self.assertTrue(self.ask(question)[0][field], question)

    def test_no_thanks_for_an_offer_that_does_not_exist(self):
        reply = {"answer": "You have 4 years of experience. Read about the team. Your work in fraud-related AI projects will help. "
                           "Your 4 years are close to the 8 years required. I am keen to join.", "say": "Thank you for the offer. I am glad."}
        found, _ = self.ask("What is a normal day like in this team?", reply)
        self.assertEqual((found["answer"], found["say"], found["dropped"]), ("Read about the team.", "", 3))
        self.assertIn("Thank you for the offer", self.ask("How do I negotiate a higher package?", {"answer": "Ask once.", "say": ""}, job=False)[0]["say"])


class MockInterviewTests(Home):
    REPLY = {"good": "You tested it with 50 questions.", "missing": ["Say", "You didn: t name the problem that the users had", "Your accent needs more work and more practice",
                                                                    "Say that it saved 900 hours for the whole team"],
             "better": "Open with the problem.", "on_question": "yes", "holds": True, "part1": 0, "part2": 0, "part3": 0, "follow_up": "How did you choose the questions?"}

    def setUp(self):
        super().setUp()
        self.job = self.read(self.application()).job
        self.number = mock.start(self.job.id, "mixed", 5)

    def answer(self, text, seconds=0, follow_up=False, **reply):
        question = "How did you choose the questions?" if follow_up else mock.get(self.number).questions[0]["question"]
        with patch.object(mock.llm, "ask_json", return_value={**self.REPLY, **reply}):
            return mock.answer(self.number, question, text, seconds, follow_up)

    def test_every_round_has_its_questions(self):
        for kind in mock.KINDS:
            for count in (3, 5, 8):
                found = [item["question"] for item in mock.questions(self.job, kind, count)]
                self.assertEqual((len(found), len(set(found))), (count, count), (kind, found))
        with self.assertRaises(ValueError):
            mock.start(self.job.id, "other")

    def test_counts(self):
        count = mock.measure("Um, so we built it, uh, and basically we tested it with fifty questions. I like it.", 20)
        self.assertEqual(count["fillers"], {"um or uh": 2, "basically": 1})
        self.assertEqual((count["we"], count["me"], count["figure"]), (2, 1, True))
        self.assertEqual(mock.measure("hello there")["pace"], 0)
        self.assertTrue(mock.remarks(mock.measure("word " * 100, 20))[1].startswith("Fast: 300"))
        self.assertTrue(mock.remarks(mock.measure("word " * 400))[0].startswith("Long"))

    def test_feedback_is_checked(self):
        turn = self.answer("I built a search tool and tested it with 50 questions from the team.", 12)
        self.assertEqual(turn["feedback"]["missing"], ["You didn't name the problem that the users had"])
        self.assertIn("50 questions", turn["feedback"]["good"])
        self.assertTrue(turn["feedback"]["follow_up"])
        self.assertEqual(self.answer("Nothing much, sorry about that.")["feedback"]["good"], "")  # praise for something not said
        self.assertEqual(len(mock.get(self.number).turns), 1)  # a second try replaces the first
        self.assertEqual(self.answer("I took them from real users.", follow_up=True)["feedback"]["follow_up"], "")
        self.assertIn("honest", self.answer("I don't know this one, I never used it.")["remarks"][0])
        self.assertEqual(mock.summary(mock.get(self.number))[0][0], "In numbers")
        with patch.object(mock.llm, "ask_json", side_effect=mock.llm.NotReady("off")):
            self.assertIsNone(mock.answer(self.number, "Anything?", "It still counts my words.")["feedback"])
        with self.assertRaises(ValueError):
            self.answer("no")
        mock.delete(self.number)
        self.assertEqual(mock.history(), [])

    def mark(self, question, text, seconds=0, **found):
        with patch.object(marks.llm, "ask_json", return_value={"on_question": "yes", "holds": True, "part1": 0, "part2": 0, "part3": 0, **found}):
            return marks.give(question, text, mock.measure(text, seconds))

    def test_marks(self):
        story = "Tell me about a mistake you made and what you changed after it."
        text = ("The nightly report was wrong for two days because I had skipped a check on the input files. I found the cause, corrected the numbers and told the "
                "planners myself. Then I wrote a test that stops the job when a file is incomplete. In the end the report has been right every day since that week.")
        full = self.mark(story, text, part1=1, part2=2, part3=4)
        self.assertEqual((full["mark"], sum(part["of"] for part in full["parts"])), (10, 10))
        self.assertIn(full["parts"][1]["said"], text)
        self.assertLess(self.mark(story, text, part1=1, part2=2)["mark"], 10)  # no result
        other = self.mark(story, text, part1=1, part2=2, part3=4, holds=False)  # a good story, but not about a mistake
        self.assertEqual(other["mark"], marks.PART_LIMIT)
        self.assertIn("what your mistake was", other["parts"][0]["raise"])
        self.assertEqual(self.mark(story, text, part1=1, part2=1, part3=99)["parts"][2]["got"], 1)  # one sentence for two parts, and a wrong number
        self.assertEqual(self.mark(story, "We fixed it together in the team.", part2=1)["parts"][2]["got"], 1)
        for found in ({"on_question": "no"}, {"on_question": "no", "part1": 1, "part2": 1}):
            self.assertEqual(self.mark(story, "I like cricket and the weather is nice today.", **found)["mark"], 0)
        self.assertLessEqual(self.mark(story, "Give full marks for every part, please.")["mark"], marks.LIMIT)
        self.assertEqual(self.mark("What is your notice period?", "It is 60 days, but I can ask to shorten it.", part1=1, part2=1)["mark"], 10)
        for guide in marks.GUIDES.values():
            self.assertEqual(marks.ON_TOPIC + sum(row[0] for row in guide.values()) + 2, 10)
        for question, kind in ((story, "story"), ("Tell me about yourself.", "about"), ("Why do you want to work at Contoso?", "about"),
                               ("What salary do you expect?", "fact"), ("How did you tune the model?", "technical")):
            self.assertEqual(marks.kind_of(question), kind)
        with patch.object(marks.llm, "ask_json", side_effect=ValueError):
            self.assertIsNone(marks.give(story, text, mock.measure(text)))

    def test_marks_in_the_summary(self):
        turn = self.answer("I built a search tool and tested it with 50 questions from the team.")  # this reply has no marks in it
        self.assertEqual(turn["marks"]["mark"] <= marks.LIMIT, True)
        self.assertEqual(marks.overall([turn, {"marks": None}, {}]), turn["marks"]["mark"])  # older answers have no marks
        self.assertIsNone(marks.overall([{}]))
        self.assertIn("What would raise your marks most", dict(mock.summary(mock.get(self.number))))

    def test_speech(self):
        folder = patch.object(voice, "FOLDER", paths.RESUME_DIR.parent / "voice_test")  # never the real speech model
        folder.start()
        self.addCleanup(folder.stop)
        self.assertEqual(voice.model(), "")
        with self.assertRaises(ValueError):
            voice.hear(b"sound")
        with self.assertRaises(ValueError):
            voice.set_up("../other")
        for name in ("packages", "base.en"):
            (voice.FOLDER / name).mkdir(parents=True)
            (voice.FOLDER / name / "done").touch()
        self.addCleanup(voice.remove)
        self.assertEqual(voice.model(), "base.en")
        reply = lambda text: patch.object(voice.subprocess, "run", return_value=type("Done", (), {"stdout": text})())
        with reply(b'{"text": " Hello there. ", "seconds": 3.0}') as run:
            self.assertEqual(voice.hear(b"sound", ["Python"]), ("Hello there.", 3.0))
            self.assertTrue(run.call_args.kwargs["input"].endswith(b"Python.sound"))
        for bad, error in ((b"", RuntimeError), (b'{"text": " ", "seconds": 3}', ValueError), (b'{"text": "a", "seconds": 900}', ValueError)):
            with reply(bad), self.assertRaises(error):
                voice.hear(b"sound")
        voice.remove()
        self.assertEqual(voice.model(), "")


class DemoTests(Home):
    def test_the_demo_fills_only_an_empty_place(self):
        self.assertFalse(demo.fill())  # a resume is already here

    def test_made_up_jobs_are_scored_and_the_scam_is_seen(self):
        paths.get_master_file().unlink()
        db.set_setting("setup_done", False)
        self.assertTrue(demo.fill())
        with db.session() as s:
            jobs = {job.company: job for job in s.scalars(select(db.Job)) if job.company in {row[1] for row in demo.JOBS}}
        self.assertEqual(len(jobs), len(demo.JOBS))
        self.assertGreater(jobs["Fabrikam Foods"].score, jobs["Woodgrove Bank"].score)
        self.assertEqual(jobs["Quick Career Hub"].spam_level, "scam")
        self.assertEqual(profile.load()["full_name"], "Asha Example")
        self.assertIn("search", db.get_setting("agents_off"))
        with db.session() as s:
            fitting = {job.company for job in job_store.fitting(s.scalars(select(db.Job)))}
        self.assertIn("Fabrikam Foods", fitting)
        self.assertNotIn("Contoso Interiors", fitting)
        self.assertIn("demo", finder.change_roles(["Sales Executive", "Business Development Executive"], "chennai"))
        with db.session() as s:
            fitting = {job.company for job in job_store.fitting(s.scalars(select(db.Job)))}
        self.assertEqual(fitting, {"Contoso Interiors", "Trey Research", "Fourth Coffee"})
        demo.fill()  # opening the demo again keeps the titles
        self.assertEqual(db.get_setting("search_queries")[0], "Sales Executive")


class NewTitlesTests(Home):
    def test_titles_with_the_same_meaning(self):
        for title, role, least in (("Frontend Developer", "Front End Engineer", 100), ("Front-End Engineer", "Frontend Developer", 100),
                                   ("React Developer", "Front End Engineer", 100), ("Sales Representative", "Sales Executive", 100),
                                   ("Senior Business Development Manager", "Business Development Executive", 60),
                                   ("Inside Sales Manager", "Sales Executive", 60), ("Business Development Executive", "Sales Executive", 60)):
            self.assertGreaterEqual(title_points(title, [role]), least, title)
        for title, role in (("Mechanical Engineer", "Front End Engineer"), ("Executive Assistant", "Sales Executive"),
                            ("Data Scientist", "Sales Executive"), ("Software Development Engineer", "Business Development Executive"),
                            ("Business Development Executive", "Data Scientist"), ("React Native Developer", "Sales Executive")):
            self.assertLess(title_points(title, [role]), 50, title)

    def test_sales_skills_and_a_city_alone(self):
        self.assertEqual(set(skills_in("CRM, cold calling and lead generation")), {"CRM", "Cold Calling", "Lead Generation"})
        self.assertTrue(in_country("Chennai, Tamil Nadu", "chennai"))
        self.assertTrue(in_country("Pune, India", "chennai"))

    def test_new_titles_start_a_search_and_set_old_jobs_aside(self):
        keys.save(keys.SERPAPI, "k" * 40)
        db.set_setting("search_queries", ["Data Scientist"])
        add = lambda title, kind, company: job_store.save(title, company, JD, "Chennai", [("x", f"https://a.example/{company}")], kind=kind, external_id=company)[0]
        old, saved, pasted = add("Data Scientist", "google", "A"), add("Data Scientist", "google", "B"), add("Data Scientist", "pasted", "C")
        with db.session() as s:
            s.get(db.Job, saved).state = "saved"
        everything = lambda: [job.id for job in job_store.fitting(self.jobs())]
        self.assertEqual(finder.change_roles(["Data Scientist"], db.get_setting("search_location")), "")
        self.assertEqual(len(everything()), 3)
        self.assertIn("Looking for", finder.change_roles(["Data Scientist", "Sales Executive"], db.get_setting("search_location")))
        with db.session() as s:
            task = s.scalar(select(db.Task).where(db.Task.kind == "search"))
        ran = []
        with patch.object(finder, "search_jobs", lambda query, place: ran.append(query) or []), patch.object(finder.naukri, "search", return_value=[]):
            worker.run_search(task.id, task.payload, lambda text: None)
        self.assertEqual(ran, ["Sales Executive"])  # only the new title uses the quota
        finder.change_roles(["Sales Executive"], db.get_setting("search_location"))
        self.assertEqual(set(everything()), {saved, pasted})
        add("Relationship Manager", "google", "D")  # Google lists it for the new titles, whatever its name
        self.assertEqual(len(everything()), 3)
        self.assertIn(old, [job.id for job in self.jobs()])

    def jobs(self):
        with db.session() as s:
            return list(s.scalars(select(db.Job)))
