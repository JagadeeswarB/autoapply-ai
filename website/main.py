"""The website's frame: login check, first-time setup, menu and the chosen page."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from services import auth, db, setup

st.set_page_config(page_title="AutoApply AI", page_icon=str(Path(__file__).with_name("mark.svg")), layout="wide")

# app.py already refuses anyone without a session. This also covers a session that ended while the page was open.
if not auth.valid_session(st.context.cookies.get(auth.COOKIE)):
    st.title("Please sign in")
    st.write("Your session has ended, or the website was opened in the wrong way.")
    st.link_button("Sign in", "/login")
    st.stop()

from website import common

common.style()
st.logo(str(Path(__file__).with_name("logo.svg")), size="large", icon_image=str(Path(__file__).with_name("mark.svg")))
if not setup.is_done():
    # Nothing else opens until an AI model, a resume and the basic details are there.
    page = st.navigation([st.Page("welcome.py", title="Set up", icon=":material/rocket_launch:")], position="hidden")
    common.show_flash()
    page.run()
    st.stop()

page = st.navigation({
    "Every day": [st.Page("home.py", title="Home", icon=":material/home:", default=True),
                  st.Page("jobs.py", title="Jobs", icon=":material/work:"),
                  st.Page("applications.py", title="Applications", icon=":material/description:"),
                  st.Page("questions_page.py", title="Questions", icon=":material/quiz:"),
                  st.Page("tracker.py", title="Tracker", icon=":material/checklist:"),
                  st.Page("replies.py", title="Replies", icon=":material/mark_email_read:"),
                  st.Page("interview_page.py", title="Interview", icon=":material/forum:"),
                  st.Page("mock_page.py", title="Mock interview", icon=":material/mic:"),
                  st.Page("adviser_page.py", title="Adviser", icon=":material/support_agent:"),
                  st.Page("faster_page.py", title="Get hired faster", icon=":material/bolt:"),
                  st.Page("learn.py", title="Learn", icon=":material/school:")],
    "Set up": [st.Page("connections.py", title="Portals", icon=":material/link:"),
               st.Page("candidate.py", title="Profile", icon=":material/person:"),
               st.Page("agents_page.py", title="Agents", icon=":material/smart_toy:"),
               st.Page("settings.py", title="Settings", icon=":material/settings:"),
               st.Page("guide.py", title="Guide", icon=":material/help:")],
}, expanded=True)
if db.get_setting("demo"):
    st.info("This is the demo. The person and all jobs are made up, and the search is off. For real jobs, stop it and run: python start.py", icon=":material/info:")
with st.sidebar:
    st.caption(f"{common.MODES[db.get_setting('apply_mode')][0]}, {db.get_setting('daily_jobs')} jobs a day")
    st.link_button("Sign out", "/logout", icon=":material/logout:", width="stretch")
common.show_flash()
page.run()
