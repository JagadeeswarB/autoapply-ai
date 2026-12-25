from datetime import time
from urllib.parse import urlsplit

import streamlit as st

from services import auth, backup, db
from website import common

st.title("Settings")

paused = st.toggle("Pause everything", db.get_setting("paused"),
                   help="Stops new searches, resume work and form filling. Work that is already running finishes.")
if paused != db.get_setting("paused"):
    db.set_setting("paused", paused)
    st.rerun()

with st.form("settings"):
    st.markdown("#### Daily search")
    hours, minutes = map(int, db.get_setting("search_time").split(":"))
    search_time = st.time_input("Time", time(hours, minutes))
    queries = st.text_area("Job titles, one on each line", "\n".join(db.get_setting("search_queries")),
                           help="Each line uses one search a day.")
    location = st.text_input("Search location", db.get_setting("search_location"))
    monthly = st.number_input("Most searches in a month", 0, 100000, db.get_setting("monthly_search_limit"))
    st.markdown("#### Applications")
    prepare = st.number_input("Best matches to prepare by themselves each day", 0, 10, db.get_setting("auto_prepare"),
                              help="They still wait for your approval.")
    least = st.slider("Lowest match for that", 0, 100, db.get_setting("auto_prepare_min_score"))
    daily = st.number_input("Most applications you can approve in a day", 1, 100,
                            db.get_setting("daily_application_limit"))
    follow = st.number_input("Days until a follow-up reminder", 1, 60, db.get_setting("follow_up_days"))
    st.markdown("#### iPhone")
    address = st.text_input("Private Tailscale address", db.get_setting("private_address"),
                            placeholder="https://computer.example.ts.net",
                            help="Restart the website after changing this. GUIDE.md has the steps.")
    if st.form_submit_button("Save settings", type="primary"):
        titles = [line.strip() for line in queries.splitlines() if line.strip()]
        name = urlsplit(address.strip()).hostname or ""
        if not titles or len(titles) > 10:
            st.error("Use 1 to 10 job titles.")
        elif address.strip() and not name.endswith(".ts.net"):
            st.error("The private address must start with https:// and end with .ts.net.")
        else:
            for key, value in (("search_time", search_time.strftime("%H:%M")), ("search_queries", titles),
                               ("search_location", location.strip()), ("monthly_search_limit", int(monthly)),
                               ("auto_prepare", int(prepare)), ("auto_prepare_min_score", int(least)),
                               ("daily_application_limit", int(daily)), ("follow_up_days", int(follow)),
                               ("private_address", f"https://{name}" if name else "")):
                db.set_setting(key, value)
            common.flash("Settings saved")
            st.rerun()

with st.expander("Change password"):
    with st.form("password", border=False, clear_on_submit=True):
        current = st.text_input("Current password", type="password")
        new = st.text_input(f"New password ({auth.MIN_LENGTH} characters or more)", type="password")
        again = st.text_input("Repeat the new password", type="password")
        if st.form_submit_button("Change password"):
            try:
                if not auth.check_password(current):
                    st.error("The current password is not right.")
                elif new != again:
                    st.error("The two new passwords are different.")
                else:
                    auth.set_password(new)
                    st.success("Password changed. Sign in again with the new one.")
                    st.link_button("Sign in", "/login")
            except (PermissionError, ValueError) as error:
                st.error(str(error))
st.caption(f"Backups are saved each day in {backup.folder()} and kept for {backup.KEEP_DAYS} days.")
