"""The job finder: one Google Jobs search a day, and the company career pages."""
from datetime import datetime

from sqlalchemy import select

from agents import boards
from job_search import apply_links, search_jobs
from services import db, job_store
from services.matching import is_relevant


def _month():
    return datetime.now().strftime("%Y-%m")


def searches_used():
    used = db.get_setting("searches_used") or {}
    return used.get("count", 0) if used.get("month") == _month() else 0


def google_source():
    with db.session() as s:
        source = s.scalar(select(db.Source).where(db.Source.kind == "google"))
        if source is None:
            source = db.Source(kind="google", name="Google Jobs (LinkedIn, Naukri, Indeed and others)")
            s.add(source)
            s.flush()
        return source.id, source.enabled


def note_result(source_id, text):
    with db.session() as s:
        source = s.get(db.Source, source_id)
        if source:
            source.last_checked, source.last_result = datetime.now(), text


def save_google_job(job, source_id=None):
    details = job.get("detected_extensions") or {}
    location = job.get("location") or ""
    if details.get("work_from_home") and "remote" not in location.lower():
        location = f"{location} (remote)".strip()
    return job_store.save(
        job.get("title"), job.get("company_name"), job.get("description"), location, apply_links(job),
        kind="google", external_id=(job.get("job_id") or "")[:300], source_id=source_id,
        posted=details.get("posted_at") or "", salary=details.get("salary") or "",
        employment_type=details.get("schedule_type") or "")


def search_google(progress, done, mark_done):
    """Run each search query once. After a restart, queries that already ran are skipped."""
    source_id, enabled = google_source()
    if not enabled:
        return "Google Jobs is turned off."
    location, new, seen, errors = db.get_setting("search_location"), 0, 0, []
    for query in db.get_setting("search_queries"):
        if query in done:
            continue
        if searches_used() >= db.get_setting("monthly_search_limit"):
            errors.append("the monthly search limit is reached")
            break
        progress(f"Job finder: searching for {query}")
        # Counted first, so a crash can never lead to more searches than the limit.
        db.set_setting("searches_used", {"month": _month(), "count": searches_used() + 1})
        mark_done(query)
        try:
            results = search_jobs(query, location)
        except RuntimeError as error:
            errors.append(str(error))
            continue
        for job in results:
            _, is_new = save_google_job(job, source_id)
            seen, new = seen + 1, new + is_new
    result = f"{seen} listings found, {new} new" + (f". Problem: {'; '.join(dict.fromkeys(errors))}" if errors else "")
    note_result(source_id, result)
    return result


def check_company(source_id, progress):
    with db.session() as s:
        source = s.get(db.Source, source_id)
        if source is None or not source.enabled:
            return "Skipped"
        kind, token, name = source.kind, source.token, source.name
        known = {link.external_id: link.job_id for link in
                 s.scalars(select(db.JobLink).where(db.JobLink.source_id == source_id))}
    progress(f"Job finder: reading {name}'s career page")
    try:
        listed = boards.list_jobs(kind, token)
        wanted = [job for job in listed if is_relevant(job["title"], job["location"])]
        new = 0
        for job in wanted:
            if kind == "greenhouse" and job["external_id"] not in known:
                job = boards.get_job(kind, token, job["external_id"])
            _, is_new = job_store.save(
                job["title"], name, job["description"], job["location"],
                [(f"{name} careers ({boards.NAMES[kind]})", job["url"])], kind=kind, external_id=job["external_id"],
                source_id=source_id, posted=job["posted"], salary=job["salary"], employment_type=job["employment_type"])
            new += is_new
        # A job that left the company's own page is closed, whatever other sites still show.
        open_ids = {job["external_id"] for job in listed}
        with db.session() as s:
            for external_id, job_id in known.items():
                if external_id not in open_ids:
                    s.get(db.Job, job_id).closed = True
        result = f"{len(listed)} open jobs, {len(wanted)} match your roles in India, {new} new"
    except (RuntimeError, LookupError, KeyError, ValueError) as error:
        result = f"Problem: {error}" if not isinstance(error, KeyError) else "Problem: the page's format changed."
    note_result(source_id, result)
    return result


def check_companies(progress):
    with db.session() as s:
        ids = list(s.scalars(select(db.Source.id).where(db.Source.kind != "google", db.Source.enabled)))
    for source_id in ids:
        check_company(source_id, progress)
    return f"{len(ids)} career pages checked"


def add_company(link):
    """Connect a career page from its address. Returns (source id, name)."""
    parsed = boards.parse_link(link)
    if not parsed:
        raise ValueError("Paste a career page address that starts with boards.greenhouse.io, job-boards.greenhouse.io, "
                         "jobs.lever.co or jobs.ashbyhq.com.")
    kind, token, _ = parsed
    with db.session() as s:
        if s.scalar(select(db.Source.id).where(db.Source.kind == kind, db.Source.token == token)):
            raise ValueError("This career page is already connected.")
    boards.list_jobs(kind, token)
    name = boards.company_name(kind, token)
    with db.session() as s:
        source = db.Source(kind=kind, token=token, name=name)
        s.add(source)
        s.flush()
        return source.id, name


def add_pasted(title, company, link, description, location=""):
    """Save a job from a pasted link. Greenhouse, Lever and Ashby links fill in the rest by themselves."""
    if link and not job_store.safe_link(link):
        raise ValueError("The link must start with http:// or https://.")
    parsed = boards.parse_link(link) if link else None
    if parsed and parsed[2]:
        kind, token, job_id = parsed
        job = boards.get_job(kind, token, job_id)
        if not job:
            raise LookupError("This job is no longer listed.")
        name = company or boards.company_name(kind, token)
        return job_store.save(job["title"], name, job["description"], job["location"],
                              [(f"{name} careers ({boards.NAMES[kind]})", job["url"])], kind=kind,
                              external_id=job["external_id"], posted=job["posted"], salary=job["salary"],
                              employment_type=job["employment_type"])
    if not title or not company:
        raise ValueError("Add the job title and the company.")
    return job_store.save(title, company, description, location, [("Pasted link", link)] if link else [])
