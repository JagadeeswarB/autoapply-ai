import streamlit as st

from services import db, learning
from website import common

common.head("Learn", "These skills appear in jobs that otherwise suit you, but not in your resume. "
                     "Learning the ones at the top opens the most jobs.")
common.show_live_tasks()
planning = {task.payload.get("skill") for task in common.active_tasks() if task.kind == "learn"}


def plan(row):
    for index, step in enumerate(row.plan, 1):
        st.markdown(f"**{index}. {common.plain(step['title'])}**  \n{common.plain(step['practice'])}")


chosen = learning.chosen()
if chosen:
    st.subheader("Your plan")
for row in chosen:
    with st.container(border=True, key=f"card_plan_{abs(hash(row.skill))}"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(f"**{common.plain(row.skill)}**")
            st.badge("Learned" if row.state == "learned" else "Learning", color="green" if row.state == "learned" else "orange")
        if row.state == "learned":
            st.caption("If you can explain it in an interview, add it to your master resume and upload it on the Profile page. "
                       "The website never adds it for you.")
        if row.plan:
            with st.expander("Study plan", expanded=row.state != "learned"):
                plan(row)
                st.caption("Written by the AI model. Check important points in the official guide.")
        label, address = learning.link(row.skill)
        with st.container(horizontal=True):
            st.link_button(f"{label} ↗", address)
            if row.state != "learned":
                if st.button("I have learned it", key=f"done{row.skill}"):
                    learning.set_state(row.skill, "learned")
                    st.rerun()
                if st.button("Being planned" if row.skill in planning else "Make a new plan" if row.plan else "Make a study plan",
                             key=f"plan{row.skill}", disabled=row.skill in planning):
                    db.add_task("learn", skill=row.skill)
                    st.rerun()
            if st.button("Remove", key=f"stop{row.skill}"):
                learning.set_state(row.skill, "stop")
                st.rerun()

rows = learning.suggestions()
st.subheader("Suggested for you")
if not rows:
    st.info("No gaps found yet. Suggestions appear when jobs with full descriptions are saved.")
top = rows[0][1] if rows else 1
for skill, count, jobs in rows:
    with st.container(border=True, key=f"card_skill_{abs(hash(skill))}"):
        text, buttons = st.columns([3, 2], vertical_alignment="center")
        with text:
            st.markdown(f"**{common.plain(skill)}**, asked for by {count} suitable {'job' if count == 1 else 'jobs'}")
            common.bar(count, top)
            st.caption("For example " + "; ".join(common.plain(f"{job.code} {job.title}, {job.company}") for job in jobs[:2]))
        with buttons.container(horizontal=True, horizontal_alignment="right"):
            label, address = learning.link(skill)
            st.link_button(f"{label} ↗", address)
            if st.button("Learn this", key=f"learn{skill}", type="primary"):
                learning.start(skill)
                db.add_task("learn", skill=skill)
                common.flash(f"{skill} added. A study plan is being written")
                st.rerun()
