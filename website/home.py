from datetime import date, datetime

import streamlit as st
from sqlalchemy import func, select

from agents import boards
from services import applications, db, interview, job_store, keys, learning, mail, profile, questions, setup
from website import common, radar

with db.session() as s:
    new_jobs = [job for job in job_store.fitting(s.scalars(select(db.Job).where(
        db.Job.state != "hidden", db.Job.score >= radar.LOWEST, db.Job.closed.is_(False),
        db.Job.id.not_in(select(db.Application.job_id))))) if not job.suspicious]
    new_jobs.sort(key=job_store.rank, reverse=True)
    everything = list(s.scalars(select(db.Application).order_by(db.Application.created.desc())))
    open_jobs = len(job_store.fitting(s.scalars(select(db.Job).where(db.Job.state != "hidden", db.Job.closed.is_(False)))))
    flagged = s.scalar(select(func.count()).select_from(db.Job).where(
        db.Job.spam_level != "ok", db.Job.spam_cleared.is_(False), db.Job.state != "hidden", db.Job.closed.is_(False)))

    companies = s.scalar(select(func.count()).select_from(db.Source).where(
        db.Source.enabled, db.Source.kind.in_(boards.NAMES)))
GOOD = 65  # inside the second ring of the map
can_search = companies or keys.get(keys.SERPAPI)

unclear = [item for item in everything if item.submit_state == "unknown"]
opened = [item for item in everything if item.status == db.APPROVED and item.form_opened and not item.submit_state]
drafts = [item for item in everything if item.status == db.DRAFT and not item.submit_state]
ready = [item for item in everything if item.status == db.APPROVED and not item.submit_state]
due = [item for item in everything if item.status == db.APPLIED and item.follow_up_on and item.follow_up_on <= date.today()]
replies = mail.new_replies()
meeting = next((item for item in everything if item.status == db.INTERVIEW and not (
    (prep := interview.get(item.job_id)) and prep.notes)), None)
asked, blank = questions.unanswered(), setup.blank_details()
count = lambda *names: sum(item.status in names for item in everything)

hour = datetime.now().hour
name = ((profile.load() or {}).get("full_name") or "").split()
hello = "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"
good = [job for job in new_jobs if job.score >= GOOD]
with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
    common.head(f"{len(good)} good job{'' if len(good) == 1 else 's'} close to you" if good else "No good matches yet",
                f"{hello}{', ' + name[0].title() if name else ''}. {open_jobs} open jobs. "
                + ("The nearer the dot, the better it fits your resume." if new_jobs else "New ones appear here after the daily search."))
    if new_jobs and st.button("See the jobs", type="primary"):
        st.switch_page("jobs.py")
common.show_live_tasks()


def number(rows, one, many):
    return f"{len(rows)} {one if len(rows) == 1 else many}"


def open_interview(job_id):
    st.session_state["interview_job"] = job_id
    st.switch_page("interview_page.py")


named, dots = radar.draw(new_jobs)
off_map = open_jobs - dots
if off_map > 0:
    st.caption(f"{off_map} other open jobs are not on the map, because they match less, have no score, look suspicious, or are already prepared.")

# The single most useful thing to do now, in order of urgency.
if unclear:
    now = ("Check one application", f"Submit was pressed for {unclear[0].job.title}, but the site did not confirm it.",
           "Check it", lambda: common.open_application(unclear[0].id))
elif opened:
    now = ("Did you send this application?", f"You opened the form for {opened[0].job.title} at {opened[0].job.company}.", "Answer",
           lambda: common.open_application(opened[0].id))
elif replies:
    now = (f"Read {number(replies, 'new reply', 'new replies')}",
           f"{replies[0].application.job.company}: {replies[0].subject[:120]}", "Read it", lambda: st.switch_page("replies.py"))
elif meeting:
    now = ("Prepare for your interview", f"{meeting.job.title} at {meeting.job.company}. Likely questions are waiting for your answers.",
           "Prepare", lambda: open_interview(meeting.job_id))
elif asked:
    now = (f"Answer {number(asked, 'new question', 'new questions')}",
           "Job forms asked something your Profile does not cover. You answer once, and it is remembered.",
           "Answer", lambda: st.switch_page("questions_page.py"))
elif ready:
    now = (f"Send {number(ready, 'approved application', 'approved applications')}",
           f"{ready[0].job.title} at {ready[0].job.company} is approved and ready to go.", "Continue",
           lambda: common.open_application(ready[0].id))
elif drafts:
    now = (f"Review {number(drafts, 'application', 'applications')}",
           "Read the changed resume lines, check the answers, then approve.", "Start reviewing",
           lambda: common.open_application(drafts[0].id))
elif due:
    now = (f"Follow up on {number(due, 'application', 'applications')}",
           f"It has been a while since you applied to {due[0].job.company}.", "See the message",
           lambda: (st.session_state.update(message_first=due[0].id), common.open_application(due[0].id)))
elif new_jobs:
    now = ("Look at your best new match", f"{new_jobs[0].title} at {new_jobs[0].company}", "See jobs",
           lambda: st.switch_page("jobs.py"))
elif not can_search:
    now = ("Connect a place to find jobs", "Add a SerpApi key in Settings for the daily Google and Naukri search, or connect a "
           "company's career page.", "Open Portals", lambda: st.switch_page("connections.py"))
else:
    now = ("You are up to date", f"The next search runs at {db.get_setting('search_time')}. You can also add a job yourself.",
           "Add a job", lambda: st.switch_page("jobs.py"))
first, second = st.columns(2, gap="medium")
with first, st.container(key="next", border=True, horizontal=True, vertical_alignment="center",
                         horizontal_alignment="distribute", height="stretch"):
    st.markdown(f"### {common.plain(now[0])}\n{common.plain(now[1])}")
    if st.button(now[2], key="do_next"):
        now[3]()

with second:
    common.flow([("Open jobs", open_jobs), ("To review", len(drafts)), ("Approved", len(ready)),
                 ("Applied", count(db.APPLIED, db.INTERVIEW, db.OFFER, db.REJECTED)),
                 ("Interviews", count(db.INTERVIEW)), ("Offers", count(db.OFFER))])

left, right = st.columns([3, 2], gap="medium")
with left, st.container(key="nearest"):
    st.subheader("Nearest to you")
    if not named:
        st.info("No matches yet. They appear after the daily search.")
    for job in named:
        with st.container(border=True, key=f"card_job{job.id}"):
            st.html(common.job_html(job))
            if st.button("Open", key=f"open{job.id}"):
                st.session_state["job_from_home"] = job.id
                st.switch_page("jobs.py")

with right:
    goal, done = db.get_setting("daily_jobs"), common.applied_today()
    st.subheader("Today")
    with st.container(border=True, key="card_today"):
        st.markdown(f"**{done} of {goal}** applied")
        common.bar(done, goal)
        st.caption(common.MODES[db.get_setting("apply_mode")][0] + " is on. " +
                   ("Strong matches are sent for you." if db.get_setting("apply_mode") == db.AUTO else
                    "Nothing is sent without you."))
        st.page_link("settings.py", label="Change the number or the mode", icon=":material/tune:")
    if flagged:
        with st.container(border=True, key="card_spam"):
            st.markdown(f"**{flagged} suspicious {'post' if flagged == 1 else 'posts'}**")
            st.caption("The spam check found warning signs. They are never prepared by themselves.")
            if st.button("See why"):
                st.session_state["jobs_view"] = "Suspicious"
                st.switch_page("jobs.py")
    gaps = learning.suggestions(5)
    if gaps:
        with st.container(border=True, key="card_learn"):
            st.markdown("**Worth learning next**")
            st.caption("Suitable jobs that ask for each skill")
            for skill, jobs, _ in gaps:
                st.markdown(f"**{jobs}**  {common.plain(skill)}")
            st.page_link("learn.py", label="See how to learn them", icon=":material/school:")
    if blank:
        with st.container(border=True, key="card_blank"):
            st.markdown("**Complete your Profile**")
            st.caption("Still blank: " + ", ".join(blank) + ". Forms often ask for these.")
            st.page_link("candidate.py", label="Fill them in", icon=":material/person:")
