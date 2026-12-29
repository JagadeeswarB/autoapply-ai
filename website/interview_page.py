import streamlit as st
from sqlalchemy import select

from services import db, interview, learning, rounds
from website import common

common.head("Interview", "Likely rounds and questions for each job, with examples from your own resume. Practise your answers aloud.")
common.show_live_tasks()

with db.session() as s:
    rows = list(s.scalars(select(db.Application).order_by(db.Application.updated.desc())))
    ready = set(s.scalars(select(db.InterviewPrep.job_id)))
rows = [item for item in rows if item.status not in (db.REJECTED, db.WITHDRAWN)]
if not rows:
    st.info("Questions are prepared for jobs you apply to. Prepare an application first.")
    st.page_link("jobs.py", label="Go to Jobs", icon=":material/work:")
    st.stop()

# Jobs with an interview come first.
rows.sort(key=lambda item: (item.status != db.INTERVIEW, item.job_id not in ready))
ids = [item.job_id for item in rows]
names = {item.job_id: f"{item.job.code}  {item.job.title} at {item.job.company} ({item.status})" for item in rows}
chosen = st.session_state.get("interview_job")
picked = st.selectbox("Job", ids, ids.index(chosen) if chosen in ids else 0, format_func=names.get)
st.session_state["interview_job"] = picked
job = next(item.job for item in rows if item.job_id == picked)
prep = interview.get(picked)
busy = any(task.kind == "interview" and task.payload.get("job_id") == picked for task in common.active_tasks())


def make(label, kind="primary"):
    if st.button("Being written" if busy else label, type=kind, disabled=busy):
        db.add_task("interview", job_id=picked)
        st.rerun()


def show_rounds():
    """What pages say about this company, kept apart from what is usual for the role."""
    st.subheader("The rounds")
    found, guide = rounds.reported(job), rounds.typical(job)
    looking = any(task.kind == "rounds" and task.payload.get("job_id") == picked for task in common.active_tasks())
    with st.container(border=True, key="card_reported"):
        st.markdown(f"**Reported for {common.plain(job.company)}**")
        if found and found.pages:
            named = ", ".join(f"{label} ({count})" for label, count in rounds.mentions(found.pages))
            counts = sorted({page["count"] for page in found.pages if page["count"]})
            if named:
                st.markdown(f"Rounds named, with the number of pages: {named}")
            if counts:
                st.markdown(f"Number of rounds they mention: {', '.join(map(str, counts))}")
            for page in found.pages:
                st.markdown(f"[{common.plain(page['title'])}]({page['url'].replace(')', '%29').replace(' ', '%20')})  \n"
                            f"{common.plain(page['site'])}, {common.plain(page['date']) or 'date not shown'}")
                st.caption(common.plain(page["text"]))
            searched = found.pages[0].get("searched", "").title()
            st.caption(f"From Google results{' for ' + common.plain(searched) if searched else ''} on {found.at:%d %b %Y}. They may be about another role, city or year. Open a link to read more.")
        elif found:
            st.write(f"Nothing about interviews at this company was found on {found.at:%d %b %Y}. Use the typical rounds below, and ask the recruiter.")
        elif rounds.can_look_up(job):
            st.write("Not looked up yet.")
        else:
            st.write("This cannot be looked up, because the post hides the company's name or there is no SerpApi key in Settings.")
        name = ""
        if rounds.can_look_up(job):
            name = st.text_input("Company name to search for", job.company, max_chars=80, key=f"rounds_name{picked}",
                                 help="Use the best known name, such as Amazon instead of Amazon Science.")
        with st.container(horizontal=True, vertical_alignment="center"):
            if rounds.can_look_up(job) and st.button("Looking" if looking else "Look again" if found else "Look it up", disabled=looking,
                                                    help="Uses one of your monthly searches."):
                db.add_task("rounds", job_id=picked, asked=True, name=name)
                st.rerun()
            st.link_button("Search on Google yourself ↗", rounds.google_link(job))
    with st.expander(f"Typical rounds for {guide['name']}", expanded=not (found and found.pages), icon=":material/format_list_numbered:"):
        for number, item in enumerate(guide["rounds"], 1):
            time = f" ({item['time']})" if item["time"] else ""
            st.markdown(f"**{number}. {item['name']}**{time}  \n{item['asks']}  \nPrepare: {item['prepare']}")
        st.caption(f"{guide['extra']} This is usual for the role, not known for this company. Source: [{guide['source']}]({guide['url']})"
                   + (f", {guide['date']}." if guide["date"] else "."))


show_rounds()
if prep is None:
    with st.container(border=True, key="card_start"):
        st.markdown(f"**No questions yet for {common.plain(job.title)}**")
        st.write("The interview coach reads the job and your resume, and writes likely questions. It starts by itself when an "
                 "application moves to Applied or Interview.")
        make("Prepare questions")
    st.stop()

st.page_link("mock_page.py", label="Practise these questions aloud in a mock interview", icon=":material/mic:")
st.subheader("The questions")
done = sum(bool(prep.notes.get(item["question"])) for item in prep.questions)
st.markdown(f"**{done} of {len(prep.questions)}** answers written")
common.bar(done, len(prep.questions))
for kind in ("standard", "experience", "technical", "gap"):
    group = [item for item in prep.questions if item["kind"] == kind]
    if group:
        st.subheader({"gap": "Skills your resume does not show"}.get(kind, interview.KINDS[kind]))
    for item in group:
        note = prep.notes.get(item["question"], "")
        key = f"{picked}_{abs(hash(item['question']))}"
        with st.expander(common.plain(item["question"]), icon=":material/check_circle:" if note else ":material/radio_button_unchecked:"):
            for point in item["points"]:
                st.markdown("- " + common.plain(point))
            if item["example"]:
                st.caption("From your resume" if kind in ("technical", "experience") else "For your answer")
                st.text(item["example"])
            with st.form(f"note{key}", border=False):
                text = st.text_area("Your answer in short", note, height=110)
                if st.form_submit_button("Save"):
                    interview.save_note(picked, item["question"], text)
                    common.flash("Answer saved")
                    st.rerun()

st.subheader("Ask them")
st.markdown("\n".join("- " + question for question in interview.ASK_THEM))
missing = learning.missing_for(job)
if missing:
    st.page_link("learn.py", label="Study a missing skill before the interview", icon=":material/school:")
st.divider()
with st.container(horizontal=True):
    st.download_button("Download everything", interview.as_text(job, prep).encode("utf-8-sig"), f"{job.code}_interview.txt",
                       icon=":material/download:", on_click="ignore")
    make("Write new questions", "secondary")
st.caption("Questions and advice come from the AI model, so they are guesses. Use a point only if it is true for you. New questions keep the answers you wrote to the same question.")
