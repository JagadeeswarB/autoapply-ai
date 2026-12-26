"""Naukri jobs, found through Google's own web search results (SerpApi).

Naukri's terms bar automated reading of its pages, so this never opens them. Google shows the title, company, place and
experience. The user opens a job and pastes its full text before a resume is tailored to it.
"""
import re
from urllib.parse import quote_plus, urlsplit

from job_search import web_search

EXPERIENCE = re.compile(r"(\d{1,2})\s*(?:to|-)\s*(\d{1,2})\s*(?:years|yrs|\.\.\.|$)", re.I)


def query(roles, location):
    names = " OR ".join(f'"{role}"' for role in roles[:6])
    return f"site:naukri.com/job-listings ({names}) {location.split(',')[0].strip()}".strip()


def search_page(role, location):
    """Naukri's own search page for a role, for the user to open."""
    def slug(text):
        return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    city = slug(location.split(",")[0])
    return f"https://www.naukri.com/{slug(role)}-jobs" + (f"-in-{city}" if city else "") + f"?k={quote_plus(role)}"


def parse(result):
    """Turn one search result into a job, or None when it is not a single Naukri job."""
    url = (result.get("link") or "").split("?")[0]
    parts = urlsplit(url)
    if (parts.hostname or "").removeprefix("www.") != "naukri.com" or not parts.path.startswith("/job-listings-"):
        return None
    number = re.search(r"(\d{9,})$", parts.path)
    if not number:
        return None
    slug = parts.path.removeprefix("/job-listings-").removesuffix(number.group(1)).strip("-")
    title = re.sub(r"\s*(\.\.\.|…)\s*$", "", result.get("title") or "")
    pieces = [piece.strip() for piece in re.split(r"\s+[-–]\s+", title) if piece.strip()]
    years = re.search(r"(\d{1,2})-to-(\d{1,2})-years", slug) or EXPERIENCE.search(title)
    pieces = [piece for piece in pieces if not re.match(r"\d{1,2}\s*(to|-|$)", piece)]
    if not pieces:
        return None
    role, location = pieces[0], pieces[1] if len(pieces) > 1 else ""
    company = pieces[2] if len(pieces) > 2 else ""
    if not company:
        # The address holds title, company and city in that order.
        rest = re.sub(r"-?\d{1,2}-to-\d{1,2}-years$", "", slug)
        for text in (role, *location.split(",")):
            rest = re.sub(rf"(^|-){re.escape(re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-'))}(?=-|$)", "", rest)
        company = rest.strip("-").replace("-", " ").title()
    text = " ".join((result.get("snippet") or "").replace("\ufffd", "-").split())
    if years:
        text = f"Asks for {years.group(1)} to {years.group(2)} years of experience.\n{text}"
    return {"title": role, "company": company or "Company not shown", "location": location, "url": url,
            "external_id": number.group(1), "posted": result.get("date") or "", "description": text}


def search(roles, location):
    return [job for result in web_search(query(roles, location), location) if (job := parse(result))]
