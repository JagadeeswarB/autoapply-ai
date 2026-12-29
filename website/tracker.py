import csv
import io

import streamlit as st
from sqlalchemy import select

from services import applications, db
from website import common

common.head("Tracker", "Every application by its job ID, from first draft to offer.")
with db.session() as s:
    rows = list(s.scalars(select(db.Application).order_by(db.Application.updated.desc())))
if not rows:
    st.info("Your applications appear here once one is prepared.")
    st.stop()

counts = {status: sum(item.status == status for item in rows) for status in db.STATUSES}
common.flow([(status, counts[status]) for status in db.STATUSES[:-1]])
left, right = st.columns([3, 2], vertical_alignment="bottom")
words = left.text_input("Find", placeholder="Job ID, title or company").lower().split()
choice = right.selectbox("Status", ["All"] + [status for status in db.STATUSES if counts[status]])
rows = [item for item in rows if choice in ("All", item.status) and all(
    word in f"{item.job.code} {item.job.title} {item.job.company}".lower() for word in words)]


def safe_cell(text):
    """Spreadsheets run text that starts with these signs as a formula, and job text comes from outside."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t") else text


table = [{"Job ID": item.job.code, "Title": item.job.title, "Company": item.job.company, "Status": item.status,
          "Match": item.job.score, "Applied": item.applied_on, "Follow up": item.follow_up_on,
          "Approved by": {"you": "You", "auto": "Auto apply"}.get(item.approved_by, ""),
          "Resume": item.resume.file if item.resume else "", "Notes": item.notes} for item in rows]
with st.expander("See as a table", icon=":material/table:"):
    st.dataframe(table, hide_index=True, width="stretch")
    sheet = io.StringIO()
    if table:
        writer = csv.DictWriter(sheet, table[0])
        writer.writeheader()
        writer.writerows({name: safe_cell(str(value or "")) for name, value in row.items()} for row in table)
    st.download_button("Download for Excel", sheet.getvalue().encode("utf-8-sig"), "applications.csv", "text/csv",
                       on_click="ignore")

# Approved is set only on the application's own page, after a review.
NEXT = [db.APPLIED, db.INTERVIEW, db.OFFER, db.REJECTED, db.WITHDRAWN, db.DRAFT]
for item in rows:
    with st.container(border=True, key=f"card_{item.id}"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(f"`{item.job.code}` **{common.plain(item.job.title)}**, {common.plain(item.job.company)}")
            st.badge(item.status, color=common.STATUS_COLOURS[item.status])
        dates = [f"Applied {item.applied_on:%d %b %Y}" if item.applied_on else "",
                 f"Follow up {item.follow_up_on:%d %b %Y}" if item.follow_up_on else ""]
        if any(dates):
            st.caption(" · ".join(filter(None, dates)))
        with st.container(horizontal=True, vertical_alignment="bottom"):
            if st.button("Open", key=f"open{item.id}"):
                common.open_application(item.id)
            if item.status == db.INTERVIEW and st.button("Prepare for it", key=f"interview{item.id}", type="primary"):
                st.session_state["interview_job"] = item.job_id
                st.switch_page("interview_page.py")
            if item.status not in (db.DRAFT, db.APPROVED):
                options = [item.status] + [status for status in NEXT if status != item.status]
                status = st.selectbox("Move to", options, key=f"status{item.id}_{item.status}", width=200)
                if status != item.status:
                    applications.set_status(item.id, status)
                    st.rerun()
            else:
                if st.button("I applied outside this website", key=f"outside{item.id}"):
                    applications.set_status(item.id, db.APPLIED, elsewhere=True)
                    st.rerun()
                if st.button("Not interested", key=f"withdraw{item.id}"):
                    applications.set_status(item.id, db.WITHDRAWN)
                    st.rerun()
        with st.expander("Notes and follow-up"):
            with st.form(f"notes{item.id}", border=False):
                notes = st.text_area("Notes", item.notes)
                follow = st.date_input("Follow up on", item.follow_up_on)
                if st.form_submit_button("Save"):
                    applications.save_notes(item.id, notes, follow)
                    common.flash("Saved")
                    st.rerun()
