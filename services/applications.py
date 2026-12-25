"""Applications, their approval record and their history.

An approval belongs to one exact resume file and one exact set of answers. Changing either cancels it.
"""
import hashlib
from datetime import date, datetime, timedelta

from sqlalchemy import func, select

from services import db, paths

CLOSED_FOR_EDITS = (db.APPLIED, db.INTERVIEW, db.OFFER, db.REJECTED, db.WITHDRAWN)


def _event(application, text):
    application.events.append(db.ApplicationEvent(text=text))


def resume_path(resume):
    return paths.OUTPUT_DIR / resume.file if resume else None


def fingerprint(application):
    path = resume_path(application.resume)
    if not path or not path.exists():
        return ""
    content = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashlib.sha256(f"{application.job_id}\n{content}\n{db.dump(application.answers)}".encode()).hexdigest()


def is_approved(application):
    """True only while the approved resume file and answers are still exactly the same."""
    return bool(application.status == db.APPROVED and application.approved_fingerprint
                and application.approved_fingerprint == fingerprint(application))


def for_job(job_id):
    with db.session() as s:
        return s.scalar(select(db.Application.id).where(db.Application.job_id == job_id))


def _cancel_approval(application, reason):
    if application.status == db.APPROVED or application.approved_fingerprint:
        application.status, application.approved_fingerprint, application.approved_at = db.DRAFT, "", None
        _event(application, f"Approval cancelled: {reason}")


def _open(s, application_id):
    application = s.get(db.Application, application_id)
    if application is None:
        raise ValueError("This application no longer exists.")
    if application.status in CLOSED_FOR_EDITS:
        raise ValueError("This application was already sent, so its resume and answers are kept as they were.")
    return application


def prepare(job_id, answers, resume_file, report, origin="tailored"):
    """Create the application, or give an unsent one a new resume. Answers the user typed are kept."""
    with db.session() as s:
        application = s.scalar(select(db.Application).where(db.Application.job_id == job_id))
        if application and application.status in CLOSED_FOR_EDITS:
            raise ValueError("This application was already sent.")
        resume = db.Resume(job_id=job_id, file=resume_file, report=report, origin=origin)
        s.add(resume)
        s.flush()
        if application is None:
            application = db.Application(job_id=job_id, answers=answers, status=db.DRAFT)
            s.add(application)
            _event(application, "Prepared for your review")
        else:
            _cancel_approval(application, "a new resume was made")
            typed = {item["question"]: item["answer"] for item in application.answers if item.get("source") == "you"}
            application.answers = [{**item, "answer": typed[item["question"]], "source": "you"}
                                   if item["question"] in typed else item for item in answers]
            _event(application, "New tailored resume")
        application.resume = resume
        s.flush()
        return application.id


def use_resume(application_id, resume_file, report, origin):
    with db.session() as s:
        application = _open(s, application_id)
        resume = db.Resume(job_id=application.job_id, file=resume_file, report=report, origin=origin)
        s.add(resume)
        application.resume = resume
        _cancel_approval(application, "the resume changed")
        _event(application, f"Resume changed: {origin}")


def save_answers(application_id, values):
    """values holds one text per question, in order."""
    with db.session() as s:
        application = _open(s, application_id)
        if len(values) != len(application.answers):
            raise ValueError("The questions changed. Reload the page and try again.")
        updated = [{**item, "answer": value.strip(), "source": "you"} if value.strip() != item["answer"] else item
                   for item, value in zip(application.answers, values)]
        if updated == application.answers:
            return False
        application.answers = updated
        _cancel_approval(application, "an answer changed")
        _event(application, "Answers edited")
        return True


def approved_today(s):
    start = datetime.combine(date.today(), datetime.min.time())
    return s.scalar(select(func.count()).select_from(db.Application).where(db.Application.approved_at >= start))


def approve(application_id, seen_fingerprint):
    """Approve what the user was shown. seen_fingerprint proves that nothing changed in between."""
    limit = db.get_setting("daily_application_limit")
    with db.session() as s:
        application = _open(s, application_id)
        current = fingerprint(application)
        if not current:
            raise ValueError("The resume file is missing. Make a new one first.")
        if current != seen_fingerprint:
            raise ValueError("Something changed since this page was shown. Review it again.")
        if application.resume.report.get("problems"):
            raise ValueError("The resume has a problem that must be fixed first.")
        if approved_today(s) >= limit:
            raise ValueError(f"You reached your limit of {limit} applications today. Change it in Settings.")
        application.status, application.approved_fingerprint = db.APPROVED, current
        application.approved_at = datetime.now()
        _event(application, f"You approved this application with {application.resume.file}")


def cancel_approval(application_id):
    with db.session() as s:
        _cancel_approval(_open(s, application_id), "by you")


def set_status(application_id, status, proof="", elsewhere=False, applied_on=None):
    """Move an application on. Applied needs a valid approval, unless you applied outside the website."""
    if status not in db.STATUSES or status == db.APPROVED:
        raise ValueError("Approve an application from its own page.")
    with db.session() as s:
        application = s.get(db.Application, application_id)
        if status == application.status:
            return
        if status == db.APPLIED and application.applied_on is None:
            if not elsewhere and not is_approved(application):
                raise ValueError("Approve this exact resume and these answers first.")
            application.applied_on = applied_on or date.today()
            application.follow_up_on = application.applied_on + timedelta(days=db.get_setting("follow_up_days"))
        if status == db.DRAFT:
            application.approved_fingerprint, application.approved_at = "", None
            application.applied_on = application.follow_up_on = None
        if status in (db.INTERVIEW, db.OFFER, db.REJECTED, db.WITHDRAWN):
            application.follow_up_on = None
        application.status = status
        if proof:
            application.proof = proof
        _event(application, f"Status: {status}" + (" (applied outside this website)" if elsewhere else ""))


def track_outside(job_id):
    """Record a job the user applied to without this website preparing it."""
    with db.session() as s:
        application = s.scalar(select(db.Application).where(db.Application.job_id == job_id))
        if application is None:
            application = db.Application(job_id=job_id, answers=[])
            s.add(application)
            s.flush()
        application_id = application.id
    set_status(application_id, db.APPLIED, elsewhere=True)
    return application_id


def save_notes(application_id, notes, follow_up_on):
    with db.session() as s:
        application = s.get(db.Application, application_id)
        application.notes, application.follow_up_on = notes, follow_up_on


def add_event(application_id, text):
    with db.session() as s:
        _event(s.get(db.Application, application_id), text)
