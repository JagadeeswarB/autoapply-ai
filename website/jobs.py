import streamlit as st
from sqlalchemy import select

from agents import finder
from services import applications, db, job_store, paths
from website import common

PAGE_SIZE = 15

st.title("Jobs")
common.show_live_tasks()

with st.expander("Add a job by pasting its link", icon=":material/add_link:"):
    st.caption("Greenhouse, Lever and Ashby links fill in the rest by themselves. For LinkedIn, Naukri, Indeed and "
               "other sites, also paste the title, company and description.")
    with st.form("paste", border=False):
        link = st.text_input("Job link")
        left, right = st.columns(2)
        title, company = left.text_input("Job title"), right.text_input("Company")
        location = st.text_input("Location")
        description = st.text_area("Job description", height=160)
        if st.form_submit_button("Add job", type="primary"):
            try:
                job_id, is_new = finder.add_pasted(title.strip(), company.strip(), link.strip(), description, location)
                common.flash("Job added" if is_new else "You already had this job, so it was updated")
                st.rerun()
            except (ValueError, LookupError, RuntimeError) as error:
                st.error(str(error))

with db.session() as s:
    jobs = list(s.scalars(select(db.Job)))
    application_ids = dict(s.execute(select(db.Application.job_id, db.Application.id)).all())

first, second, third = st.columns([3, 2, 2])
words = first.text_input("Search", placeholder="Title, company or skill").lower().split()
sites = sorted({link.label for job in jobs for link in job.links})
site = second.selectbox("Site", ["All sites"] + sites)
order = third.selectbox("Sort by", ["Best match", "Newest"])
view = st.segmented_control("Show", ["Open", "Saved", "Hidden", "Closed"], default="Open", required=True)


def wanted(job):
    if view == "Hidden":
        if job.state != "hidden":
            return False
    elif job.state == "hidden" or job.closed != (view == "Closed") or view == "Saved" and job.state != "saved":
        return False
    if site != "All sites" and all(link.label != site for link in job.links):
        return False
    text = f"{job.title} {job.company} {job.location} {job.description}".lower()
    return all(word in text for word in words)


shown = [job for job in jobs if wanted(job)]
shown.sort(key=lambda job: (job.score or 0, job.first_seen) if order == "Best match" else (job.first_seen, job.score or 0),
           reverse=True)
queued = {task.payload.get("job_id") for task in common.active_tasks() if task.kind == "prepare"}
st.caption(f"{len(shown)} job{'s' if len(shown) != 1 else ''}")
if not shown:
    st.info("No jobs here. Change the filters, or add a job above.")


def set_state(job_id, state):
    with db.session() as s:
        s.get(db.Job, job_id).state = state


pages = max(1, -(-len(shown) // PAGE_SIZE))
number = st.session_state.get("jobs_page", 1)
number = min(number, pages)
for job in shown[(number - 1) * PAGE_SIZE:number * PAGE_SIZE]:
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(f"**{common.plain(job.title)}**")
            common.score_badge(job.score)
        facts = [job.company, job.location, job.employment_type, job.salary, f"Posted {job.posted}" if job.posted else ""]
        st.caption(common.plain(" · ".join(fact for fact in facts if fact)))
        st.caption("  \n".join("• " + common.plain(reason) for reason in job.score_reasons))
        with st.expander("Job description"):
            st.text(job.description or "No description was given.")
        with st.container(horizontal=True):
            if job.id in application_ids:
                if st.button("Open application", key=f"open{job.id}", type="primary"):
                    common.open_application(application_ids[job.id])
            elif job.id in queued:
                st.button("Being prepared", key=f"busy{job.id}", disabled=True)
            else:
                if st.button("Prepare application", key=f"prepare{job.id}", type="primary",
                             disabled=len(job.description) < 80 or not paths.get_master_file(),
                             help="Tailors your resume and drafts the answers. Takes a few minutes. Nothing is sent."):
                    db.add_task("prepare", job_id=job.id)
                    common.flash("Added to the worker's list")
                    st.rerun()
                if st.button("I already applied", key=f"applied{job.id}"):
                    applications.track_outside(job.id)
                    common.flash("Added to the Tracker as applied")
                    st.rerun()
            if job.state != "saved" and st.button("Save", key=f"save{job.id}"):
                set_state(job.id, "saved")
                st.rerun()
            if job.state != "new" and st.button("Unhide" if job.state == "hidden" else "Unsave", key=f"new{job.id}"):
                set_state(job.id, "new")
                st.rerun()
            if job.state != "hidden" and st.button("Hide", key=f"hide{job.id}"):
                set_state(job.id, "hidden")
                st.rerun()
        if job.links:
            with st.container(horizontal=True):
                for link in job.links[:6]:
                    st.link_button(f"{link.label} ↗", link.url)
        else:
            st.caption("No link was saved for this job. The first dashboard did not keep links.")
if pages > 1:
    st.number_input(f"Page (1 to {pages})", 1, pages, number, key="jobs_page")
