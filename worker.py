"""The background worker. It runs one task at a time, starts the daily search, and survives restarts.

launcher.py starts it. Only one copy can run.
"""
import logging
import msvcrt
import sys
import threading
import time
from datetime import datetime

from sqlalchemy import select, update

from agents import finder, preparer, tailor
from services import applications, backup, db, job_store, paths

ALREADY_RUNNING = 3
log = logging.getLogger("worker")


# ---------- the tasks ----------

def run_search(task_id, payload, progress):
    done = list(payload.get("done", []))

    def mark_done(query):
        done.append(query)
        with db.session() as s:
            s.get(db.Task, task_id).payload = {**payload, "done": list(done)}

    first = finder.search_google(progress, list(done), mark_done)
    second = finder.check_companies(progress)
    queued = queue_best_jobs() if payload.get("daily") else 0
    return f"{first}. {second}." + (f" Preparing the best {queued}." if queued else "")


def queue_best_jobs():
    """Prepare the best new matches. They still wait for the user's approval."""
    count = db.get_setting("auto_prepare")
    with db.session() as s:
        taken = select(db.Application.job_id)
        rows = s.scalars(select(db.Job).where(
            db.Job.state != "hidden", db.Job.closed.is_(False), db.Job.score >= db.get_setting("auto_prepare_min_score"),
            db.Job.id.not_in(taken)).order_by(db.Job.score.desc(), db.Job.first_seen.desc()))
        ids = [job.id for job in rows if len(job.description) >= 200 and job.links][:count]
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
    applications.prepare(job_id, answers, report["file"], report)
    return "Ready for your review"


def run_fill(task_id, payload, progress):
    from agents import filler  # loaded only when needed, to save memory
    return filler.fill(payload["application_id"], progress)


def run_backup(task_id, payload, progress):
    return backup.run()


HANDLERS = {"search": run_search, "source": run_source, "prepare": run_prepare, "fill": run_fill,
            "backup": run_backup}
# These can safely run again after a restart. A form must never be opened twice by itself.
REPEATABLE = {"search", "source", "prepare", "backup"}


# ---------- the loop ----------

def recover():
    """Deal with tasks that a shutdown interrupted."""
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
    if now.strftime("%H:%M") >= db.get_setting("search_time") and db.get_setting("last_daily_search") != today:
        db.set_setting("last_daily_search", today)
        db.add_task("search", daily=True)
    if db.get_setting("last_backup") != today:
        db.set_setting("last_backup", today)
        db.add_task("backup")


def run_next():
    """Run the oldest waiting task. Returns False when there is none."""
    with db.session() as s:
        task = s.scalar(select(db.Task).where(db.Task.state == "waiting").order_by(db.Task.id).limit(1))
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
        return "The local AI model did not answer. Check that Ollama is running, then try again."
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
    lock = open(paths.JOBS_DIR.parent / "worker.lock", "w")
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        sys.exit(ALREADY_RUNNING)
    logging.basicConfig(filename=folder / "worker.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    log.info("Worker started")
    job_store.import_old_files()
    finder.google_source()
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
