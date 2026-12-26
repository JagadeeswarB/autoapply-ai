"""First-time setup: AI model, resume, details, jobs and how to apply."""
from datetime import date

import streamlit as st

from services import autopilot, db, job_store, keys, llm, paths, profile, setup
from website import common

STEPS = ["AI model", "Resume", "About you", "Jobs you want", "How to apply"]
step = 0 if not llm.provider() else min(db.get_setting("setup_step") or 0, len(STEPS) - 1)


def go(number):
    db.set_setting("setup_step", number)
    st.rerun()


common.head("Set up AutoApply AI", "Five short steps. Everything is saved on this computer, and you can change it later.")
common.steps(STEPS, step)
box = st.container(border=True, key="card_setup")
with box:
    if step == 0:
        st.subheader("Choose the AI model")
        st.write("It reads job descriptions and rewords your resume. The website needs one of these to work.")
        if common.ai_choice("welcome"):
            common.flash(f"{llm.describe()} works")
            go(1)
        if llm.provider() and st.button(f"Keep {llm.describe()}"):
            go(1)

    elif step == 1:
        st.subheader("Add your master resume")
        st.write("Every tailored resume is made from a copy of this file. The file itself is never changed.")
        upload = st.file_uploader("Word file (best) or PDF", type=["docx", "pdf"])
        st.caption("A Word file keeps its design. Copies of a PDF get a plain layout.")
        if upload and st.button("Use this resume", type="primary"):
            try:
                profile.save_master(upload.getvalue(), upload.name)
            except ValueError as error:
                st.error(str(error))
            else:
                details = {**profile.from_resume(), **{k: v for k, v in (db.get_setting("profile") or {}).items() if v}}
                try:
                    with st.spinner("Reading your title, company, city and years of experience"):
                        details = {**profile.read_details(), **details}
                except (llm.NotReady, ValueError):
                    st.session_state["unread"] = True
                profile.save(details)
                go(2)
        if paths.get_master_file() and st.button(f"Keep {paths.get_master_file().name}"):
            go(2)

    elif step == 2:
        st.subheader("Check your details")
        st.write("These fill in application forms. Correct anything that was read wrongly. Blank ones stay blank in forms.")
        details = profile.load() or {}
        with st.form("about", border=False):
            values, columns = dict(details), st.columns(2)
            for index, (name, label, kind) in enumerate(f for f in profile.FIELDS if f[2] != "private"):
                values[name] = columns[index % 2].text_input(
                    label + (" *" if name in setup.NEEDED else ""), details.get(name, ""),
                    help="Used only when a form asks for it." if kind == "sensitive" else None)
            if st.form_submit_button("Save and continue", type="primary"):
                missing = [text for name, text in setup.NEEDED.items() if not values[name].strip()]
                try:
                    float(values["years_experience"] or 0)
                except ValueError:
                    missing.append("your years of experience as a number, such as 4")
                if missing:
                    st.error("Please add " + ", ".join(dict.fromkeys(missing)) + ".")
                else:
                    profile.save(values)
                    go(3)

    elif step == 3:
        st.subheader("Which jobs do you want?")
        saved = db.get_setting("setup_jobs")
        with st.form("wanted", border=False):
            first = (profile.load() or {}).get("current_title", "")
            titles = st.text_area("Job titles, one on each line *", "\n".join(db.get_setting("search_queries")) if saved
                                  else first, placeholder="Data Scientist\nMachine Learning Engineer")
            location = st.text_input("Where? City, state, country *", db.get_setting("search_location") if saved else "",
                                     placeholder="Chennai, Tamil Nadu, India")
            key = st.text_input("SerpApi key (for the daily Google and Naukri search)", type="password",
                                placeholder=f"Saved, {keys.hint(keys.SERPAPI)}" if keys.get(keys.SERPAPI) else "",
                                help="Without a key you can still add company career pages and paste jobs.")
            st.markdown("[Get a SerpApi key](https://serpapi.com/manage-api-key). Its free plan has a monthly number of searches. "
                        "Each job title uses one a day, and Naukri uses one more.")
            if st.form_submit_button("Save and continue", type="primary"):
                names = [line.strip()[:80] for line in titles.splitlines() if line.strip()]
                if not names or len(names) > 10 or not location.strip():
                    st.error("Add 1 to 10 job titles and a place.")
                else:
                    try:
                        if key.strip():
                            keys.save(keys.SERPAPI, key)
                        db.set_setting("search_queries", names)
                        db.set_setting("search_location", location.strip())
                        db.set_setting("setup_jobs", True)
                        details = profile.load() or {}
                        if not details.get("home_city"):
                            profile.save({**details, "home_city": location.split(",")[0].strip()})
                        job_store.rescore_all()
                        go(4)
                    except ValueError as error:
                        st.error(str(error))

    else:
        st.subheader("How should it apply?")
        daily = st.number_input("Jobs to prepare each day", 1, 25, db.get_setting("daily_jobs"),
                                help="The best new matches. In Auto apply this is also the most it sends in a day.")
        mode, complete = common.mode_choice("welcome")
        if st.button("Finish and find jobs", type="primary", disabled=not complete):
            db.set_setting("daily_jobs", int(daily))
            autopilot.turn_on() if mode == db.AUTO else autopilot.set_mode(mode)
            db.set_setting("setup_done", True)
            common.flash("All set. The first search starts now")
            db.add_task("search", daily=True)
            db.set_setting("last_daily_search", date.today().isoformat())
            st.rerun()
if step and st.button("Back", icon=":material/arrow_back:"):
    go(step - 1)
