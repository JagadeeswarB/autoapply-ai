import streamlit as st
from sqlalchemy import func, select

from agents import boards, filler, finder
from services import db
from website import common

st.title("Connections")
common.show_live_tasks()

with db.session() as s:
    sources = list(s.scalars(select(db.Source).order_by(db.Source.kind != "google", db.Source.name)))
    counts = dict(s.execute(select(db.JobLink.source_id, func.count(db.JobLink.job_id.distinct()))
                            .group_by(db.JobLink.source_id)).all())


def change(source_id, **values):
    with db.session() as s:
        for name, value in values.items():
            setattr(s.get(db.Source, source_id), name, value)


st.subheader("Daily search")
google = next((source for source in sources if source.kind == "google"), None)
if google:
    with st.container(border=True):
        st.markdown(f"**{google.name}**")
        st.caption(f"Checked {common.ago(google.last_checked)}. {common.plain(google.last_result)}")
        used, limit = finder.searches_used(), db.get_setting("monthly_search_limit")
        cost = len(db.get_setting("search_queries"))
        st.caption(f"{used} of {limit} searches used this month. Opening this website uses none.")
        with st.container(horizontal=True):
            if st.button(f"Search now (uses {cost} searches)", disabled=used + cost > limit):
                db.add_task("search")
                common.flash("Search added to the worker's list")
                st.rerun()
            on = st.toggle("On", google.enabled, key="google_on")
            if on != google.enabled:
                change(google.id, enabled=on)
                st.rerun()

st.subheader("Company career pages")
st.caption("Jobs that match your roles in India are read from each company's public list. No login is used.")
with st.form("add", clear_on_submit=False):
    link = st.text_input("Career page address", placeholder="https://jobs.lever.co/company")
    if st.form_submit_button("Connect"):
        try:
            source_id, name = finder.add_company(link)
            db.add_task("source", source_id=source_id)
            common.flash(f"{name} is connected")
            st.rerun()
        except (ValueError, LookupError, RuntimeError) as error:
            st.error(str(error))

for source in sources:
    if source.kind == "google":
        continue
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(f"**{common.plain(source.name)}**")
            st.badge(boards.NAMES[source.kind], color="blue")
        st.caption(f"{counts.get(source.id, 0)} saved jobs. Checked {common.ago(source.last_checked)}. "
                   f"{common.plain(source.last_result)}")
        with st.container(horizontal=True, vertical_alignment="center"):
            on = st.toggle("On", source.enabled, key=f"on{source.id}")
            if on != source.enabled:
                change(source.id, enabled=on)
                st.rerun()
            if source.kind in filler.HOSTS:
                fill = st.toggle("Fill in forms (test feature)", source.mode == "fill", key=f"fill{source.id}",
                                 help="After your approval, the form opens on the computer and gets filled in. "
                                      "You press Submit.")
                if fill != (source.mode == "fill"):
                    change(source.id, mode="fill" if fill else "prepare")
                    st.rerun()
            if st.button("Check now", key=f"check{source.id}"):
                db.add_task("source", source_id=source.id)
                st.rerun()

st.subheader("What each site allows")
st.table([
    {"Site": "LinkedIn", "Finds jobs": "Daily search, pasted links", "Applying": "Prepared here, you apply on LinkedIn"},
    {"Site": "Naukri", "Finds jobs": "Daily search, pasted links", "Applying": "Prepared here, you apply on Naukri"},
    {"Site": "Indeed", "Finds jobs": "Daily search, pasted links", "Applying": "Prepared here, you apply on Indeed"},
    {"Site": "Workday", "Finds jobs": "Daily search, pasted links", "Applying": "Prepared here, you apply on the site"},
    {"Site": "Greenhouse", "Finds jobs": "Company page", "Applying": "Prepared here with the form's questions, you apply"},
    {"Site": "Lever and Ashby", "Finds jobs": "Company page", "Applying": "Prepared, or filled in for you to submit"},
])
st.caption("LinkedIn, Naukri and Indeed do not offer job seekers a way to connect an account to their own tool, and "
           "their terms restrict automation. This website never asks for those passwords.")
