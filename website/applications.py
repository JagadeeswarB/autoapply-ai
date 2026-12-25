import streamlit as st
from sqlalchemy import select

from agents import filler, preparer, tailor
from services import applications, db
from website import common

st.title("Applications")
common.show_live_tasks()

with db.session() as s:
    everything = list(s.scalars(select(db.Application).order_by(db.Application.updated.desc())))
rows = [item for item in everything if item.status in (db.DRAFT, db.APPROVED)] + \
       [item for item in everything if item.status not in (db.DRAFT, db.APPROVED)]
if not rows:
    st.info("Nothing is prepared yet. Choose Prepare application on a job.")
    st.page_link("jobs.py", label="Go to Jobs", icon=":material/work:")
    st.stop()

ids = [item.id for item in rows]
names = {item.id: f"{item.job.title} at {item.job.company} ({item.status})" for item in rows}
chosen = st.session_state.get("application_id")
picked = st.selectbox("Application", ids, index=ids.index(chosen) if chosen in ids else 0, format_func=names.get)
st.session_state["application_id"] = picked

with db.session() as s:
    application = s.get(db.Application, picked)
    events = [(event.at, event.text) for event in application.events]
    sources = {source.id: source for source in s.scalars(select(db.Source))}
job, resume = application.job, application.resume
report = resume.report if resume else {}
sent = application.status in applications.CLOSED_FOR_EDITS
approved = applications.is_approved(application)
stamp = applications.fingerprint(application)
fill_task = next((task for task in common.active_tasks()
                  if task.kind == "fill" and task.payload.get("application_id") == picked), None)


def attempt(action, message):
    """Run a change, then reload the page or show why it was refused."""
    try:
        action()
    except (ValueError, OSError) as error:
        st.error(str(error))
        return
    common.flash(message)
    st.rerun()


st.subheader(common.plain(f"{job.title}, {job.company}"))
with st.container(horizontal=True):
    st.badge(application.status, color=common.STATUS_COLOURS[application.status])
    common.score_badge(job.score)
    if job.closed:
        st.badge("Closed on the company's page", color="red")
if application.status == db.APPROVED and not approved:
    st.error("The resume file changed after you approved it, so the approval no longer counts. Review it again.")

review, answers_tab, job_tab, history = st.tabs(["Resume", "Answers", "Job", "History"])

with review:
    if not resume:
        st.info("No resume is linked to this application.")
    else:
        for problem in report.get("problems", []):
            st.error(problem)
        if report.get("uploaded"):
            st.info("This is the version you uploaded. Your own edits were not fact-checked.")
        match = report.get("match")
        if match:
            missing = match["required_skills"]["missing"] + match["preferred_skills"]["missing"]
            if match["score"] is not None:
                st.write(f"**Job keywords found in your resume:** {match['score']}%")
            if missing:
                st.write("**Asked for, but not in your resume:** " + common.plain(", ".join(missing)))
        for note in report.get("notes", []):
            st.caption(common.plain(note))
        accepted = [(index, item) for index, item in enumerate(report.get("changes", [])) if item["accepted"]]
        refused = [item for item in report.get("changes", []) if not item["accepted"]]
        st.markdown(f"#### Changes to read ({len(accepted)})")
        for index, change in accepted:
            with st.container(border=True):
                st.caption(change["section"].capitalize())
                before, after = st.columns(2)
                before.caption("Your original")
                before.text(change["before"])
                after.caption("New wording")
                after.text(change["after"])
                if not sent and not report.get("uploaded") and st.button("Use my original line", key=f"restore{index}"):
                    def restore(index=index):
                        name, new_report = tailor.restore_line(resume.file, report, index)
                        applications.use_resume(picked, name, new_report, "line restored")
                    attempt(restore, "Your original line is back")
        if refused:
            with st.expander(f"Kept as you wrote them ({len(refused)})"):
                for change in refused:
                    st.text("Yours:     " + change["before"])
                    st.text("Suggested: " + (change["after"] or "none"))
                    st.caption("Reason: " + common.plain("; ".join(change["problems"])))
        path = applications.resume_path(resume)
        if path.exists():
            st.download_button("Download this resume", path.read_bytes(), resume.file, icon=":material/download:",
                               on_click="ignore")
        else:
            st.error("The resume file is missing from the generated_resumes folder.")
        if not sent:
            with st.expander("Use a version I edited in Word"):
                upload = st.file_uploader("Word file", type=["docx"])
                if upload and st.button("Use this file"):
                    def replace():
                        name, new_report = tailor.save_upload(upload.getvalue(), resume.file, report)
                        applications.use_resume(picked, name, new_report, "uploaded")
                    attempt(replace, "Your version is in use")

with answers_tab:
    if not application.answers:
        st.info("No answers were prepared for this application.")
    else:
        st.caption("Drafted from your Profile. Blank ones are for you, because nothing is guessed. "
                   "A change cancels an earlier approval.")
        with st.form("answers", border=False):
            values = []
            for index, item in enumerate(application.answers):
                label = common.plain(item["question"]) + (" (required)" if item["required"] else "")
                key = f"answer{picked}_{index}_{application.updated.timestamp()}"
                if item["choices"]:
                    options = [""] + item["choices"]
                    if item["answer"] not in options:
                        options.append(item["answer"])
                    values.append(st.selectbox(label, options, options.index(item["answer"]), key=key, disabled=sent))
                elif item["question"] == "Cover note" or len(item["question"]) > 90:
                    values.append(st.text_area(label, item["answer"], key=key, height=200, disabled=sent))
                else:
                    values.append(st.text_input(label, item["answer"], key=key, disabled=sent))
            if st.form_submit_button("Save answers", disabled=sent):
                attempt(lambda: applications.save_answers(picked, values), "Answers saved")

with job_tab:
    for reason in job.score_reasons:
        st.caption("• " + common.plain(reason))
    st.text(job.description)

with history:
    for at, text in reversed(events):
        st.write(f"{at:%d %b %Y, %H:%M}  \n{common.plain(text)}")
    if application.proof:
        st.write("**Proof of submission:** " + common.plain(application.proof))

st.divider()
if sent:
    st.success(f"Applied on {application.applied_on:%d %b %Y}. Follow it in the Tracker."
               if application.applied_on else "This application is closed.")
elif not approved:
    st.markdown("#### Step 1: approve")
    blank = [item["question"] for item in application.answers if item["required"] and not item["answer"]]
    if blank:
        st.warning("Required and still blank: " + common.plain("; ".join(blank)))
    st.caption("Approving covers this exact resume and these exact answers. It does not send anything by itself.")
    if st.button("Approve this application", type="primary", disabled=not stamp or bool(report.get("problems"))):
        attempt(lambda: applications.approve(picked, stamp), "Approved")
else:
    st.markdown("#### Step 2: apply")
    form_link = next((link for link in job.links if link.kind in filler.HOSTS and link.source_id in sources
                      and sources[link.source_id].mode == "fill"), None)
    if fill_task:
        st.info(common.plain(fill_task.progress))
    elif form_link:
        st.write("The form opens in a window on the computer and gets filled in. Attaching your resume there already "
                 "sends the file to that site. You check everything and press Submit yourself.")
        if st.button("Fill in the form", type="primary"):
            db.add_task("fill", application_id=picked)
            common.flash("The form window will open on the computer")
            st.rerun()
    st.write("Open the job, attach the downloaded resume, copy your answers, and press Apply there.")
    with st.container(horizontal=True):
        for link in job.links[:6]:
            st.link_button(f"{link.label} ↗", link.url)
        if not job.links:
            st.caption("No link was saved for this job. Search for it by title and company.")
    with st.expander("Copy your answers"):
        for item in application.answers:
            if item["answer"]:
                st.caption(common.plain(item["question"]))
                st.code(item["answer"], language=None, wrap_lines=True)
    st.markdown("#### Step 3: record it")
    proof = st.text_input("Confirmation number or link (optional)")
    with st.container(horizontal=True):
        if st.button("I have applied", type="primary"):
            attempt(lambda: applications.set_status(picked, db.APPLIED, proof), "Moved to Applied")
        if st.button("Cancel my approval"):
            attempt(lambda: applications.cancel_approval(picked), "Approval cancelled")
