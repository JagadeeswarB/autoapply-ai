import streamlit as st
from sqlalchemy import select

from agents import AGENTS
from services import db
from services.llm import MODEL
from website import common

st.title("Agents")
st.caption(f"Each agent does one job. Python runs them one at a time, and those marked with the local model use {MODEL} "
           "on this computer, so your resume is not sent to an AI company.")
common.show_live_tasks()

with db.session() as s:
    recent = list(s.scalars(select(db.Task).where(db.Task.state.in_(["done", "failed"]))
                            .order_by(db.Task.id.desc()).limit(40)))
    waiting = list(s.scalars(select(db.Task).where(db.Task.state == "waiting").order_by(db.Task.id)))
if waiting and st.button(f"Cancel waiting work ({len(waiting)})"):
    with db.session() as s:
        for task in s.scalars(select(db.Task).where(db.Task.state == "waiting")):
            task.state, task.progress = "cancelled", "Cancelled by you"
    st.rerun()

columns = st.columns(2)
for index, (name, text, uses_model, kinds) in enumerate(AGENTS):
    last = next((task for task in recent if task.kind in kinds), None)
    with columns[index % 2].container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(f"**{name}**")
            if uses_model:
                st.badge("Local model", color="violet")
        st.write(text)
        st.caption(f"Last run {common.ago(last.finished)}: {'finished' if last.state == 'done' else 'failed'}"
                   if last else "Has not run yet")

st.subheader("Recent work")
for task in recent[:15]:
    with st.container(border=True):
        st.markdown(f"{'✅' if task.state == 'done' else '❌'} **{common.plain(common.task_title(task))}**")
        st.caption(f"{common.ago(task.finished)}. {common.plain(task.progress)}")
