import streamlit as st
from sqlalchemy import select

from services import applications, db
from website import common

st.title("Tracker")
with db.session() as s:
    rows = list(s.scalars(select(db.Application).order_by(db.Application.updated.desc())))
if not rows:
    st.info("Your applications appear here once one is prepared.")
    st.stop()

counts = {status: sum(item.status == status for item in rows) for status in db.STATUSES}
for column, status in zip(st.columns(4), (db.DRAFT, db.APPLIED, db.INTERVIEW, db.OFFER)):
    column.metric(status, counts[status], border=True)
choice = st.selectbox("Show", ["All"] + [status for status in db.STATUSES if counts[status]])

# Approved is set only on the application's own page, after a review.
NEXT = [db.APPLIED, db.INTERVIEW, db.OFFER, db.REJECTED, db.WITHDRAWN, db.DRAFT]
for item in rows:
    if choice not in ("All", item.status):
        continue
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(f"**{common.plain(item.job.title)}**, {common.plain(item.job.company)}")
            st.badge(item.status, color=common.STATUS_COLOURS[item.status])
        dates = [f"Applied {item.applied_on:%d %b %Y}" if item.applied_on else "",
                 f"Follow up {item.follow_up_on:%d %b %Y}" if item.follow_up_on else ""]
        if any(dates):
            st.caption(" · ".join(filter(None, dates)))
        with st.container(horizontal=True, vertical_alignment="bottom"):
            if st.button("Open", key=f"open{item.id}"):
                common.open_application(item.id)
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
