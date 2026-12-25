from datetime import date, datetime, timedelta

import streamlit as st
from sqlalchemy import func, select

from services import applications, db, paths
from website import common

st.title("Home")
common.show_live_tasks()

with db.session() as s:
    new_jobs = list(s.scalars(select(db.Job).where(
        db.Job.state == "new", db.Job.closed.is_(False), db.Job.first_seen >= datetime.now() - timedelta(days=3),
        db.Job.id.not_in(select(db.Application.job_id))).order_by(db.Job.score.desc()).limit(5)))
    waiting = list(s.scalars(select(db.Application).where(db.Application.status == db.DRAFT)
                             .order_by(db.Application.created.desc())))
    ready = list(s.scalars(select(db.Application).where(db.Application.status == db.APPROVED)))
    due = list(s.scalars(select(db.Application).where(
        db.Application.status == db.APPLIED, db.Application.follow_up_on <= date.today())))
    counts = dict(s.execute(select(db.Application.status, func.count()).group_by(db.Application.status)).all())
    open_jobs = s.scalar(select(func.count()).select_from(db.Job).where(
        db.Job.state != "hidden", db.Job.closed.is_(False)))

if not paths.get_master_file():
    st.warning("Add your master resume on the Profile page. Jobs cannot be matched or prepared without it.")

for column, (label, value) in zip(st.columns(4), [
        ("Open jobs", open_jobs), ("Waiting for your review", len(waiting)),
        ("Applied", sum(counts.get(name, 0) for name in (db.APPLIED, db.INTERVIEW, db.OFFER, db.REJECTED))),
        ("Interviews", counts.get(db.INTERVIEW, 0))]):
    column.metric(label, value, border=True)


def application_rows(rows, button):
    for application in rows:
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            st.markdown(f"**{common.plain(application.job.title)}**  \n{common.plain(application.job.company)}")
            if st.button(button, key=f"open{application.id}"):
                common.open_application(application.id)


if waiting:
    st.subheader("Waiting for your review")
    application_rows(waiting[:6], "Review")
if ready:
    st.subheader("Approved, not sent yet")
    application_rows(ready, "Continue")
if due:
    st.subheader("Follow-ups due")
    application_rows(due, "Open")

st.subheader("Best new matches")
if not new_jobs:
    st.info("No new matches yet. The daily search runs at " + db.get_setting("search_time") + ".")
for job in new_jobs:
    with st.container(border=True, horizontal=True, vertical_alignment="center"):
        st.markdown(f"**{common.plain(job.title)}**  \n{common.plain(job.company)} · {common.plain(job.location or 'Location not stated')}")
        common.score_badge(job.score)
if new_jobs:
    st.page_link("jobs.py", label="See all jobs", icon=":material/arrow_forward:")
