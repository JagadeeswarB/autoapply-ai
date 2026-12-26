"""The spam check: fixed rules that flag job posts with common signs of a scam. No model is involved.

It can miss a scam and it can be wrong, so it gives reasons and the user decides.
"""
import re
from urllib.parse import urlsplit

VERSION = 1  # raise this when the rules change, so saved jobs are checked again
OK, CHECK, SCAM = "ok", "check", "scam"
LABELS = {OK: "No warning signs", CHECK: "Check this post", SCAM: "Likely scam"}

# points, reason, pattern. 6 points or more is a likely scam, 3 or more needs a look.
SIGNS = [
    (6, "Asks you to pay money", re.compile(
        r"(registration|processing|application|joining|training|onboarding|verification|security|refundable|laptop|kit)"
        r"\s+(fees?|deposit|charges?)\b|\b(refundable|security) (amount|deposit)|pay(ment)? of (rs|inr|₹|\$)|"
        r"\b(fees?|deposit) (is|are|of|will be) .{0,25}(refund|rs|inr|₹|\$)", re.I)),
    (6, "Asks for bank details, an OTP or a card", re.compile(
        r"\b(send|share|provide|submit|give)\b.{0,40}\b(otp|bank (account|details)|card (number|details)|upi pin|cvv)\b",
        re.I)),
    (3, "Promises a job without an interview", re.compile(
        r"\bno interview\b|without (any )?interview|direct (joining|selection|offer letter)|"
        r"(guaranteed|100%) (job|placement|selection)|instant (joining|offer letter)", re.I)),
    (3, "Asks you to continue on WhatsApp or Telegram", re.compile(
        r"\b(whats\s?app|telegram)\b.{0,60}(\+?\d[\d -]{8,}|\bnumber\b|\bgroup\b|\bchannel\b)|"
        r"(contact|message|ping|text|join|apply|resume|cv|call)\b.{0,40}\b(whats\s?app|telegram)\b|"
        r"\b(wa\.me|t\.me|chat\.whatsapp\.com)/", re.I)),
    (3, "Promises quick or easy money", re.compile(
        r"\bearn\b.{0,30}(per|a|every|/) ?(day|daily|hour|week)|\bdaily (payout|payment|income)\b|"
        r"\b(easy|quick|unlimited) (money|income|earning)|be your own boss|\bmlm\b|network marketing|"
        r"(like|rate|review)s? .{0,20}(videos|hotels|products) .{0,30}(earn|paid)", re.I)),
    (2, "Asks for an Aadhaar or PAN copy with the application", re.compile(
        r"\b(send|share|attach|submit)\b.{0,50}\b(aadhaar|aadhar|pan card|passport copy)\b", re.I)),
    (2, "Gives a free email address instead of a company one", re.compile(
        r"[\w.+-]+@(gmail|yahoo|outlook|hotmail|rediffmail|proton(mail)?|ymail)\.\w+", re.I)),
    (1, "Pushes you to hurry", re.compile(
        r"limited (seats|slots|vacanc)|only (few|\d+) (seats|slots) left|apply (now )?before it.s too late", re.I)),
]
# "We never ask for a fee" is a warning from an honest company, not a sign of a scam.
DENIAL = re.compile(r"\b(never|not|no|nor|don.t|doesn.t|won.t|without|beware|fraud\w*|scam\w*|fake)\b", re.I)
DENIABLE = {"Asks you to pay money", "Asks for bank details, an OTP or a card",
            "Asks for an Aadhaar or PAN copy with the application"}
SHORT_LINKS = {"bit.ly", "tinyurl.com", "t.ly", "cutt.ly", "rb.gy", "is.gd", "shorturl.at", "forms.gle"}
NO_NAME = re.compile(r"^(unknown company|confidential|hiring|company|private|urgent.*|n/?a)$", re.I)


def check(title, company, description, links=(), from_company_page=False):
    """Return (level, reasons). links holds web addresses."""
    points, reasons = 0, []
    sentences = [part for part in re.split(r"(?<=[.!?])\s+|\n+", f"{title}\n{description}") if part.strip()]
    for weight, reason, pattern in SIGNS:
        hits = [part for part in sentences if pattern.search(part)]
        if reason in DENIABLE:
            hits = [part for part in hits if not DENIAL.search(part)]
        if hits:
            points += weight
            reasons.append(f'{reason}: "{" ".join(hits[0].split())[:140]}"')
    if NO_NAME.match((company or "").strip()):
        points += 2
        reasons.append("Does not name the company")
    if any((urlsplit(url).hostname or "").lower().removeprefix("www.") in SHORT_LINKS for url in links):
        points += 2
        reasons.append("Uses a shortened link or a public form to apply")
    if from_company_page:
        # Read from the company's own public job list, so only strong signs count.
        points = points if points >= 6 else 0
        reasons = reasons if points else []
    return (SCAM if points >= 6 else CHECK if points >= 3 else OK), reasons
