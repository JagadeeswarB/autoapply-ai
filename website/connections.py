from urllib.parse import urlencode

import streamlit as st
from sqlalchemy import func, select

from agents import boards, finder, naukri
from services import boards_rules, db, extension, keys, paths
from website import common

common.head("Portals", "Where your jobs come from, and what each site allows this website to do.")
common.show_live_tasks()

with db.session() as s:
    sources = list(s.scalars(select(db.Source).order_by(db.Source.kind != "google", db.Source.name)))
    counts = dict(s.execute(select(db.JobLink.source_id, func.count(db.JobLink.job_id.distinct()))
                            .group_by(db.JobLink.source_id)).all())


def change(source_id, **values):
    with db.session() as s:
        for name, value in values.items():
            setattr(s.get(db.Source, source_id), name, value)


roles, place = db.get_setting("search_queries"), db.get_setting("search_location")
used, limit, cost = finder.searches_used(), db.get_setting("monthly_search_limit"), finder.search_cost()
st.subheader("Daily search")
if db.get_setting("demo"):
    st.warning("The search is off in the demo. For real jobs, stop it and run: python start.py")
elif not keys.get(keys.SERPAPI):
    st.warning("Add a SerpApi key in Settings to search Google Jobs and Naukri each day. Company pages work without it.")


def search_card(source, text):
    with st.container(border=True, key=f"card_source{source.id}"):
        st.markdown(f"**{common.plain(source.name)}**")
        st.write(text)
        st.caption(f"{counts.get(source.id, 0)} saved jobs. Checked {common.ago(source.last_checked)}. "
                   f"{common.plain(source.last_result)}")
        on = st.toggle("On", source.enabled, key=f"on{source.id}")
        if on != source.enabled:
            change(source.id, enabled=on)
            st.rerun()


left, right = st.columns(2)
for column, kind, text in (
        (left, "google", "Reads the jobs that Google lists from many sites, once for each of your job titles."),
        (right, "naukri", "Finds new Naukri posts through one Google search a day. Naukri's own pages are never opened by "
                          "the website, because its terms bar automated reading.")):
    source = next((item for item in sources if item.kind == kind), None)
    if source:
        with column:
            search_card(source, text)
with st.container(horizontal=True, vertical_alignment="center"):
    if st.button(f"Search now (uses {cost})", type="primary", disabled=used + cost > limit or not keys.get(keys.SERPAPI) or db.get_setting("demo")):
        db.add_task("search")
        common.flash("Search added to the worker's list")
        st.rerun()
    st.caption(f"{used} of {limit} searches used this month. Opening this website uses none.")

st.subheader("Look on a portal yourself")
st.caption("Open your search there. When you find a job, copy its page and paste it on the Jobs page.")
with st.container(horizontal=True):
    for role in roles[:4]:
        st.link_button(f"Naukri: {role} ↗", naukri.search_page(role, place))
        st.link_button(f"LinkedIn: {role} ↗", "https://www.linkedin.com/jobs/search/?" + urlencode({"keywords": role, "location": place}))
        st.link_button(f"Indeed: {role} ↗", f"https://{'in' if 'india' in place.lower() else 'www'}.indeed.com/jobs?"
                       + urlencode({"q": role, "l": place.split(",")[0]}))

st.subheader("Company career pages")
st.caption("Jobs that match your roles and country are read from each company's public list. No login is used.")
with st.form("add", clear_on_submit=False):
    link = st.text_input("Career page address", placeholder="https://jobs.lever.co/company")
    if st.form_submit_button("Connect"):
        try:
            source_id, name = finder.add_company(link)
            db.add_task("source", source_id=source_id)
            common.flash(f"{name} is connected")
            st.rerun()
        except (ValueError, LookupError, RuntimeError) as error:
            st.error(str(error))

for source in sources:
    if source.kind not in boards.NAMES:
        continue
    with st.container(border=True, key=f"card_source{source.id}"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(f"**{common.plain(source.name)}**")
            st.badge(boards.NAMES[source.kind], color="blue")
        st.caption(f"{counts.get(source.id, 0)} saved jobs. Checked {common.ago(source.last_checked)}. "
                   f"{common.plain(source.last_result)}")
        with st.container(horizontal=True, vertical_alignment="center"):
            on = st.toggle("On", source.enabled, key=f"on{source.id}")
            if on != source.enabled:
                change(source.id, enabled=on)
                st.rerun()
            if source.kind in boards_rules.HOSTS:
                hand = st.toggle("Always apply by hand here", source.mode == "manual", key=f"hand{source.id}",
                                 help="Semi and Auto apply then leave this company's forms alone.")
                if hand != (source.mode == "manual"):
                    change(source.id, mode="manual" if hand else "prepare")
                    st.rerun()
            if st.button("Check now", key=f"check{source.id}"):
                db.add_task("source", source_id=source.id)
                st.rerun()

st.subheader("Browser extension")
with st.container(border=True, key="card_extension"):
    st.write("The extension fills in job forms on the page you have open, such as Workday or a company's own site, when you press its "
             "button. It uses the resume and answers you approved. It never presses Next or Submit. It can also save a job you are reading.")
    linked = bool(db.get_setting("extension_token"))
    with st.expander("How to add it", expanded=not linked):
        st.markdown("1. In Chrome, open `chrome://extensions`. In Edge, open `edge://extensions`.\n"
                    "2. Turn on **Developer mode**, then press **Load unpacked**.\n"
                    "3. Choose this folder:")
        st.code(str(paths.CODE / "extension"), language=None)
        st.markdown("4. Make a connection code below, press the AutoApply icon in the browser, and paste the code there.")
    with st.container(horizontal=True):
        if st.button("Make a new connection code" if linked else "Make a connection code", type="secondary" if linked else "primary",
                     help="An earlier code stops working."):
            st.session_state["extension_code"] = extension.new_code()
        if linked and st.button("Disconnect the extension"):
            extension.disconnect()
            st.session_state.pop("extension_code", None)
            st.rerun()
    if code := st.session_state.pop("extension_code", ""):
        st.code(code, language=None)
        st.caption("It is shown only this once. Anyone with it on this computer could read your approved answers.")

st.subheader("What each site allows")
st.table([
    {"Site": "Lever, Ashby", "Manual": "Yes", "Semi": "Yes", "Auto": "Yes", "Extension": "Yes"},
    {"Site": "Greenhouse", "Manual": "Yes", "Semi": "Yes", "Auto": "No", "Extension": "Yes"},
    {"Site": "Workday, other company sites", "Manual": "Yes", "Semi": "No", "Auto": "No", "Extension": "Yes"},
    {"Site": "LinkedIn, Naukri, Indeed", "Manual": "Yes", "Semi": "No", "Auto": "No", "Extension": "No"},
])
st.caption("LinkedIn, Naukri and Indeed restrict automation in their terms, and LinkedIn names browser extensions. Greenhouse's account "
           "agreement bars automated means, so nothing is sent there without you. Workday needs your own account at each company, so you "
           "sign in and stay in control. This website never asks for your password on any job site.")
