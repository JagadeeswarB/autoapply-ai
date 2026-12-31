"""The background worker. It runs one task at a time, starts the daily search, and survives restarts.

launcher.py starts it. Only one copy can run.
"""
import logging
import sys
import threading
import time
from datetime import datetime

from sqlalchemy import select, update

from agents import finder, letter, preparer, tailor
from services import applications, autopilot, backup, db, interview, job_store, learning, mail, paths, rounds, single, voice

ALREADY_RUNNING = 3
log = logging.getLogger("worker")


# ---------- the tasks ----------

def run_search(task_id, payload, progress):
    done = list(payload.get("done", [])) or list(payload.get("skip", []))

    def mark_done(query):
        done.append(query)
        with db.session() as s:
            s.get(db.Task, task_id).payload = {**payload, "done": list(done)}

    first = finder.search_google(progress, list(done), mark_done)
    second = finder.check_companies(progress)
    third = finder.search_naukri(progress, list(done), mark_done)
    queued = queue_best_jobs() if payload.get("daily") else 0
    return ". ".join(part for part in (first, third, second) if part) + "." + (f" Preparing the best {queued}." if queued else "")


def queue_best_jobs():
    """Prepare the day's number of best new matches. Posts with scam signs are left out."""
    if "prepare" in db.get_setting("agents_off"):
        return 0
    count = db.get_setting("daily_jobs")
    with db.session() as s:
        taken = select(db.Application.job_id)
        rows = s.scalars(select(db.Job).where(
            db.Job.state != "hidden", db.Job.closed.is_(False), db.Job.score >= db.get_setting("auto_prepare_min_score"),
            db.Job.id.not_in(taken)).order_by(db.Job.score.desc(), db.Job.first_seen.desc()))
        ids = [job.id for job in sorted(job_store.fitting(rows), key=job_store.rank, reverse=True)
               if len(job.description) >= 200 and job.links and not job.suspicious][:count]
    for job_id in ids:
        db.add_task("prepare", job_id=job_id)
    return len(ids)


def run_source(task_id, payload, progress):
    return finder.check_company(payload["source_id"], progress)


def run_prepare(task_id, payload, progress):
    job_id = payload["job_id"]
    report = tailor.tailor_resume(job_id, progress)
    progress("Application preparer: drafting answers from your Profile")
    with db.session() as s:
        job = s.get(db.Job, job_id)
        details = {"title": job.title, "company": job.company, "description": job.description}
    answers = preparer.draft_answers(details, preparer.links_of(job_id))
    if "letter" not in db.get_setting("agents_off"):
        try:
            text = letter.write(details, progress=progress)
            answers = [{**item, "answer": text} if item["question"] == applications.LETTER else item for item in answers]
        except (RuntimeError, ValueError):
            log.exception("The cover letter could not be written, so the short note is kept")
    applications.prepare(job_id, answers, report["file"], report)
    return "Ready for your review"


def run_fill(task_id, payload, progress):
    from agents import filler  # loaded only when needed, to save memory
    if not payload.get("submit"):
        return filler.fill(payload["application_id"], progress)
    try:
        return filler.fill(payload["application_id"], progress, submit=True)
    except Exception as error:
        # Set aside, so that a problem is never retried in a loop.
        applications.set_hold(payload["application_id"], True, f"Auto apply stopped: {explain(error)}")
        raise


def run_learn(task_id, payload, progress):
    return learning.make_plan(payload["skill"], progress)


def run_letter(task_id, payload, progress):
    with db.session() as s:
        job = s.get(db.Application, payload["application_id"]).job
        details = {"title": job.title, "company": job.company, "description": job.description}
    applications.set_letter(payload["application_id"], letter.write(details, progress=progress))
    return "The cover letter is ready to read"


def run_interview(task_id, payload, progress):
    return interview.make(payload["job_id"], progress)


def run_rounds(task_id, payload, progress):
    return rounds.look_up(payload["job_id"], not payload.get("asked"), progress, payload.get("name", ""))


def run_voice(task_id, payload, progress):
    return voice.set_up(payload["model"], progress)


def run_mail(task_id, payload, progress):
    return mail.check(progress)


def run_backup(task_id, payload, progress):
    return backup.run()


HANDLERS = {"search": run_search, "source": run_source, "prepare": run_prepare, "fill": run_fill,
            "backup": run_backup, "learn": run_learn,
            "letter": run_letter, "interview": run_interview, "rounds": run_rounds, "voice": run_voice, "mail": run_mail}
# These can safely run again after a restart. A form must never be opened twice by itself.
REPEATABLE = {"search", "source", "prepare", "backup", "learn", "letter", "interview", "mail"}  # looking up rounds costs a search, so it is not repeated


# ---------- the loop ----------

def recover():
    """Deal with tasks that a shutdown interrupted."""
    applications.recover_submits()
    with db.session() as s:
        for task in s.scalars(select(db.Task).where(db.Task.state == "running")):
            if task.kind in REPEATABLE and task.attempts < 2:
                task.state, task.progress = "waiting", "Waiting, after a restart"
            else:
                task.state, task.progress, task.finished = "failed", "Stopped by a restart", datetime.now()


def schedule(now=None):
    """Queue the daily search and backup once each day. A missed time is caught up at the next start."""
    now = now or datetime.now()
    today = now.date().isoformat()
    if db.get_setting("setup_done") and now.strftime("%H:%M") >= db.get_setting("search_time") and db.get_setting("last_daily_search") != today:
        db.set_setting("last_daily_search", today)
        db.add_task("search", daily=True)
    autopilot.sweep(now)
    if mail.due(now) and "mail" not in db.get_setting("agents_off"):
        db.set_setting("mail_checked", now.isoformat())
        db.add_task("mail")
    if db.get_setting("last_backup") != today:
        db.set_setting("last_backup", today)
        db.add_task("backup")


def run_next():
    """Run the oldest waiting task. Returns False when there is none."""
    with db.session() as s:
        task = s.scalar(select(db.Task).where(db.Task.state == "waiting", db.Task.kind.not_in(db.get_setting("agents_off")))
                        .order_by(db.Task.id).limit(1))
        if task is None:
            return False
        claimed = s.execute(update(db.Task).where(db.Task.id == task.id, db.Task.state == "waiting").values(
            state="running", started=datetime.now(), attempts=task.attempts + 1, progress="Starting")).rowcount
        task_id, kind, payload = task.id, task.kind, dict(task.payload)
    if not claimed:
        return True

    def progress(message):
        with db.session() as s:
            s.get(db.Task, task_id).progress = message

    log.info("Task %s (%s) started", task_id, kind)
    try:
        state, result = "done", HANDLERS[kind](task_id, payload, progress)
    except Exception as error:
        log.exception("Task %s (%s) failed", task_id, kind)
        state, result = "failed", explain(error)
    with db.session() as s:
        task = s.get(db.Task, task_id)
        task.state, task.progress, task.finished = state, result, datetime.now()
    log.info("Task %s: %s", task_id, state)
    return True


def explain(error):
    if type(error).__module__.startswith("requests"):
        return f"A website did not answer ({type(error).__name__}). Try again later."
    return str(error)[:500] or type(error).__name__


def heartbeat():
    """Tell the website that the worker is alive, also during a long task."""
    while True:
        try:
            db.set_setting("worker_seen", time.time())
        except Exception:
            log.exception("The heartbeat could not be saved")
        time.sleep(5)


def main():
    folder = paths.JOBS_DIR.parent / "logs"
    folder.mkdir(exist_ok=True)
    lock = single.take(paths.JOBS_DIR.parent / "worker.lock")
    if lock is None:
        sys.exit(ALREADY_RUNNING)
    logging.basicConfig(filename=folder / "worker.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    log.info("Worker started")
    job_store.import_old_files()
    finder.google_source()
    finder.naukri_source()
    job_store.check_all_spam()
    recover()
    threading.Thread(target=heartbeat, daemon=True).start()
    while True:
        try:
            if not db.get_setting("paused"):
                schedule()
                if run_next():
                    continue
        except Exception:
            log.exception("The worker had a problem and will continue")
        time.sleep(3)


if __name__ == "__main__":
    main()
