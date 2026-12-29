"""What the interview rounds may look like.

Two things are kept apart. "Typical" comes from a published guide for that kind of role. "Reported" comes from public pages about
that company, found with one Google search and shown with the site, the link and the date. The pages themselves are never opened,
because sites such as Glassdoor and AmbitionBox restrict automated reading. No AI model is used, so no round is made up.
"""
import calendar
import json
import re
from datetime import datetime, timedelta
from functools import lru_cache
from urllib.parse import quote_plus, urlsplit

from agents import finder
from job_search import web_search
from services import db, keys, paths
from services.job_store import safe_link

FRESH_DAYS = 120  # after this, a new search may be worth it
NOT_A_COMPANY = re.compile(r"\b(client of|confidential|unknown company|company not shown|hiring for|leading (company|mnc))\b", re.I)
KINDS = (("Online test", r"online (test|assessment|exam)|aptitude|hacker ?rank|codility|mcq|written test"),
         ("Coding round", r"coding|live code|dsa\b|data structures"), ("Technical round", r"technical|tech round"),
         ("Case study", r"case (study|round|interview)|business case"), ("Take-home task", r"take[- ]home|assignment"),
         ("System design", r"system design|design round"), ("Group discussion", r"group discussion|\bgd\b"),
         ("Manager round", r"manager(ial)?|techno[- ]managerial|leadership round"), ("HR round", r"\bhr\b|human resources?|recruiter (call|screen)"))
NUMBER = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
COUNT = re.compile(r"\b(\d|one|two|three|four|five|six|seven)(?: ?(?:-|to|–) ?\d)? (?:\w+ ){0,2}(?:rounds|stages)\b", re.I)


@lru_cache(maxsize=1)
def _guide():
    return json.loads((paths.CODE / "knowledge" / "interview_rounds.json").read_text(encoding="utf-8"))


def typical(job):
    title = job.title.lower()
    if re.search(r"\b(data|machine learning|ml|ai|nlp|analytics|analyst|scientist|deep learning|genai|llm)\b", title):
        return _guide()["data"]
    return _guide()["software" if re.search(r"\b(software|developer|engineer|backend|frontend|full.?stack|devops|sde)\b", title) else "other"]


def _key(job):
    return db.company_words(job.company)


def can_look_up(job):
    return bool(keys.get(keys.SERPAPI) and len(_key(job)) > 1 and not NOT_A_COMPANY.search(job.company))


def reported(job):
    """The saved search for this company, or None when it was never looked up."""
    with db.session() as s:
        return s.get(db.CompanyRounds, _key(job))


def google_link(job):
    return f"https://www.google.com/search?q={quote_plus(f'{job.company} {job.title} interview rounds experience')}"


def spare_searches(now=None):
    """Searches left this month after the daily job search has taken what it needs."""
    now = now or datetime.now()
    days = calendar.monthrange(now.year, now.month)[1] - now.day + 1
    return db.get_setting("monthly_search_limit") - finder.searches_used() - days * finder.search_cost()


def look_up(job_id, by_itself=False, progress=lambda text: None, search_name=""):
    """Search once for a company's interview reports and save what was found. The user can give a better known name to search for."""
    with db.session() as s:
        job = s.get(db.Job, job_id)
    if job is None:
        raise ValueError("This job no longer exists.")
    if not can_look_up(job):
        return "There is no company name or search key to look this up with"
    saved = reported(job)
    if by_itself and saved and saved.at > datetime.now() - timedelta(days=FRESH_DAYS):
        return f"The rounds at {job.company} were already looked up"
    if by_itself and spare_searches() < 1:
        return "Not looked up, because the remaining searches are kept for finding jobs"
    if finder.searches_used() >= db.get_setting("monthly_search_limit"):
        raise ValueError("The monthly search limit is reached. You can change it in Settings.")
    progress(f"Interview coach: looking for interview reports about {job.company}")
    finder.count_search()
    kind = "data scientist" if typical(job) is _guide()["data"] else job.title
    name = db.company_words(search_name) or _key(job)
    results = web_search(f'"{name}" {kind} interview process rounds experience', db.get_setting("search_location"), recent=False)
    pages = [page for result in results if (page := _page(result, name))][:8]
    with db.session() as s:
        s.merge(db.CompanyRounds(company=_key(job), pages=pages, at=datetime.now()))
    return f"{len(pages)} pages about interviews at {job.company} found" if pages else f"No interview reports about {job.company} were found"


def _page(result, name):
    """One search result, or None when it is not clearly about interviews at this company."""
    title, text, url = (" ".join(str(result.get(field) or "").split()) for field in ("title", "snippet", "link"))
    if not safe_link(url) or f" {name} " not in f" {db.normalise(title)} " or not re.search(r"interview", f"{title} {text}", re.I):
        return None
    words = f"{title}. {text}"
    counts = [NUMBER.get(found.lower()) or int(found) for found in COUNT.findall(words)]
    return {"searched": name, "title": title[:200], "url": url, "text": text[:400], "date": str(result.get("date") or "")[:40],
            "site": (urlsplit(url).hostname or "").removeprefix("www."),
            "rounds": [label for label, rule in KINDS if re.search(rule, words, re.I)], "count": counts[0] if counts else 0}


def mentions(pages):
    """[(round, number of pages that mention it)], most mentioned first."""
    counts = {label: sum(label in page["rounds"] for page in pages) for label, _ in KINDS}
    return sorted(((label, count) for label, count in counts.items() if count), key=lambda item: -item[1])
