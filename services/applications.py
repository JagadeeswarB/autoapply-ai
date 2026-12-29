"""Applications, their approval record and their history.

An approval belongs to one exact resume file and one exact set of answers. Changing either cancels it.
"""
import hashlib
from datetime import date, datetime, timedelta

from sqlalchemy import func, select

from services import db, designs, keys, paths, questions

SEEN = "Noticed by itself: "  # how the proof of a status starts when the website moved it
PRESSED = "The website pressed Submit"
LETTER = "Cover note"  # the name under which the cover letter is kept with the answers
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
    design = f"\n{application.design}" if application.design else ""
    return hashlib.sha256(f"{application.job_id}\n{content}\n{db.dump(application.answers)}{design}".encode()).hexdigest()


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
        application.approved_by = ""
        _event(application, f"Approval cancelled: {reason}")


def _open(s, application_id):
    application = s.get(db.Application, application_id)
    if application is None:
        raise ValueError("This application no longer exists.")
    if application.status in CLOSED_FOR_EDITS:
        raise ValueError("This application was already sent, so its resume and answers are kept as they were.")
    if application.submit_state:
        raise ValueError("Submit was pressed for this application. Say first whether it was sent.")
    return application


def prepare(job_id, answers, resume_file, report, origin="tailored"):
    """Create the application, or give an unsent one a new resume. Answers the user typed are kept."""
    with db.session() as s:
        application = s.scalar(select(db.Application).where(db.Application.job_id == job_id))
        if application and (application.status in CLOSED_FOR_EDITS or application.submit_state):
            raise ValueError("This application was already sent.")
        resume = db.Resume(job_id=job_id, file=resume_file, report=report, origin=origin)
        s.add(resume)
        s.flush()
        if application is None:
            application = db.Application(job_id=job_id, answers=answers, status=db.DRAFT, design=db.get_setting("resume_design"))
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


def set_design(application_id, design):
    """Choose how the resume is sent: as the Word file, or as a PDF in one of the designs."""
    if design and design not in designs.DESIGNS:
        raise ValueError("Unknown design.")
    with db.session() as s:
        application = _open(s, application_id)
        if application.design == design:
            return
        application.design = design
        _cancel_approval(application, "the resume's design changed")
        _event(application, f"Resume design: {designs.DESIGNS.get(design, 'Word file')}")


def files_to_send(application):
    """The resume and the cover letter as (name, bytes), in the approved design and with ordinary file names."""
    details = {item["field"]: item["answer"] for item in application.answers if item.get("field") and item["answer"]}
    person = paths.safe_name(details["full_name"]) + "_" if details.get("full_name") else ""
    source, letter = resume_path(application.resume), letter_of(application)
    ending = "pdf" if application.design else "docx"
    resume = designs.resume_pdf(source, application.design).read_bytes() if application.design else source.read_bytes()
    written = designs.letter_file(letter, details, application.design) if letter else b""
    return (f"{person}Resume.{ending}", resume), (f"{person}Cover_letter.{ending}", written) if letter else None


def letter_of(application):
    return next((item["answer"] for item in application.answers if item["question"] == LETTER), "")


def set_letter(application_id, text):
    """Put a newly written cover letter in place of the present one."""
    with db.session() as s:
        application = _open(s, application_id)
        others = [item for item in application.answers if item["question"] != LETTER]
        application.answers = others + [{"question": LETTER, "answer": text, "required": False, "choices": [],
                                         "source": "drafted", "field": ""}]
        _cancel_approval(application, "a new cover letter was written")
        _event(application, "New cover letter")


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
        changed = [new for new, old in zip(updated, application.answers) if new != old and not new.get("field")]
        application.answers = updated
        _cancel_approval(application, "an answer changed")
        _event(application, "Answers edited")
    for item in changed:
        if item["answer"] and item["question"] != LETTER and item.get("source") == "you":
            questions.save(item["question"], item["answer"], item["choices"])
    return True


def add_questions(application_id, asked):
    """Add questions a form turned out to have. asked holds (question, choices)."""
    with db.session() as s:
        application = _open(s, application_id)
        known = {item["question"].lower() for item in application.answers}
        # A question the draft already had, but blank, becomes a required one.
        names = {question.lower() for question, _ in asked}
        answers = [{**item, "required": True} if item["question"].lower() in names else item for item in application.answers]
        answers += [{"question": question, "answer": questions.find(question, choices), "required": True,
                     "choices": list(choices), "source": "", "field": ""}
                    for question, choices in asked if question.lower() not in known]
        application.answers = answers
        _cancel_approval(application, "the form asks something new")
        _event(application, "The form asks: " + "; ".join(question[:100] for question, _ in asked))
    for question, choices in asked:
        questions.note(question, choices)


def use_saved_answer(question):
    """Put a newly saved answer into every unsent application that asks exactly this and has it blank."""
    count = 0
    with db.session() as s:
        for application in s.scalars(select(db.Application).where(
                db.Application.status.in_([db.DRAFT, db.APPROVED]), db.Application.submit_state == "")):
            answers = [{**item, "answer": answer, "source": "saved"}
                       if not item["answer"] and questions.key(item["question"]) == questions.key(question)
                       and (answer := questions.find(item["question"], item["choices"])) else item
                       for item in application.answers]
            if answers != application.answers:
                application.answers = answers
                _cancel_approval(application, "a saved answer was filled in")
                _event(application, f"Filled in from your saved answers: {question[:100]}")
                count += 1
    return count


def approved_today(s):
    start = datetime.combine(date.today(), datetime.min.time())
    return s.scalar(select(func.count()).select_from(db.Application).where(db.Application.approved_at >= start))


def approve(application_id, seen_fingerprint, by="you"):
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
        application.approved_at, application.approved_by, application.form_opened = datetime.now(), by, None
        if by == "you":
            application.hold = False
        _event(application, f"{'You' if by == 'you' else 'Your Auto apply setting'} approved this application with "
                            f"{application.resume.file}")


def cancel_approval(application_id):
    with db.session() as s:
        application = _open(s, application_id)
        application.hold = True  # so that Auto apply does not approve it again
        _cancel_approval(application, "by you")


def set_hold(application_id, hold, reason=""):
    with db.session() as s:
        application = s.get(db.Application, application_id)
        application.hold = hold
        if reason:
            _event(application, reason)


# ---------- sending by the form filler ----------

def start_submit(application_id):
    """Record that Submit is about to be pressed. It works once, so nothing can be sent twice."""
    with db.session() as s:
        application = _open(s, application_id)
        if not is_approved(application):
            raise ValueError("This application is not approved in its present form.")
        application.submit_state = "sending"
        _event(application, PRESSED)


def finish_submit(application_id, confirmed, note):
    with db.session() as s:
        s.get(db.Application, application_id).submit_state = "sent" if confirmed else "unknown"
        _event(s.get(db.Application, application_id), note)
    if confirmed:
        set_status(application_id, db.APPLIED, note)


def settle_submit(application_id, was_sent):
    """The user checked an application whose sending could not be confirmed."""
    with db.session() as s:
        application = s.get(db.Application, application_id)
        application.submit_state = "sent" if was_sent else ""
        application.hold = True
        _event(application, "You checked: it was " + ("sent" if was_sent else "not sent"))
    if was_sent:
        set_status(application_id, db.APPLIED, "Checked by you")


def form_opened(application_id):
    """The user is at the job's form, so the website later asks how it went, unless it notices that by itself."""
    with db.session() as s:
        application = s.get(db.Application, application_id)
        if application and application.status == db.APPROVED and not application.submit_state:
            application.form_opened = datetime.now()


def not_sent_yet(application_id):
    with db.session() as s:
        s.get(db.Application, application_id).form_opened = None


def confirm_sent(application_id, proof, applied_on=None):
    """Move an approved application to Applied, because the site or an email clearly said that it arrived.

    Returns False when it stays as it is: tracking is off, or the application changed since the approval.
    """
    with db.session() as s:
        application = s.get(db.Application, application_id)
        sure = db.get_setting("auto_track") and is_approved(application) and not application.submit_state
        if not sure:
            _event(application, proof)
    if sure:
        set_status(application_id, db.APPLIED, SEEN + proof, applied_on=applied_on)
    return sure


def recover_submits():
    """After a restart, a submit that was under way has an unknown result."""
    with db.session() as s:
        for application in s.scalars(select(db.Application).where(db.Application.submit_state == "sending")):
            application.submit_state = "unknown"
            _event(application, "The website stopped while sending. Check whether the application arrived.")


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
            application.submit_state, application.hold = "", True
            application.approved_fingerprint, application.approved_at = "", None
            application.applied_on = application.follow_up_on = None
        if status in (db.INTERVIEW, db.OFFER, db.REJECTED, db.WITHDRAWN):
            application.follow_up_on = None
        application.status, application.form_opened = status, None
        if proof:
            application.proof = proof
        _event(application, f"Status: {status}" + (" (applied outside this website)" if elsewhere else ""))
        job_id, prepared = application.job_id, s.get(db.InterviewPrep, application.job_id)
        readable = len(application.job.description) >= 200
    if status == db.APPLIED and db.get_setting("auto_rounds") and keys.get(keys.SERPAPI):
        db.add_task("rounds", job_id=job_id)
    if status in (db.APPLIED, db.INTERVIEW) and readable and not prepared and db.get_setting("ai_provider"):
        db.add_task("interview", job_id=job_id)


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
