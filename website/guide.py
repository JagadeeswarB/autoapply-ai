import streamlit as st

from services import db, llm, paths, setup
from website import common

common.head("Guide", "What to do each day, and what the website does for you.")

st.subheader("Your setup")
with st.container(border=True, key="card_check"):
    blank = setup.blank_details()
    for done, text, page in (
            (bool(llm.provider()), f"AI model: {llm.describe()}", "settings.py"),
            (bool(paths.get_master_file()), "Master resume", "candidate.py"),
            (not blank, "Profile" + (f", still blank: {', '.join(blank)}" if blank else " is complete"), "candidate.py"),
            (True, f"{common.MODES[db.get_setting('apply_mode')][0]}, {db.get_setting('daily_jobs')} jobs a day", "settings.py")):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(f"{'✅' if done else '⬜'} {common.plain(text)}")
            st.page_link(page, label="Open")

st.subheader("From a new job to an interview")
for title, text in (
        ("It is found", f"Each day at {db.get_setting('search_time')} the website searches Google Jobs, Naukri posts and your company "
                        "pages. Every new job gets an ID, such as AA-0012."),
        ("It is checked", "The spam check looks for signs of a scam. The match score compares the job with your resume."),
        ("It is prepared", "The best new matches get a tailored copy of your resume, a cover letter and drafted answers, up to your daily number."),
        ("You review it", "In Applications, read the changed lines one at a time. Put back your own wording with one press. Fill in blank answers."),
        ("It is sent", "In Manual apply you apply on the site. In Semi apply the form is filled in and you press Submit. In Auto "
                       "apply strong matches on Lever and Ashby are sent for you."),
        ("It is followed", "It moves to Applied by itself when the site or an email clearly confirms it. The Tracker reminds you to follow up. Replies finds employers' emails, if you "
                           "connect your mailbox."),
        ("You prepare", "Interview shows the likely rounds and questions for the job. Mock interview lets you practise them aloud. Get hired faster has messages to send and text for LinkedIn. Adviser helps with an offer or a salary talk. Learn shows which skills your best matches ask for.")):
    st.markdown(f"**{title}.** {text}")

st.subheader("Common questions")
for question, answer in (
        ("Why is my match score low?", "Open “Pay, score and description” on the job. Skills count 45%, the role 25%, experience 20% and place 10%. "
                                       "It compares words with fixed rules, so it does not predict an interview."),
        ("Why does a job say “Pay not disclosed”?", "The employer left the pay out of the post. Most employers in India do. The website never "
                                                 "guesses it, so ask for the range in the first call."),
        ("Can it apply on Naukri or LinkedIn for me?", "No. Their terms restrict automation, and your account could be blocked. "
                                                       "It prepares everything, so applying there takes you a minute."),
        ("How sure are the interview rounds?", "Reported rounds come from public pages that name the company, with links and dates. They may be about another role or year. "
                                               "Typical rounds are usual for the role, not known for the company. Ask the recruiter to be sure."),
        ("Which design should I choose?", "The Word file keeps your own design. The PDF designs have one column and plain text, which hiring "
                                          "systems read well. If a form asks for a certain file type, use that one."),
        ("Can it fill in Workday or other forms?", "Yes, with the browser extension on the Portals page. You sign in there, open the form and "
                                                   "press its button on each step. You press Next and Submit yourself."),
        ("A job shows only a short summary. What now?", "Open the job, copy its description, and paste it under “Add the full "
                                                        "description” on that job. Then press Prepare application."),
        ("How sure is the spam check?", "It looks for common signs, such as fees, bank details or WhatsApp contacts. It can miss a scam and can "
                                        "be wrong. Never pay for a job. In India you can report fraud at cybercrime.gov.in or call 1930."),
        ("Is it safe to use the tailored resume?", "Read every changed line first. The fact check removes most added claims, but not every "
                                                   "small change in meaning."),
        ("Where is my data?", "In the data folder on this computer. With Ollama nothing goes to an AI company. With Claude or ChatGPT, "
                              "job texts and resume lines go to that company.")):
    with st.expander(question):
        st.write(answer)
