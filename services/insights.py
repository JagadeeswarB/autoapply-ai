"""Which applications get an answer. Groups are compared only when there are enough of them to mean something."""
from datetime import date, timedelta

from sqlalchemy import select

from services import db

WAIT_DAYS = 14  # a younger application without an answer says nothing yet
FEWEST, FEWEST_IN_GROUP = 10, 4
SITES = {"greenhouse": "Company career page", "lever": "Company career page", "ashby": "Company career page", "google": "Google Jobs",
         "naukri": "Naukri", "alert": "Job-alert email"}


def _role(title):
    title = title.lower()
    for name, words in (("Data analyst", ("analyst", "analytics")), ("Data scientist", ("scientist", "data science")),
                        ("Machine learning or AI", ("machine learning", " ml", "ml ", "ai ", " ai", "nlp", "llm")), ("Data engineer", ("data engineer",))):
        if any(word in f"{title} " for word in words):
            return name
    return "Other roles"


def _groups(application):
    job, kinds = application.job, [link.kind for link in application.job.links]
    score = job.score or 0
    yield "Job site", next((SITES[kind] for kind in SITES if kind in kinds), "Found by you")
    yield "Role", _role(job.title)
    yield "Match", "75 or more" if score >= 75 else "60 to 74" if score >= 60 else "Under 60"
    yield "Message sent to someone", "Yes" if application.contacted else "No"


def replies():
    """Returns (applications old enough to count, how many got an interview or offer, {topic: [(group, sent, positive)]})."""
    with db.session() as s:
        rows = [item for item in s.scalars(select(db.Application)) if item.applied_on]
    got = lambda item: item.status in (db.INTERVIEW, db.OFFER)
    # A rejection is an answer too, but only an interview or offer counts as success.
    rows = [item for item in rows if item.status in (db.INTERVIEW, db.OFFER, db.REJECTED) or
            item.status == db.APPLIED and item.applied_on <= date.today() - timedelta(days=WAIT_DAYS)]
    topics = {}
    for item in rows if len(rows) >= FEWEST else ():
        for topic, group in _groups(item):
            sent, good = topics.setdefault(topic, {}).get(group, (0, 0))
            topics[topic][group] = (sent + 1, good + got(item))
    # One group alone has nothing to be compared with.
    result = {topic: sorted(((name, *numbers) for name, numbers in groups.items() if numbers[0] >= FEWEST_IN_GROUP),
                            key=lambda row: -row[2] / row[1]) for topic, groups in topics.items()}
    return len(rows), sum(map(got, rows)), {topic: groups for topic, groups in result.items() if len(groups) > 1}
