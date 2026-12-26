import json
import sys

import streamlit as st
from sqlalchemy import select

from agents import AGENTS, finder
from services import db, keys, llm, paths
from website import common

common.head("Agents", "Each agent does one job, one at a time. Pause any of them here, or control them from another AI app through MCP.")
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

off = set(db.get_setting("agents_off"))
for start in range(0, len(AGENTS), 2):
    for column, agent in zip(st.columns(2), AGENTS[start:start + 2]):
        last = next((task for task in recent if task.kind in agent.kinds), None)
        with column.container(border=True, key=f"card_{agent.name.replace(' ', '_')}", height="stretch"):
            with st.container(horizontal=True, vertical_alignment="center"):
                st.markdown(f":material/{agent.icon}: **{agent.name}**")
                if agent.uses_model:
                    st.badge("Uses the AI model", color="violet")
                if agent.switch in off and agent.switch:
                    st.badge("Paused", color="orange")
            st.write(agent.text)
            st.caption(f"Last run {common.ago(last.finished)}: {'finished' if last.state == 'done' else 'failed'}"
                       if last else "Has not run yet")
            with st.container(horizontal=True):
                if agent.switch and st.button("Resume" if agent.switch in off else "Pause", key=f"switch{agent.name}"):
                    db.set_setting("agents_off", sorted(off ^ {agent.switch}))
                    st.rerun()
                if agent.switch == "search" and st.button("Run now", key="run_search", disabled=not keys.get(keys.SERPAPI) or
                                                          finder.searches_used() + finder.search_cost()
                                                          > db.get_setting("monthly_search_limit")):
                    db.add_task("search")
                    st.rerun()
                if agent.switch == "backup" and st.button("Back up now", key="run_backup"):
                    db.add_task("backup")
                    st.rerun()
st.caption(f"AI model in use: {llm.describe()}." + (" It runs on this computer." if llm.is_local() else ""))

st.subheader("Control the agents through MCP")
with st.container(border=True, key="card_mcp"):
    st.write("MCP lets an AI app, such as Claude Desktop, use this website's agents as tools. Then you can ask it, for example, "
             "“Which of my jobs ask for Docker?” or “Prepare AA-0012”.")
    st.caption("Add this to the app's MCP settings. In Claude Desktop: Settings, Developer, Edit Config. The website must be running.")
    st.code(json.dumps({"mcpServers": {"autoapply": {
        "command": sys.executable.replace("pythonw.exe", "python.exe"),
        "args": [str(paths.CODE / "mcp_server" / "autoapply_mcp.py")]}}}, indent=2), language="json")
    for agent in AGENTS:
        if agent.tools:
            st.markdown(f"**{agent.name}**: " + ", ".join(f"`{tool}`" for tool in agent.tools))
    st.markdown("**All agents**: `agent_status`, `pause_agent`, `resume_agent`")
    st.caption("Approving, sending and turning on Auto apply are not available through MCP. The app you connect can read "
               "your jobs, applications and answers.")

st.subheader("Recent work")
if not recent:
    st.caption("Nothing yet.")
for task in recent[:12]:
    st.markdown(f"{'✅' if task.state == 'done' else '❌'} **{common.plain(common.task_title(task))}**, "
                f"{common.ago(task.finished)}  \n{common.plain(task.progress)}")
