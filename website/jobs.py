import streamlit as st
from sqlalchemy import select

from agents import finder
from services import applications, db, job_store, learning, llm, paths, pay, profile, sorting
from services.matching import skills_in
from website import common

PAGE_SIZE = 8

arrived = st.session_state.pop("job_from_home", None)  # the job opened on Home
common.head("Jobs", "Choose a job on the list to see how it fits you.")
common.show_live_tasks()

with st.expander("Add a job you found", icon=":material/add_link:"):
    page_tab, link_tab, type_tab = st.tabs(["Paste a whole page", "Company link", "Type it in"])
    with page_tab, st.form("page", border=False):
        st.caption("For Naukri, LinkedIn, Indeed or any other site. Open the job, press Ctrl+A and Ctrl+C, then paste here. "
                   "The AI model finds the title, company and place.")
        text = st.text_area("Copied page", height=150)
        link = st.text_input("Link to the job")
        if st.form_submit_button("Add job", type="primary"):
            try:
                with st.spinner("Reading the page"):
                    _, is_new = finder.add_page_text(text, link.strip())
                common.flash("Job added" if is_new else "You already had this job, so it was updated")
                st.rerun()
            except (ValueError, llm.NotReady) as error:
                st.error(str(error))
    with link_tab, st.form("link", border=False):
        st.caption("Greenhouse, Lever and Ashby links fill in everything by themselves.")
        link = st.text_input("Job link", placeholder="https://jobs.lever.co/company/...")
        if st.form_submit_button("Add job", type="primary"):
            try:
                _, is_new = finder.add_pasted("", "", link.strip(), "")
                common.flash("Job added" if is_new else "You already had this job, so it was updated")
                st.rerun()
            except (ValueError, LookupError, RuntimeError) as error:
                st.error(str(error))
    with type_tab, st.form("typed", border=False):
        left, right = st.columns(2)
        title, company = left.text_input("Job title"), right.text_input("Company")
        location, link = left.text_input("Location"), right.text_input("Link")
        description = st.text_area("Job description", height=150)
        if st.form_submit_button("Add job", type="primary"):
            try:
                _, is_new = finder.add_pasted(title.strip(), company.strip(), link.strip(), description, location)
                common.flash("Job added" if is_new else "You already had this job, so it was updated")
                st.rerun()
            except (ValueError, LookupError, RuntimeError) as error:
                st.error(str(error))

with db.session() as s:
    jobs = list(s.scalars(select(db.Job)))
    application_ids = dict(s.execute(select(db.Application.job_id, db.Application.id)).all())


def from_the_top():
    """A new order starts at its first job."""
    st.session_state["jobs_page"] = 1
    st.session_state.pop("job_id", None)


first, second, third = st.columns([3, 2, 2])
words = first.text_input("Search", placeholder="Job ID, title, company or skill").lower().split()
site = second.selectbox("Site", ["All sites"] + sorted({link.label for job in jobs for link in job.links}))
order = third.selectbox("Sort by", list(sorting.WAYS), on_change=from_the_top)
fits = {job.id for job in job_store.fitting(jobs)}
aside = [job for job in jobs if job.id not in fits and job.state != "hidden" and not job.closed]
views = ["Open", "Saved", *(["Other roles"] if aside else []), "Suspicious", "Hidden", "Closed"]
if st.session_state.get("jobs_view") not in views:
    st.session_state.pop("jobs_view", None)
view = st.segmented_control("Show", views, default=st.session_state.pop("jobs_view", "Open"), required=True)
pay_only = st.toggle("Only jobs that state their pay")


def wanted(job):
    if view == "Hidden":
        if job.state != "hidden":
            return False
    elif job.state == "hidden" or job.closed != (view == "Closed") or view == "Saved" and job.state != "saved" \
            or view == "Suspicious" and not job.suspicious:
        return False
    if view in ("Open", "Other roles") and (job.id in fits) != (view == "Open"):
        return False
    if pay_only and not pay.show(job):
        return False
    if site != "All sites" and all(link.label != site for link in job.links):
        return False
    text = f"{job.code} {job.title} {job.company} {job.location} {job.description}".lower()
    return all(word in text for word in words)


shown = sorting.ordered([job for job in jobs if wanted(job)], order)
queued = {task.payload.get("job_id") for task in common.active_tasks() if task.kind == "prepare"}
st.caption(f"{len(shown)} job{'s' if len(shown) != 1 else ''}. "
           f"{sum(bool(pay.show(job)) for job in shown)} of them state their pay.")
if aside and view == "Open":
    st.caption(f"{len(aside)} more do not match your job titles ({', '.join(common.plain(role) for role in db.get_setting('search_queries'))}). "
               "They are under Other roles.")
elif view == "Other roles":
    st.caption("Found for your earlier job titles. Save one to keep it in your list.")
if not shown:
    st.info("No jobs for your titles yet. They appear after the next search. Start one in Portals, or change the titles in Settings."
            if view == "Open" and aside and not words and not pay_only and site == "All sites" else
            "No jobs here. Change the filters, or add a job above.")


def change(job_id, **values):
    with db.session() as s:
        for name, value in values.items():
            setattr(s.get(db.Job, job_id), name, value)


def open_details(job):
    """The chosen job, with everything that can be done with it."""
    missing = learning.missing_for(job)
    have = [skill for skill in skills_in(job.description) if skill not in missing] if profile.resume_text() else []
    st.html(common.big_job_html(job, have, missing))
    short = len(job.description) < 200
    with st.container(horizontal=True, vertical_alignment="center"):
        if job.id in application_ids:
            if st.button("Open application", key=f"open{job.id}", type="primary"):
                common.open_application(application_ids[job.id])
        elif job.id in queued:
            st.button("Being prepared", key=f"busy{job.id}", disabled=True)
        elif st.button("Prepare application", key=f"prepare{job.id}", type="primary",
                       disabled=short or not paths.get_master_file() or job.suspicious == "scam",
                       help="Tailors your resume to this job and drafts the answers. Takes a few minutes. Nothing is sent."):
            db.add_task("prepare", job_id=job.id)
            common.flash(f"{job.code} is on the list")
            st.rerun()
        for link in job.links[:3]:
            st.link_button(f"{link.label} ↗", link.url)
        with st.popover("More"):
            if job.suspicious and st.button("I checked it, this post is fine", key=f"clear{job.id}"):
                change(job.id, spam_cleared=True)
                st.rerun()
            if job.id not in application_ids and st.button("I already applied", key=f"applied{job.id}"):
                applications.track_outside(job.id)
                common.flash("Added to the Tracker as applied")
                st.rerun()
            if job.state != "saved" and st.button("Save for later", key=f"save{job.id}"):
                change(job.id, state="saved")
                st.rerun()
            if job.state != "new" and st.button("Unhide" if job.state == "hidden" else "Unsave", key=f"new{job.id}"):
                change(job.id, state="new")
                st.rerun()
            if job.state != "hidden" and st.button("Hide", key=f"hide{job.id}"):
                change(job.id, state="hidden")
                st.rerun()
    if short:
        with st.expander("Add the full description to prepare this job", icon=":material/content_paste:"):
            st.caption("This site shows only a summary here. Open the job, copy its description, and paste it below.")
            with st.form(f"text{job.id}", border=False):
                text = st.text_area("Job description", height=140)
                if st.form_submit_button("Save description"):
                    try:
                        job_store.add_description(job.id, text)
                        common.flash("Description added, and the job was scored again")
                        st.rerun()
                    except ValueError as error:
                        st.error(str(error))
    with st.expander("Pay, score and description"):
        common.pay_details(job, jobs)
        st.caption("  \n".join("• " + common.plain(reason) for reason in job.score_reasons))
        st.text(job.description or "No description was given.")


if shown:
    order_of = {job.id: index for index, job in enumerate(shown)}
    pages = -(-len(shown) // PAGE_SIZE)
    if arrived in order_of:  # opened from Home, so turn to the page that has this job
        st.session_state["job_id"], st.session_state["jobs_page"] = arrived, order_of[arrived] // PAGE_SIZE + 1
        st.session_state["job_tapped"] = True
    number = min(st.session_state.get("jobs_page", 1), pages)
    if st.session_state.get("job_id") not in order_of:
        st.session_state["job_id"] = shown[(number - 1) * PAGE_SIZE].id
    chosen = shown[order_of[st.session_state["job_id"]]]

    def choose(job_id):
        st.session_state.update(job_id=job_id, job_tapped=True)

    detail = sorting.WAYS[order][1]  # what the list is sorted by, when it is not on the row already
    rows, details = st.columns([5, 7], gap="medium")
    with rows:
        for job in shown[(number - 1) * PAGE_SIZE:number * PAGE_SIZE]:
            place = ", ".join(filter(None, [job.company, job.location.split(",")[0], detail and detail(job)]))
            marks = [text for text, true in (("new", not job.closed and job_store.is_fresh(job)), ("check this post", job.suspicious),
                                             ("prepared", job.id in application_ids)) if true]
            st.button(f"*{'?' if job.score is None else job.score}* **{common.plain(job.title)}**  \n{common.plain(place)}"
                      + (f" ({', '.join(marks)})" if marks else ""), key=f"row_{job.id}", width="stretch",
                      type="primary" if job.id == chosen.id else "secondary", on_click=choose, args=(job.id,))
        if pages > 1:
            st.number_input(f"Page (1 to {pages})", 1, pages, number, key="jobs_page")
    with details, st.container(border=True, key="card_details"):
        open_details(chosen)
    if st.session_state.pop("job_tapped", False):
        # On a phone the details are below the list, so go there after a tap.
        st.html(f"<script>/* {chosen.id} */if(innerWidth<=640)document.querySelector('.st-key-card_details')?.scrollIntoView()</script>",
                unsafe_allow_javascript=True)
