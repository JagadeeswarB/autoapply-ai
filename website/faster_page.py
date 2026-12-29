from datetime import date, timedelta

import streamlit as st
from sqlalchemy import select

from services import db, insights, job_store, linkedin, outreach
from website import common

common.head("Get hired faster", "The steps that need you most, what gets you interviews, and text for your LinkedIn profile.")
with db.session() as s:
    rows = list(s.scalars(select(db.Application).order_by(db.Application.updated.desc())))
    taken = {item.job_id for item in rows}
    fresh = [job for job in s.scalars(select(db.Job).where(db.Job.state != "hidden", db.Job.closed.is_(False),
                                                           db.Job.score >= db.get_setting("auto_prepare_min_score")))
             if job.id not in taken and not job.suspicious and job_store.is_fresh(job)]
fresh.sort(key=job_store.rank, reverse=True)
applied = [item for item in rows if item.status == db.APPLIED]
due = [item for item in applied if item.follow_up_on and item.follow_up_on <= date.today()]
quiet = [item for item in applied if not item.contacted and item not in due and item.applied_on and item.applied_on >= date.today() - timedelta(days=14)]


def write_to(application):
    st.session_state["message_first"] = application.id
    common.open_application(application.id)


st.subheader("Do these first")
if not fresh and not due and not quiet:
    st.info("Nothing is waiting. New strong matches, follow-ups and referral ideas appear here.")
for title, text, items, label in (
        ("Follow up", "It has been a while. A short, polite message is ready.", due, "See the message"),
        ("Ask for a referral", "You applied here lately and have not written to anyone yet.", quiet, "See the message")):
    if items:
        with st.container(border=True, key=f"card_{label}{title}".replace(" ", "")):
            st.markdown(f"**{title} ({len(items)})**")
            st.caption(text)
            for item in items[:5]:
                with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
                    st.markdown(f"`{item.job.code}` {common.plain(item.job.title)}, {common.plain(item.job.company)}")
                    if st.button(label, key=f"{title}{item.id}"):
                        write_to(item)
if fresh:
    with st.container(border=True, key="card_fresh"):
        st.markdown(f"**New and strong ({len(fresh)})**")
        st.caption(f"Posted in the last {job_store.FRESH_DAYS} days, and a good match. Posts can close early, so look at these before older ones.")
        for job in fresh[:4]:
            st.html(common.job_html(job))
        st.page_link("jobs.py", label="See them on Jobs", icon=":material/arrow_forward:")
st.caption("In a [2016 study by the hiring software company Lever](https://www.shrm.org/topics-tools/news/talent-acquisition/lever-study-shows-1-100-candidates-hired), "
           "1 in 16 referred people was hired, and 1 in 152 of those who applied through a job post. It is old and mostly about US companies, "
           "but a referral is worth asking for.")

st.subheader("What gets you interviews")
counted, good, topics = insights.replies()
if counted < insights.FEWEST:
    with st.container(border=True, key="card_wait"):
        st.markdown(f"**{counted} of {insights.FEWEST}** applications are old enough to compare")
        common.bar(counted, insights.FEWEST)
        st.caption(f"An application counts once it got an answer, or after {insights.WAIT_DAYS} days without one. Fewer would only show chance.")
else:
    st.markdown(f"**{good} of {counted}** applications led to an interview or offer.")
    if not topics:
        st.caption("There are not enough in each group to compare yet.")
    for topic, groups in topics.items():
        with st.container(border=True, key=f"card_topic{topic}".replace(" ", "")):
            st.markdown(f"**{topic}**")
            for name, sent, positive in groups:
                st.markdown(f"{common.plain(name)}: {positive} of {sent}")
                common.bar(positive, sent)
    st.caption("These are small numbers, so treat them as a hint and not as proof.")

st.subheader("Your LinkedIn profile")
st.caption("Made only from your resume and Profile. Copy it into LinkedIn yourself, and change anything that does not sound like you. "
           "The headline also works on Naukri.")
try:
    headline, about = linkedin.headline(), linkedin.about()
    st.markdown("**Headline**")
    st.code(headline, language=None, wrap_lines=True)
    st.markdown("**About**")
    st.code(about, language=None, wrap_lines=True)
    skills = linkedin.wanted_skills()[:15]
    if skills:
        st.markdown("**Skills to list first**")
        st.html(common.chips(skills))
        st.caption("These are in your resume, and the jobs that suit you ask for the first ones most.")
except (ValueError, OSError) as error:
    st.info(str(error))
