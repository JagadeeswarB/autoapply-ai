"""Auto apply: decides whether an application may be sent without the user reading it first.

It runs only after the user turned it on in Settings. Any doubt leaves the application for the user.
"""
from datetime import date, datetime, timedelta

from sqlalchemy import func, select

from services import applications, boards_rules, db

WAIT_MINUTES = 30


def turn_on():
    db.set_setting("apply_mode", db.AUTO)
    db.set_setting("auto_since", datetime.now().isoformat())


def set_mode(mode):
    """Manual and semi are plain choices. Auto needs turn_on(), which only the Settings and setup pages call."""
    if mode not in (db.MANUAL, db.SEMI):
        raise ValueError("Auto apply can only be turned on by you, on the website.")
    db.set_setting("apply_mode", mode)


def sent_today(s):
    """Applications the website sent today, counting any it may have sent."""
    start = datetime.combine(date.today(), datetime.min.time())
    return s.scalar(select(func.count(db.ApplicationEvent.application_id.distinct())).where(
        db.ApplicationEvent.at >= start, db.ApplicationEvent.text.like(applications.PRESSED + "%")))


def blockers(s, application):
    """Every reason this application may not be sent by itself. An empty list means it may."""
    job, reasons = application.job, []
    if db.get_setting("apply_mode") != db.AUTO:
        return ["Auto apply is off"]
    if db.get_setting("paused") or "fill" in db.get_setting("agents_off"):
        reasons.append("the form filler is paused")
    if application.status not in (db.DRAFT, db.APPROVED):
        reasons.append("it was already dealt with")
    if application.submit_state:
        reasons.append("Submit was already pressed once")
    if application.hold:
        reasons.append("you or the form filler set it aside for you")
    link = boards_rules.form_link(job, boards_rules.AUTO)
    if link is None:
        reasons.append("this site does not allow it, so you apply yourself")
    elif link.source_id and s.get(db.Source, link.source_id).mode == "manual":
        reasons.append("you chose to apply by hand at this company")
    if job.closed:
        reasons.append("the job is closed")
    if job.suspicious:
        reasons.append("the spam check found warning signs")
    if (job.score or 0) < db.get_setting("auto_min_score"):
        reasons.append(f"the match is below {db.get_setting('auto_min_score')}%")
    if not application.resume or application.resume.report.get("problems") or not applications.fingerprint(application):
        reasons.append("the resume needs a look")
    blank = [item["question"] for item in application.answers if item["required"] and not item["answer"]]
    if blank:
        reasons.append(f"{len(blank)} required answer{'s are' if len(blank) > 1 else ' is'} blank")
    return reasons


def sweep(now=None):
    """Queue what may be sent now. Only applications prepared after Auto apply was turned on are considered."""
    if db.get_setting("apply_mode") != db.AUTO:
        return 0
    now = now or datetime.now()
    since = datetime.fromisoformat(db.get_setting("auto_since") or now.isoformat())
    queued = 0
    with db.session() as s:
        room = db.get_setting("daily_jobs") - sent_today(s) - s.scalar(select(func.count()).select_from(db.Task).where(
            db.Task.kind == "fill", db.Task.state.in_(["waiting", "running"])))
        rows = [] if room <= 0 else list(s.scalars(select(db.Application).join(db.Job).where(
            db.Application.created >= since, db.Application.status.in_([db.DRAFT, db.APPROVED]),
            # The wait gives the user time to look, change or stop it. Every edit starts it again.
            db.Application.updated <= now - timedelta(minutes=WAIT_MINUTES)).order_by(db.Job.score.desc())))
        ready = [(row.id, row.status, applications.fingerprint(row)) for row in rows if not blockers(s, row)][:room]
    for application_id, status, stamp in ready:
        try:
            if status == db.DRAFT:
                applications.approve(application_id, stamp, by="auto")
        except ValueError:
            continue
        db.add_task("fill", application_id=application_id, submit=True)
        queued += 1
    return queued
