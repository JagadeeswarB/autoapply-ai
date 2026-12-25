"""The website's frame: login check, menu and the chosen page."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from services import auth

st.set_page_config(page_title="AutoApply AI", page_icon="💼", layout="wide")

# app.py already refuses anyone without a session. This also covers a session that ended while the page was open.
if not auth.valid_session(st.context.cookies.get(auth.COOKIE)):
    st.title("Please sign in")
    st.write("Your session has ended, or the website was opened in the wrong way. Start it with Start AutoApply.bat.")
    st.link_button("Sign in", "/login")
    st.stop()

from website import common

page = st.navigation({
    "": [st.Page("home.py", title="Home", icon=":material/home:", default=True),
         st.Page("jobs.py", title="Jobs", icon=":material/work:"),
         st.Page("applications.py", title="Applications", icon=":material/description:"),
         st.Page("tracker.py", title="Tracker", icon=":material/checklist:")],
    "Set up": [st.Page("connections.py", title="Connections", icon=":material/link:"),
               st.Page("candidate.py", title="Profile", icon=":material/person:"),
               st.Page("agents_page.py", title="Agents", icon=":material/smart_toy:"),
               st.Page("settings.py", title="Settings", icon=":material/settings:")],
})
with st.sidebar:
    st.link_button("Sign out", "/logout", icon=":material/logout:", width="stretch")
common.show_flash()
page.run()
