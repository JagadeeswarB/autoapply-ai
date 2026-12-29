from datetime import timedelta

import streamlit as st
from sqlalchemy import select

from agents import tailor
from services import applications, autopilot, boards_rules, db, designs, learning, outreach, paths, profile
from website import common

common.head("Applications", "Review the resume made for each job, check the answers, approve, and apply.")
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
names = {item.id: f"{item.job.code}  {item.job.title} at {item.job.company} ({item.status})" for item in rows}
chosen = st.session_state.get("application_id")
picked = st.selectbox("Application", ids, index=ids.index(chosen) if chosen in ids else 0, format_func=names.get)
st.session_state["application_id"] = picked

with db.session() as s:
    application = s.get(db.Application, picked)
    events = [(event.at, event.text) for event in application.events]
    sources = {source.id: source for source in s.scalars(select(db.Source))}
    all_jobs = list(s.scalars(select(db.Job)))
    waiting_for = autopilot.blockers(s, application)
mode = db.get_setting("apply_mode")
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


with st.container(border=True, key="card_job"):
    st.html(common.job_html(job, common.spam_html(job)))
    with st.container(horizontal=True):
        st.badge(application.status, color=common.STATUS_COLOURS[application.status])
        if job.closed:
            st.badge("Closed on the company's page", color="red")
    position = 4 if sent else 2 if approved else 0
    common.steps(["Review the resume", "Check the answers", "Apply", "Record it"], position)
if application.status == db.APPROVED and not approved:
    st.error("The resume file changed after you approved it, so the approval no longer counts. Review it again.")

if application.submit_state == "unknown":
    with st.container(border=True, key="card_unknown"):
        st.markdown("**Was this one sent?** The website pressed Submit, but the site did not confirm it. Look for a "
                    "confirmation email, or open the job. It is never submitted a second time by itself.")
        picture = paths.JOBS_DIR.parent / "proof" / f"{job.code}.png"
        if picture.exists():
            with st.expander("What the page showed"):
                st.image(picture.read_bytes())
        with st.container(horizontal=True):
            if st.button("Yes, it was sent", type="primary"):
                attempt(lambda: applications.settle_submit(picked, True), "Moved to Applied")
            if st.button("No, it was not sent"):
                attempt(lambda: applications.settle_submit(picked, False), "You can apply yourself now")

if approved and application.form_opened and not application.submit_state and not fill_task:
    with st.container(border=True, key="card_opened"):
        st.markdown(f"**Did you send this one?** You opened its form on {application.form_opened:%d %b at %H:%M}, and no confirmation "
                    "was seen yet.")
        with st.container(horizontal=True):
            if st.button("Yes, I applied", type="primary"):
                attempt(lambda: applications.set_status(picked, db.APPLIED, "Said by you"), "Moved to Applied")
            if st.button("Not yet"):
                attempt(lambda: applications.not_sent_yet(picked), "It stays approved")
if application.status == db.APPLIED and application.proof.startswith(applications.SEEN):
    with st.container(border=True, key="card_seen"):
        st.markdown(f"**Marked as applied by itself.** Reason: {common.plain(application.proof.removeprefix(applications.SEEN))}")
        if st.button("That is wrong, it was not sent"):
            attempt(lambda: applications.set_status(picked, db.DRAFT), "Moved back to review")

if application.status == db.APPLIED:
    with st.container(border=True, key="card_after"):
        st.markdown("**While you wait**")
        st.caption("Ask someone there for a referral, and get ready for the first call. The Messages tab has the text.")
        with st.container(horizontal=True):
            if st.button("See the likely interview rounds", type="primary"):
                st.session_state["interview_job"] = job.id
                st.switch_page("interview_page.py")
            if job.closed is False and application.follow_up_on:
                st.caption(f"Follow up on {application.follow_up_on:%d %b}")

NAMES = ["Resume", "Design", "Cover letter", "Answers", "Messages", "Job", "History"]
first_tab = "Messages" if st.session_state.get("message_first") == picked else "Resume"
review, design_tab, letter_tab, answers_tab, message_tab, job_tab, history = st.tabs(NAMES, default=first_tab)

with review:
    if not resume:
        st.info("No resume is linked to this application.")
    else:
        for problem in report.get("problems", []):
            st.error(problem)
        if report.get("uploaded"):
            st.info("This is the version you uploaded. Your own edits were not fact-checked.")
        missing = learning.missing_for(job)
        if missing:
            st.html(common.chips((), missing[:10]))
            st.caption("This job asks for these, and your resume does not show them. They were not added. "
                       "The Learn page shows where to start.")
        for note in report.get("notes", []):
            st.caption(common.plain(note))
        accepted = [(index, item) for index, item in enumerate(report.get("changes", [])) if item["accepted"]]
        refused = [item for item in report.get("changes", []) if not item["accepted"]]
        st.markdown(f"#### Changes to read ({len(accepted)})")
        at = min(st.session_state.get(f"line{picked}", 0), len(accepted))

        def go(to):
            st.session_state[f"line{picked}"] = to

        if accepted:
            with st.container(border=True, key="card_change"):
                st.html(common.line_html(accepted, at))
                with st.container(horizontal=True):
                    if at < len(accepted):
                        index = accepted[at][0]
                        st.button("Keep new wording", type="primary", key=f"keep{index}", on_click=go, args=(at + 1,))
                        if not sent and not report.get("uploaded") and st.button("Use my original line", key=f"restore{index}"):
                            def restore():
                                name, new_report = tailor.restore_line(resume.file, report, index)
                                applications.use_resume(picked, name, new_report, "line restored")
                            attempt(restore, "Your original line is back")
                    if at:
                        st.button("Back" if at < len(accepted) else "Read them again", key="line_back", type="tertiary",
                                  on_click=go, args=(at - 1 if at < len(accepted) else 0,))
            with st.expander("See all changed lines together"):
                for _, change in accepted:
                    st.caption(change["section"].capitalize())
                    st.text("Yours: " + change["before"])
                    st.text("New:   " + change["after"])
        if refused:
            with st.expander(f"Kept as you wrote them ({len(refused)})"):
                for change in refused:
                    st.text("Yours:     " + change["before"])
                    st.text("Suggested: " + (change["after"] or "none"))
                    st.caption("Reason: " + common.plain("; ".join(change["problems"])))
        path = applications.resume_path(resume)
        if path.exists():
            st.download_button("Download this Word file", path.read_bytes(), resume.file, icon=":material/download:",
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

with design_tab:
    path = applications.resume_path(resume)
    if not path or not path.exists():
        st.info("Make a resume first.")
    else:
        options = ["", *designs.DESIGNS]
        design = st.segmented_control("Send it as", options, default=application.design, required=True, disabled=sent,
                                      key=f"design{picked}_{application.design}",
                                      format_func=lambda item: designs.DESIGNS.get(item, "Word file"))
        st.caption(designs.ABOUT[design])
        if design != application.design:
            attempt(lambda: applications.set_design(picked, design), "Design changed")
        if design:
            try:
                with st.spinner("Making the PDF"):
                    pdf = designs.resume_pdf(path, design)
                st.download_button("Download this PDF", pdf.read_bytes(), f"{path.stem}.pdf", icon=":material/download:",
                                   type="primary", on_click="ignore")
                with st.expander("Preview"):
                    for page in designs.pictures(pdf):
                        st.image(page)
            except (ValueError, OSError) as error:
                st.error(str(error))

with letter_tab:
    letter = applications.letter_of(application)
    writing = any(task.kind == "letter" and task.payload.get("application_id") == picked for task in common.active_tasks())
    st.caption("Written from lines of your resume, and each sentence is checked against its line. Read it before you use it. "
               "Any change cancels an earlier approval.")
    with st.form("letter", border=False):
        text = st.text_area("Cover letter", letter, height=380, key=f"letter{picked}_{application.updated.timestamp()}", disabled=sent)
        if st.form_submit_button("Save letter", disabled=sent):
            values = [text if item["question"] == applications.LETTER else item["answer"] for item in application.answers]
            if letter or any(item["question"] == applications.LETTER for item in application.answers):
                attempt(lambda: applications.save_answers(picked, values), "Letter saved")
            else:
                attempt(lambda: applications.set_letter(picked, text), "Letter saved")
    with st.container(horizontal=True):
        if not sent and st.button("Being written" if writing else "Write a new letter", disabled=writing, icon=":material/edit_note:",
                                  help="This replaces the letter above."):
            db.add_task("letter", application_id=picked)
            st.rerun()
        if letter:
            details = {item["field"]: item["answer"] for item in application.answers if item.get("field")}
            details = {**(profile.load() or {}), **{name: value for name, value in details.items() if value}}
            try:
                ending = "pdf" if application.design else "docx"
                st.download_button(f"Download as {'PDF' if application.design else 'Word'}",
                                   designs.letter_file(letter, details, application.design),
                                   f"{job.code}_Cover_letter.{ending}", icon=":material/download:", on_click="ignore")
            except (ValueError, OSError) as error:
                st.error(str(error))
    st.caption("It uses the same design as your resume. Choose that in the Design tab.")

with answers_tab:
    if not application.answers:
        st.info("No answers were prepared for this application.")
    else:
        st.caption("Drafted from your Profile and saved answers. Blank ones are for you, because nothing is guessed. "
                   "A new answer is remembered for other forms. A change cancels an earlier approval.")
        with st.form("answers", border=False):
            values = []
            for index, item in enumerate(application.answers):
                if item["question"] == applications.LETTER:
                    values.append(item["answer"])  # edited in its own tab
                    continue
                label = common.plain(item["question"]) + (" (required)" if item["required"] else "")
                key = f"answer{picked}_{index}_{application.updated.timestamp()}"
                if item["choices"]:
                    options = [""] + item["choices"]
                    if item["answer"] not in options:
                        options.append(item["answer"])
                    values.append(st.selectbox(label, options, options.index(item["answer"]), key=key, disabled=sent))
                elif len(item["question"]) > 90:
                    values.append(st.text_area(label, item["answer"], key=key, height=200, disabled=sent))
                else:
                    values.append(st.text_input(label, item["answer"], key=key, disabled=sent))
            if st.form_submit_button("Save answers", disabled=sent):
                attempt(lambda: applications.save_answers(picked, values), "Answers saved")

with message_tab:
    st.caption("Drafts from your Profile and one line of your resume. Fill in the [blanks], read it, and send it yourself. The website sends nothing.")
    kinds = list(outreach.KINDS)
    kind = st.selectbox("Message", kinds, kinds.index(outreach.best_kind(application)), format_func=outreach.KINDS.get, key=f"kind{picked}")
    st.caption(outreach.WHEN[kind])
    st.code(outreach.write(kind, application), language=None, wrap_lines=True)
    with st.container(horizontal=True):
        if kind in ("referral", "recruiter"):
            st.link_button("Find people on LinkedIn ↗", outreach.people_link(job), help="Opens LinkedIn's own search. You choose whom to write to.")
        if st.button("I sent it"):
            attempt(lambda: outreach.mark_sent(picked, kind), "Noted in the history")

with job_tab:
    common.pay_details(job, all_jobs)
    st.markdown("**Match**")
    st.caption("  \n".join("• " + common.plain(reason) for reason in job.score_reasons))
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
elif application.submit_state:
    st.caption("Answer the question above first.")
else:
    form_link = boards_rules.form_link(job)
    by_hand = bool(form_link and form_link.source_id in sources and sources[form_link.source_id].mode == "manual")
    can_fill = form_link and not by_hand and mode != db.MANUAL
    if mode == db.AUTO and not waiting_for:
        due = application.updated + timedelta(minutes=autopilot.WAIT_MINUTES)
        since = db.get_setting("auto_since")
        if since and application.created.isoformat() >= since:
            st.info(f"Auto apply may send this after {due:%H:%M}, within your daily number. Any edit starts the wait again.",
                    icon=":material/schedule_send:")
            if st.button("Do not send this one automatically"):
                applications.set_hold(picked, True, "You stopped Auto apply for this one")
                st.rerun()
        else:
            st.caption("Prepared before you turned on Auto apply, so it waits for you.")
    elif mode == db.AUTO:
        st.info("Auto apply leaves this one to you: " + common.plain("; ".join(waiting_for)) + ".")

    if not approved:
        blank = [item["question"] for item in application.answers if item["required"] and not item["answer"]]
        if blank:
            st.warning("Required and still blank: " + common.plain("; ".join(blank)))
        st.caption("Approving covers this exact resume and these exact answers. It does not send anything by itself."
                   if mode != db.AUTO else "Approving covers this exact resume and these exact answers.")
        blocked = not stamp or bool(report.get("problems"))
        with st.container(horizontal=True):
            if can_fill and st.button("Approve and fill in the form", type="primary", disabled=blocked):
                def approve_and_fill():
                    applications.approve(picked, stamp)
                    db.add_task("fill", application_id=picked)
                attempt(approve_and_fill, "Approved. The form window will open on the computer")
            if st.button("Approve this application", type="secondary" if can_fill else "primary", disabled=blocked):
                attempt(lambda: applications.approve(picked, stamp), "Approved")
    else:
        if fill_task:
            st.info(common.plain(fill_task.progress))
        elif can_fill:
            st.write("The form opens in a window on the computer and gets filled in. Attaching your resume there already "
                     "sends the file to that site. You check everything and press Submit yourself.")
            if st.button("Fill in the form", type="primary"):
                db.add_task("fill", application_id=picked)
                common.flash("The form window will open on the computer")
                st.rerun()
        elif form_link and mode == db.MANUAL:
            st.caption("This company's form can be filled in for you. Choose Semi apply in Settings to use that.")
        st.markdown("#### Apply")
        st.write("Open the job, attach the downloaded resume, copy your answers, and press Apply there. With the browser extension "
                 "from the Portals page, one button fills in most of the form.")
        with st.container(horizontal=True):
            for link in job.links[:6]:
                st.link_button(f"{link.label} ↗", link.url, on_click=applications.form_opened, args=(picked,))
            if not job.links:
                st.caption("No link was saved for this job. Search for it by title and company.")
        with st.expander("Copy your answers"):
            for item in application.answers:
                if item["answer"]:
                    st.caption("Cover letter" if item["question"] == applications.LETTER else common.plain(item["question"]))
                    st.code(item["answer"], language=None, wrap_lines=True)
        st.markdown("#### Record it")
        proof = st.text_input("Confirmation number or link (optional)")
        with st.container(horizontal=True):
            if st.button("I have applied", type="primary"):
                attempt(lambda: applications.set_status(picked, db.APPLIED, proof), "Moved to Applied")
            if st.button("Cancel my approval"):
                attempt(lambda: applications.cancel_approval(picked), "Approval cancelled")
