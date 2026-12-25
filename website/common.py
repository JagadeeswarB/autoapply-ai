"""Pieces shared by the website's pages."""
import time
from datetime import datetime

import streamlit as st
from sqlalchemy import select

from services import db

STATUS_COLOURS = {db.DRAFT: "orange", db.APPROVED: "blue", db.APPLIED: "green", db.INTERVIEW: "violet",
                  db.OFFER: "green", db.REJECTED: "gray", db.WITHDRAWN: "gray"}
TASK_NAMES = {"search": "Daily job search", "source": "Career page check", "prepare": "Prepare application",
              "fill": "Fill in form", "backup": "Backup"}


def flash(message, icon="✅"):
    """Show a message after the page reloads."""
    st.session_state["flash"] = (message, icon)


def show_flash():
    if "flash" in st.session_state:
        message, icon = st.session_state.pop("flash")
        st.toast(message, icon=icon)


def ago(moment):
    if not moment:
        return "never"
    seconds = (datetime.now() - moment).total_seconds()
    if seconds < 90:
        return "just now"
    if seconds < 5400:
        return f"{round(seconds / 60)} minutes ago"
    if seconds < 129600:
        hours = round(seconds / 3600)
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    return moment.strftime("%d %b %Y")


def plain(text):
    """Text from outside, with Markdown and web page code switched off."""
    for sign in "\\`*_{}[]<>#$|~:":
        text = text.replace(sign, "\\" + sign)
    return text


def score_badge(score):
    if score is None:
        st.badge("Not scored", color="gray")
    else:
        st.badge(f"{score}% match", color="green" if score >= 70 else "orange" if score >= 50 else "gray")


def worker_alive():
    return time.time() - (db.get_setting("worker_seen") or 0) < 40


def active_tasks():
    with db.session() as s:
        return list(s.scalars(select(db.Task).where(db.Task.state.in_(["waiting", "running"])).order_by(db.Task.id)))


def task_title(task):
    name = TASK_NAMES.get(task.kind, task.kind)
    if task.kind == "prepare":
        with db.session() as s:
            job = s.get(db.Job, task.payload.get("job_id"))
        if job:
            return f"{name}: {job.title} at {job.company}"
    return name


def _live(known):
    tasks = active_tasks()
    # Reload the whole page once when work finishes, so its results appear.
    if {task.id for task in tasks} != known:
        st.rerun()
    for task in tasks:
        with st.container(border=True):
            st.markdown(f"**{plain(task_title(task))}**")
            st.caption(("⏳ " if task.state == "running" else "🕒 ") + plain(task.progress))


def show_live_tasks():
    """Show running and waiting work, updated every few seconds without disturbing the rest of the page."""
    tasks = active_tasks()
    if db.get_setting("paused"):
        st.warning("Everything is paused. Turn it back on in Settings.", icon="⏸️")
    elif not worker_alive():
        st.error("The background worker is not running. Close the website and start it again with "
                 "Start AutoApply.bat.", icon="⚠️")
    if tasks:
        st.fragment(_live, run_every=4)({task.id for task in tasks})


def open_application(application_id):
    st.session_state["application_id"] = application_id
    st.switch_page("applications.py")
