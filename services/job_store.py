"""Save jobs, merge duplicates and keep every application link."""
import hashlib
import json
import re
from datetime import datetime
from urllib.parse import urlsplit

from sqlalchemy import select

from services import db, paths, profile
from services import spam
from services.matching import score_job, title_points


def safe_link(url):
    """Accept only ordinary web addresses, because links come from outside."""
    url = (url or "").strip()
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    return url if parts.scheme in ("http", "https") and parts.hostname and len(url) < 4000 else None


def _city(location):
    return db.normalise((location or "").split(",")[0].split("(")[0])


def dedupe_key(title, company):
    return f"{db.normalise(title)}|{db.normalise(company)}"


def _find(s, kind, external_id, key, location, urls):
    if external_id and kind != "google":
        found = s.scalar(select(db.Job).join(db.JobLink).where(
            db.JobLink.kind == kind, db.JobLink.external_id == external_id))
        if found:
            return found
    for job in s.scalars(select(db.Job).where(db.Job.dedupe_key == key).order_by(db.Job.first_seen)):
        if any(link.url in urls for link in job.links):
            return job
        # Two openings on the same company page are different jobs, even under one title.
        if kind != "google" and any(link.kind == kind and link.external_id != external_id for link in job.links):
            continue
        if not job.location or not location or _city(job.location) == _city(location):
            return job
    return None


def save(title, company, description="", location="", links=(), kind="pasted", external_id="", source_id=None,
         posted="", salary="", employment_type=""):
    """Add a job, or merge it into the one already saved. Returns (job id, whether it is new)."""
    title, company = (title or "").strip() or "Untitled role", (company or "").strip() or "Unknown company"
    description = description or ""
    links = [(label, url.strip()) for label, url in links if safe_link(url)]
    key = dedupe_key(title, company)
    with db.session() as s:
        job = _find(s, kind, external_id, key, location, {url for _, url in links})
        new = job is None
        if new:
            job_id = hashlib.sha1(f"{key}|{_city(location)}|{kind}|{external_id if kind != 'google' else ''}"
                                  .encode()).hexdigest()[:8]
            while s.get(db.Job, job_id):
                job_id = hashlib.sha1(job_id.encode()).hexdigest()[:8]
            job = db.Job(id=job_id, number=db.next_number(), title=title[:400], company=company[:300], dedupe_key=key[:700], links=[],
                         location="", description="")
            s.add(job)
        # The longer text is normally the complete one.
        if len(description) > len(job.description or ""):
            job.description = description
        for name, value in (("location", location), ("posted", posted), ("salary", salary),
                            ("employment_type", employment_type)):
            if value and (not getattr(job, name) or name == "posted"):
                setattr(job, name, str(value)[:200] if name != "posted" else str(value)[:100])
        job.last_seen, job.closed = datetime.now(), False
        known = {link.url for link in job.links}
        for label, url in links:
            if url not in known:
                known.add(url)
                job.links.append(db.JobLink(kind=kind, source_id=source_id, external_id=external_id,
                                            label=label[:200], url=url))
        score_one(job)
        check_spam(job)
        return job.id, new


FRESH_DAYS = 3


def posted_days(job):
    """How many days ago the employer posted a job, or None when the site does not say."""
    now, text = datetime.now(), (job.posted or "").lower()
    if re.fullmatch(r"\d{4}-\d\d-\d\d", text):
        return max(0, (now - datetime.fromisoformat(text)).days)
    seen = max(0, (now - job.last_seen).days)  # "2 days ago" was true when the job was last seen
    if found := re.match(r"(\d+)\+? (minute|hour|day|week|month)", text):
        return seen + int(found.group(1)) * {"day": 1, "week": 7, "month": 30}.get(found.group(2), 0)
    if text in ("yesterday", "today", "just posted"):
        return seen + (text == "yesterday")
    return None


def age_days(job):
    """How many days ago a job was posted, or first seen when the site does not say."""
    days = posted_days(job)
    return max(0, (datetime.now() - job.first_seen).days) if days is None else days


def is_fresh(job):
    return age_days(job) <= FRESH_DAYS


def other_role(job, roles, since):
    """Whether a job was found for earlier job titles and does not fit the ones the user wants now.

    since is when the titles changed. A job the user saved or added is always kept in the list.
    """
    return bool(since) and job.state != "saved" and job.last_seen.isoformat() < since and title_points(job.title, roles) < 50 \
        and not any(link.kind == "pasted" for link in job.links) and bool(job.links)


def fitting(jobs):
    """The jobs without those for earlier job titles."""
    roles, since = db.get_setting("search_queries"), db.get_setting("roles_since")
    return [job for job in jobs if not other_role(job, roles, since)]


def rank(job):
    """For showing strong, new jobs first. A few points for a new post never lift a weak match over a strong one."""
    return (job.score or 0) + (10 if is_fresh(job) else 0), job.first_seen


def add_description(job_id, text):
    """Give a job its full text, pasted by the user, and score it again."""
    text = (text or "").replace("\xa0", " ").strip()
    if len(text) < 200:
        raise ValueError("Copy the whole job description. This text is too short.")
    with db.session() as s:
        job = s.get(db.Job, job_id)
        job.description = text[:20000]
        score_one(job)
        check_spam(job)


def check_spam(job):
    from_company = any(link.kind in ("greenhouse", "lever", "ashby") and link.source_id for link in job.links)
    level, reasons = spam.check(job.title, job.company, job.description, [link.url for link in job.links], from_company)
    if level != job.spam_level or reasons != job.spam_reasons:
        job.spam_level, job.spam_reasons = level, reasons
        # New warning signs need a new look, even if the user trusted the post before.
        job.spam_cleared = False


def check_all_spam():
    """Check the jobs saved before the spam check existed, once for each version of its rules."""
    if db.get_setting("spam_rules") == spam.VERSION:
        return
    with db.session() as s:
        for job in s.scalars(select(db.Job)):
            check_spam(job)
    db.set_setting("spam_rules", spam.VERSION)


def score_one(job, resume=None, details=None):
    details = details or profile.load()
    resume = profile.resume_text() if resume is None else resume
    job.score, job.score_reasons = score_job(job.title, job.location, job.description, resume,
                                             float(details.get("years_experience") or 0),
                                             details.get("home_city") or "",
                                             db.get_setting("search_queries"), db.get_setting("search_location"))


def rescore_all():
    """Score every job again, after the resume or profile changed."""
    details, resume = profile.load(), profile.resume_text()
    with db.session() as s:
        for job in s.scalars(select(db.Job)):
            score_one(job, resume, details)


def import_old_files():
    """Bring jobs and resumes saved by the first dashboard into the database, once."""
    if db.get_setting("old_files_imported"):
        return 0
    count = 0
    with db.session() as s:
        for path in paths.JOBS_DIR.glob("*.json"):
            old = json.loads(path.read_text(encoding="utf-8"))
            if s.get(db.Job, old["id"]):
                continue
            job = db.Job(id=old["id"], number=db.next_number(), title=old["title"], company=old["company"], description=old["description"],
                         dedupe_key=dedupe_key(old["title"], old["company"]), links=[], location="")
            score_one(job)
            s.add(job)
            count += 1
        s.flush()
        for path in paths.OUTPUT_DIR.glob("*.json"):
            report = json.loads(path.read_text(encoding="utf-8"))
            if s.get(db.Job, report["job_id"]) and (paths.OUTPUT_DIR / report["file"]).exists():
                s.add(db.Resume(job_id=report["job_id"], file=report["file"], report=report,
                                created=datetime.fromtimestamp(report["created"])))
    db.set_setting("old_files_imported", True)
    return count
