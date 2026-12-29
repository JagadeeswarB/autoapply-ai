from datetime import datetime

import streamlit as st

from services import db, keys, mail
from website import common

common.head("Replies", "Answers from employers, found in your mailbox and matched to your applications.")
common.show_live_tasks()

if not mail.connected():
    with st.container(border=True, key="card_connect"):
        st.markdown("**Connect your mailbox**")
        st.write("The website looks in your inbox every three hours for emails from companies you applied to. It opens the inbox "
                 "read-only, so it cannot send, delete or mark anything, and it keeps only the emails that match. From job-alert emails it keeps only the jobs.")
        st.markdown(
            "1. Turn on [2-Step Verification](https://myaccount.google.com/signinoptions/twosv) in your Google Account.\n"
            "2. Make an [app password](https://myaccount.google.com/apppasswords) named AutoApply.\n"
            "3. Paste the 16 letters below. Never use your normal Google password here.")
        st.caption("An app password could open your whole mailbox, so treat it like a key. It is kept only in the .env file on this "
                   "computer, and you can delete it in your Google Account at any time. Work and school accounts often do not allow one.")
        with st.form("mail", border=False):
            address = st.text_input("Email address", placeholder="you@gmail.com")
            password = st.text_input("App password", type="password", autocomplete="off")
            server = st.text_input("Mail server, only if it is not Gmail", placeholder="imap.example.com")
            if st.form_submit_button("Test and connect", type="primary"):
                try:
                    with st.spinner("Signing in"):
                        mail.connect(address, password, server)
                    db.add_task("mail")
                    common.flash("Your mailbox is connected")
                    st.rerun()
                except (ValueError, mail.MailProblem) as error:
                    st.error(str(error))
else:
    with st.container(horizontal=True, vertical_alignment="center"):
        checked = db.get_setting("mail_checked")
        st.caption(f"Connected to {common.plain(db.get_setting('mail_address'))}. Checked "
                   f"{common.ago(datetime.fromisoformat(checked)) if checked else 'never'}.")
        if st.button("Check now"):
            db.add_task("mail")
            st.rerun()
        if st.button("Disconnect"):
            mail.disconnect()
            common.flash("Disconnected. You can also delete the app password in your Google Account")
            st.rerun()
    if db.get_setting("mail_problem"):
        st.error(db.get_setting("mail_problem"))

COLOURS = {"received": "blue", "interview": "violet", "offer": "green", "rejected": "gray", "other": "orange"}
everything = mail.everything()
new = [item for item in everything if item.state == "new"]
older = [item for item in everything if item.state != "new"]


def card(reply):
    job = reply.application.job
    with st.container(border=True, key=f"card_reply{reply.id}"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(f"`{job.code}` **{common.plain(job.company)}**, {common.plain(job.title)}")
            st.badge(mail.LABELS[reply.kind], color=COLOURS[reply.kind])
        st.markdown(f"**{common.plain(reply.subject)}**")
        st.caption(f"{reply.at:%d %b %Y, %H:%M} from {common.plain(reply.sender)}")
        st.text(reply.snippet)
        if reply.state != "new":
            return
        wanted = mail.suggestion(reply)
        with st.container(horizontal=True):
            if wanted and st.button(f"Move to {wanted}", type="primary", key=f"yes{reply.id}"):
                mail.accept(reply.id)
                common.flash(f"{job.code} moved to {wanted}")
                st.rerun()
            if st.button("Keep the status as it is" if wanted else "Seen", key=f"no{reply.id}"):
                mail.set_state(reply.id, "ignored")
                st.rerun()
            if st.button("Open application", key=f"open{reply.id}"):
                common.open_application(reply.application_id)


if new:
    st.subheader(f"New ({len(new)})")
    st.caption("Fixed rules guess what each email means. They can be wrong, so read it before you move the application. "
               "Be careful with links in emails, and never pay or send bank details.")
elif mail.connected():
    st.info("No new replies. Emails that match your sent applications appear here.")
for item in new:
    card(item)
if older:
    with st.expander(f"Earlier ({len(older)})"):
        for item in older[:50]:
            card(item)
