"""The ways to sort the job list."""
from services import db, job_store, pay
from services.matching import required_years


def experience(job):
    """The years a post asks for as (low, high or None), or None."""
    return required_years(f"{job.title}\n{job.description or ''}")


def experience_text(job):
    low, high = experience(job) or (None, None)
    if low is None:
        return "experience not stated"
    return f"{low} to {high} years" if high else f"{low}+ years"


def _posted_text(job):
    days = job_store.posted_days(job)
    return "date not stated" if days is None else "posted today" if days == 0 else f"posted {days} day{'s' if days != 1 else ''} ago"


def _pay_text(job):
    return pay.show(job) or "pay not disclosed"


def _yearly(job, end):
    """The low (0) or high (1) end of the pay for a year. Other currencies go after rupees, because no exchange rate is used."""
    found = pay.stated(job)
    yearly = found and found.yearly()
    return None if not yearly else (found.currency != "INR", yearly[end] if end == 0 else -yearly[end])


def _words(text):
    return db.normalise(text) or None


def _place(job):
    first = (job.location or "").replace(";", ",").split(",")[0].split("(")[0]
    return _words(first.lower().replace("bangalore", "bengaluru"))


# Each way gives a value to sort by, the smallest first, or None when the post does not say. The text beside it, if any, is shown on the list.
WAYS = {
    "Strong and new": (None, None),
    "Best match": (lambda job: None if job.score is None else -job.score, None),
    "Newest added": (lambda job: -job.first_seen.timestamp(), None),
    "Oldest added": (lambda job: job.first_seen.timestamp(), None),
    "Recently posted": (job_store.posted_days, _posted_text),
    "Highest pay": (lambda job: _yearly(job, 1), _pay_text),
    "Lowest pay": (lambda job: _yearly(job, 0), _pay_text),
    "Least experience needed": (experience, experience_text),
    "Company, A to Z": (lambda job: _words(job.company), None),
    "Job title, A to Z": (lambda job: _words(job.title), None),
    "Location, A to Z": (_place, None),
}


def ordered(jobs, way):
    """Jobs in the chosen order. Jobs without the value come after the others, and likely scams are always last."""
    value = WAYS[way][0]
    jobs = sorted(jobs, key=job_store.rank, reverse=True)  # equal jobs stay in this order
    if value is None:
        return sorted(jobs, key=lambda job: job.suspicious == "scam")

    def key(job):
        found = value(job)
        if way == "Least experience needed" and found:
            found = found[0], found[1] or 99
        return job.suspicious == "scam", found is None, 0 if found is None else found

    return sorted(jobs, key=key)
