"""Pay in job posts, applications that are tracked by themselves, and the career adviser.

Pages, the mailbox and the AI model are pretend ones on this computer. Nothing is sent anywhere.
"""
import imaplib
import json
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from agents import boards, filler
from services import adviser, applications, db, extension, mail, pay, profile
from tests.test_version2 import Server
from tests.test_version3 import DETAILS, Home, Mailbox, message


def job(salary="", description="", title="Data Scientist", company="Acme", number="1"):
    return SimpleNamespace(id=number, title=title, company=company, salary=salary, description=description, suspicious="")


class PayTests(Home):
    def test_pay_from_the_job_site(self):
        for text, shown in (("₹15L–₹18L a year", "₹15 lakh to ₹18 lakh a year"), ("₹25K–₹35K a month", "₹25,000 to ₹35,000 a month"),
                            ("₹30L a year", "₹30 lakh a year"), ("INR 1,200,000 to 2,000,000", "₹12 lakh to ₹20 lakh a year"),
                            ("USD 125,000 to 190,000", "$125,000 to $190,000 a year"), ("$40 an hour", "$40 an hour"),
                            ("Competitive", "Competitive"), ("", "")):
            self.assertEqual(pay.show(job(text)), shown)
        self.assertIn("₹1.25 lakh to ₹1.5 lakh a month before tax", pay.details(job("₹15L–₹18L a year")))
        self.assertIn("typing mistake", pay.details(job("₹18K–₹18.9L a month")))
        self.assertIsNone(pay.stated(job("₹18K–₹18.9L a month")).yearly())

    def test_pay_in_a_description_needs_a_word_for_pay(self):
        for text, shown in (("Salary: Up to INR 30 LPA (based on skills)", "Up to ₹30 lakh a year"), ("Salary: 12L24L a year", "₹12 lakh to ₹24 lakh a year"),
                            ("Pay: ₹300,000.00 - ₹360,000.00 per year", "₹3 lakh to ₹3.6 lakh a year"), ("CTC 12-18 lakhs", "₹12 lakh to ₹18 lakh a year"),
                            ("Salary\n\n₹12,00,000 per annum", "₹12 lakh a year"),
                            ("Expected CTC: 20 LPA", ""), ("What is your current CTC 12 LPA?", ""), ("salary advance support of ₹50,000", ""),
                            ("health insurance package of ₹5 lakh cover", ""), ("a competitive salary. We raised $50 million", ""),
                            ("Salary: Not disclosed\nExperience 5-8 years", ""), ("we handle ₹30 lakh orders a year", "")):
            self.assertEqual(pay.show(job("", text)), shown, text)

    def test_comparison_needs_enough_similar_posts(self):
        rows = [job(f"₹{low}L–₹{low + 4}L a year", company=f"C{low}", number=str(low)) for low in (10, 12, 14)]
        self.assertEqual(pay.compare_text(job(number="x"), rows), "")
        rows += [job("₹16L–₹20L a year", company="C16", number="16"), job("₹90L a year", title="Sales Head", company="Z", number="z")]
        self.assertIn("4 other posts", pay.compare_text(job(number="x"), rows))
        self.assertIn("₹13 lakh to ₹17 lakh", pay.compare_text(job(number="x"), rows))
        self.assertIn("not this employer's figure", pay.compare_text(job(number="x"), rows))

    def test_greenhouse_pay(self):
        entry = lambda low, high, money="USD": {"min_cents": low, "max_cents": high, "currency_type": money}
        self.assertEqual(boards._greenhouse_pay({"pay_input_ranges": [entry(12500000, 19000000)]}), "USD 125,000 to 190,000 a year")
        for ranges in ([], [entry(0, 0)], [entry(12500000, 19000000), entry(1, 2, "INR")]):
            self.assertEqual(boards._greenhouse_pay({"pay_input_ranges": ranges}), "")

    def test_typed_amounts(self):
        for text in ("12", "12 LPA", "₹12,00,000", "1200000", "1 lakh a month", "12 lakhs"):
            self.assertEqual(pay.typed(text), (1200000, "INR"), text)
        for text in ("", "abc", "0", "lots"):
            self.assertIsNone(pay.typed(text), text)


FORM = """<form><input name=n><input name=e><input name=p><button>Submit application</button></form>
<p>Thank you for applying at Acme</p>"""


class TrackingTests(Home):
    def test_confirmation_words(self):
        pages = {
            "/a": (FORM, ""), "/thanks": ("<h1>Great</h1>", "its thank-you page"),
            "/b": ("<h1>Your application has been submitted!</h1>", "Your application has been submitted!"),
            "/c": ("<p>We’ve received your application.</p>", "We’ve received your application."),
            "/d": ("<p>You will get an email once your application has been submitted</p>", ""),
            "/e": ("<p>Thank you for applying</p><button>Submit application</button>", ""),
            "/f": ("<p style='display:none'>Your application was sent</p>", ""),
            "/en/userHome": ("<p>Application received</p>", ""), "/g": ("<p>About this job</p>", "")}
        site = Server(self, lambda method, path, body: (200, "text/html", "<meta charset=utf-8>" + pages.get(path, ("", ""))[0]))
        with sync_playwright() as tool:
            browser = tool.chromium.launch(channel="msedge")
            page = browser.new_page()
            for path, (_, words) in pages.items():
                page.goto(site.address + path)
                self.assertEqual(page.evaluate(filler.CONFIRM), words, path)
            browser.close()

    def test_the_form_window_notices_it(self):
        number = self.application()
        self.approve(number)
        site = Server(self, lambda method, path, body: (200, "text/html", FORM if path == "/apply" else "<h1>Application received</h1>"))
        with sync_playwright() as tool:
            browser = tool.chromium.launch(channel="msedge")
            page = browser.new_page()
            page.goto(site.address + "/apply")
            page.evaluate("setTimeout(() => location.href = '/done', 1500)")
            filler._hand_over(number, browser, page, "", [], [], lambda text: None, 6)
            browser.close()
        found = self.read(number)
        self.assertEqual(found.status, db.APPLIED)
        self.assertTrue(found.proof.startswith(applications.SEEN), found.proof)
        self.assertIsNone(found.form_opened)
        applications.set_status(number, db.DRAFT)  # the undo button
        self.assertEqual(self.read(number).status, db.DRAFT)

    def test_nothing_moves_without_a_valid_approval_or_when_it_is_off(self):
        number = self.application()
        self.assertFalse(applications.confirm_sent(number, "words"))
        self.assertEqual(self.read(number).status, db.DRAFT)
        self.approve(number)
        db.set_setting("auto_track", False)
        self.assertFalse(applications.confirm_sent(number, "words"))
        self.assertEqual(self.read(number).status, db.APPROVED)
        applications.form_opened(number)
        self.assertIsNotNone(self.read(number).form_opened)
        applications.not_sent_yet(number)
        self.assertIsNone(self.read(number).form_opened)

    def test_the_extension_may_only_confirm_a_form_it_filled(self):
        number = self.application()
        self.approve(number)
        code = extension.new_code()
        data = {"application": number, "url": "https://jobs.lever.co/acme/1/thanks?token=secret", "words": "Thank you for applying"}
        self.assertIn("No form", extension.answer("confirmed", code, data)[1]["error"])
        self.assertEqual(extension.answer("confirmed", "wrong", data)[0], 401)
        extension.answer("answers", code, {"application": number, "fields": []})
        self.assertEqual(extension.answer("confirmed", code, data), (200, {"sent": True}))
        self.assertNotIn("secret", self.read(number).proof)
        self.assertIn("error", extension.answer("confirmed", code, data)[1])  # only once

    def test_only_a_certain_receipt_moves_an_application(self):
        sure = self.application("Acme Analytics", "Data Scientist")
        vague = self.application("Globex", "ML Engineer", link="https://jobs.lever.co/globex/1")
        draft = self.application("Initech", "Data Analyst", link="https://jobs.lever.co/initech/1")
        self.approve(sure)
        self.approve(vague)
        with db.session() as s:
            for number in (sure, vague):
                s.get(db.Application, number).approved_at = datetime.now() - timedelta(days=30)
        Mailbox.mails = [
            message("Acme Analytics <no-reply@hire.lever.co>", "Data Scientist at Acme Analytics", "We have received your application.", 1),
            message("Globex <jobs@globex.com>", "Thank you", "We have received your application.", 2),
            message("Initech <jobs@initech.com>", "Data Analyst", "We have received your application.", 3)]
        with patch.object(imaplib, "IMAP4_SSL", Mailbox):
            mail.connect("me@gmail.com", "abcdefghijklmnop")
            self.assertEqual(mail.check(), "2 new replies found")
        self.assertEqual([self.read(number).status for number in (sure, vague, draft)], [db.APPLIED, db.APPROVED, db.DRAFT])
        self.assertIn("the email", self.read(sure).proof)
        self.assertEqual({mail.suggestion(item) for item in mail.new_replies()}, {db.APPLIED})


class AdviserTests(Home):
    def ask(self, question, answer="Ask them for more.", say="", **more):
        with patch.object(adviser.llm, "ask_json", return_value={"answer": answer, "say": say}) as model:
            number = adviser.ask(question, **more)
        return next(row.answer for row in adviser.history() if row.id == number), model.call_args.args[1]

    def test_the_right_notes_are_found(self):
        for question, title in (("What do I say when HR asks my expected salary?", "expect"), ("Difference between CTC and in-hand pay?", "CTC"),
                                ("How do I negotiate a higher package?", "ask for more pay"), ("they want an answer today, can I get more time", "time"),
                                ("Tell me about a weakness in the interview", "weakness"), ("Should I accept or wait for other offers?", "")):
            found = [note["title"] for note in adviser.find_notes(question)]
            self.assertTrue(any(title in name for name in found[:3]), (question, found))
        self.assertEqual(adviser.find_notes("zebra"), [])
        for note in adviser.notes():
            self.assertTrue(note["url"].startswith("https://") and note["source"] and note["text"])

    def test_the_sums(self):
        advice, sums = adviser.check_offer("12 LPA", "15 LPA", "10 LPA", "11 LPA")
        self.assertIn("₹1 lakh a month", sums[0])
        self.assertIn("₹2 lakh (20%) above your current pay", sums[1])
        self.assertIn("rise by ₹3 lakh, which is 25%", sums[2])
        self.assertTrue(advice.startswith("Ask once"))
        self.assertIn("real risk", advice)
        self.assertTrue(adviser.check_offer("10", "15", least="12")[0].startswith("On pay alone, do not accept"))
        self.assertTrue(adviser.check_offer("16", "15")[0].startswith("On pay alone, it meets"))
        self.assertIn("live process", adviser.check_offer("12", "15", other_talks=1)[0])
        for bad in (("",), ("lots",), ("12", "$90,000")):
            with self.assertRaises(ValueError):
                adviser.check_offer(*bad)

    def test_invented_figures_are_removed(self):
        found, prompt = self.ask("I am getting 12 LPA and want 15 LPA", "You want 15 LPA. The market pays 22 LPA. A 40% rise is usual. "
                                 "Give 2 reasons.", "I hoped for 15 LPA. Others offer 18 LPA.")
        self.assertEqual(found["answer"], "Give 2 reasons.")
        self.assertEqual((found["say"], found["dropped"]), ("I hoped for 15 LPA.", 3))
        self.assertIn("₹3 lakh, 25%", prompt)
        self.assertNotIn("40", self.ask("What is good?", "The usual pay is 40 LPA.")[0]["answer"])

    def test_an_offer_always_gets_words_to_say(self):
        offer = {"offer": "12 LPA", "want": "15 LPA"}
        found, _ = self.ask("I am offered 12 LPA. What now?", "Ask for more using the example words: Thank you, zebra.", offer=offer)
        self.assertIn("a figure closer to 15 LPA", found["say"])
        self.assertNotIn("zebra", found["answer"])
        self.assertIn("₹3 lakh, which is 25%", " ".join(found["sums"]))
        found, _ = self.ask("I am offered 12 LPA. What now?", "The offer is 25% above your pay. Stay polite.", "Could you do 12 LPA?", offer=offer)
        self.assertEqual(found["answer"], "Stay polite.")  # the model mixed up the figures
        self.assertIn("closer to 15 LPA", found["say"])

    def test_it_never_makes_up_what_the_user_did(self):
        found, _ = self.ask("How do I ask for more salary?", "Be polite. You could say: 'I grew the revenue of three shops and won every prize there is.' Good luck.",
                            "Thank you. I led the migration of a bank to the cloud. Is there flexibility?")
        self.assertEqual(found["answer"], "Be polite. Good luck.")
        self.assertNotIn("bank", found["say"])
        with patch.object(adviser.llm, "ask_json", side_effect=AssertionError):  # no model for stories: it gives the user's own line and blanks
            adviser.ask("How do I answer “Tell me about a challenge you faced”?")
        story = adviser.history()[-1].answer["say"]
        self.assertIn("[what you had to solve]", story)
        self.assertTrue(any(line in story for line in profile.resume_text().split("\n") if len(line) > 30), story)

    def test_private_details_are_not_sent(self):
        profile.save({**DETAILS, "current_salary": "9 LPA", "minimum_salary": "11 LPA", "current_title": "Data Analyst"})
        _, prompt = self.ask("Should I look for a new job?", share_pay=False)
        self.assertIn("Data Analyst", prompt)
        for secret in ("Sample Person", "sample@example.com", "90000", "9 LPA", "11 LPA"):
            self.assertNotIn(secret, prompt)
        self.assertIn("9 LPA", self.ask("Should I look for a new job?")[1])

    def test_a_job_and_the_history(self):
        number = self.application()
        found, prompt = self.ask("What do people like about this kind of work?", job_id=self.read(number).job_id)
        self.assertIn("Data Scientist at Acme", found["job"])
        self.assertIn("not disclosed", prompt)
        self.assertIn("What do people like", self.ask("and if they say no?")[1])  # a follow-up knows what came before
        self.assertEqual(len(adviser.history()), 2)
        adviser.clear()
        self.assertEqual(adviser.history(), [])
