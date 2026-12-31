from datetime import time
from urllib.parse import urlsplit

import streamlit as st

from agents import finder
from services import auth, autopilot, backup, db, designs, job_store, keys, llm
from website import common

common.head("Settings", "How the website finds, prepares and sends applications.")

paused = st.toggle("Pause everything", db.get_setting("paused"),
                   help="Stops new searches, resume work and form filling. Work that is already running finishes.")
if paused != db.get_setting("paused"):
    db.set_setting("paused", paused)
    st.rerun()

st.subheader("How to apply")
with st.container(border=True, key="card_mode"):
    amounts = [1, 3, 5, 10]
    now = db.get_setting("daily_jobs")
    daily_jobs = st.segmented_control("Jobs each day", sorted({*amounts, now}), default=now, required=True,
                                      help="The best new matches are prepared up to this number. In Auto apply it is also "
                                           "the most the website sends in a day.")
    mode, complete = common.mode_choice("settings")
    least_auto = st.slider("Auto apply only sends jobs that match at least", 50, 100, db.get_setting("auto_min_score"),
                           format="%d%%") if mode == db.AUTO else db.get_setting("auto_min_score")
    if st.button("Save how to apply", type="primary", disabled=not complete):
        db.set_setting("daily_jobs", int(daily_jobs))
        db.set_setting("auto_min_score", int(least_auto))
        if mode != db.get_setting("apply_mode"):
            autopilot.turn_on() if mode == db.AUTO else autopilot.set_mode(mode)
        common.flash(f"{common.MODES[mode][0]}, {daily_jobs} jobs a day")
        st.rerun()

st.subheader("AI model")
with st.container(border=True, key="card_ai"):
    st.markdown(f"In use: **{common.plain(llm.describe())}**")
    if common.ai_choice("settings"):
        common.flash(f"Now using {llm.describe()}")
        st.rerun()

st.subheader("Search and limits")
with st.form("settings"):
    serp = st.text_input("SerpApi key", type="password", autocomplete="off",
                         placeholder=f"Saved, {keys.hint(keys.SERPAPI)}" if keys.get(keys.SERPAPI) else "",
                         help="For the daily Google and Naukri search. Leave blank to keep the saved one.")
    hours, minutes = map(int, db.get_setting("search_time").split(":"))
    search_time = st.time_input("Time", time(hours, minutes))
    queries = st.text_area("Job titles, one on each line", "\n".join(db.get_setting("search_queries")),
                           help="Each line uses one search a day. When you change them, a search for the new ones starts at once.")
    location = st.text_input("Search location", db.get_setting("search_location"))
    monthly = st.number_input("Most searches in a month", 0, 100000, db.get_setting("monthly_search_limit"))
    st.markdown("#### Applications")
    least = st.slider("Prepare only jobs that match at least", 0, 100, db.get_setting("auto_prepare_min_score"))
    daily = st.number_input("Most applications you can approve in a day", 1, 100,
                            db.get_setting("daily_application_limit"))
    follow = st.number_input("Days until a follow-up reminder", 1, 60, db.get_setting("follow_up_days"))
    track = st.toggle("Mark an application as applied when the site or an email confirms it", db.get_setting("auto_track"),
                      help="You can undo it on the application's page. When it is not sure, it asks you.")
    look = st.toggle("Look up a company's interview rounds after I apply", db.get_setting("auto_rounds"),
                     help="Uses one Google search for each company, and only searches that finding jobs does not need this month.")
    alerts = st.toggle("Add jobs from job-alert emails in my connected mailbox", db.get_setting("mail_alerts"),
                       help="Reads alerts from LinkedIn, Naukri, Indeed, Foundit and Glassdoor. Their links are not opened.")
    names = ["", *designs.DESIGNS]
    design = st.selectbox("Send new resumes as", names, names.index(db.get_setting("resume_design")),
                          format_func=lambda item: designs.DESIGNS.get(item, "Word file, in your own design"),
                          help="You can choose another design for each application.")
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
            for key, value in (("search_time", search_time.strftime("%H:%M")), ("auto_track", track), ("auto_rounds", look), ("mail_alerts", alerts), ("monthly_search_limit", int(monthly)),
                               ("auto_prepare_min_score", int(least)),
                               ("daily_application_limit", int(daily)), ("follow_up_days", int(follow)),
                               ("resume_design", design),
                               ("private_address", f"https://{name}" if name else "")):
                db.set_setting(key, value)
            if serp.strip():
                try:
                    keys.save(keys.SERPAPI, serp)
                except ValueError as error:
                    st.error(str(error))
                    st.stop()
            found = finder.change_roles(list(dict.fromkeys(titles)), location.strip())
            job_store.rescore_all()  # the roles and place are part of the score
            common.flash("Settings saved. " + found if found else "Settings saved")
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
