import streamlit as st
from sqlalchemy import select

from services import adviser, db, llm, profile
from website import common

common.head("Adviser", "Ask about skills to learn, a study plan, an interview, an offer or a salary talk.")
details = profile.load() or {}
has_pay = any(details.get(name) for name, _ in adviser.PAY_FIELDS)
with db.session() as s:
    jobs = [item.job for item in s.scalars(select(db.Application).order_by(db.Application.updated.desc()))]
names = {"": "No special job", **{job.id: f"{job.code}  {job.title} at {job.company}" for job in jobs}}


def ask(question, offer=None):
    try:
        with st.spinner("Thinking. The model on this computer can take a minute." if llm.is_local() else "Thinking"):
            adviser.ask(question, about, offer, share)
    except (ValueError, RuntimeError) as error:
        st.error(str(error))
        return
    st.rerun()


about = st.selectbox("About", list(names), format_func=names.get, help="Choose a job you applied for, and its post is used too.")
if llm.is_local():
    share = True
    st.caption("Your questions stay on this computer.")
else:
    company = llm.PROVIDERS[llm.provider()]["name"] if llm.provider() else "the AI company"
    st.info(f"Your question, some resume lines and your job title, city and notice period are sent to {company}. Your name, phone and email "
            "are not added, so leave them out of your question too.")
    share = st.toggle("Also send the salary figures from my Profile", False) if has_pay else False

with st.expander("Check an offer: accept, ask or wait?", icon=":material/balance:"), st.form("offer", border=False):
    st.caption("Write yearly figures like 12 LPA or 1200000. The website does the sums, not the AI model.")
    left, right = st.columns(2)
    offer = left.text_input("What they offer", placeholder="12 LPA")
    want = right.text_input("What you want", details.get("expected_salary", ""), placeholder="15 LPA")
    now = left.text_input("Your current pay (optional)", details.get("current_salary", ""))
    least = right.text_input("The lowest you would accept (optional)", details.get("minimum_salary", ""))
    more = st.text_input("Anything else? (optional)", placeholder="They want an answer by Friday")
    if st.form_submit_button("Check this offer", type="primary"):
        ask(f"I am offered {offer.strip()}{f' and want {want.strip()}' if want.strip() else ''}. Should I accept it, ask for more or wait, "
            f"and how do I say it? {more}", {"offer": offer, "want": want, "now": now, "least": least})

rows = adviser.history()
if not rows:
    st.markdown("**Try one of these**")
    for topic in adviser.TOPICS:
        if st.button(topic, key=f"topic{topic}"):
            ask(topic)
for row in rows:
    found = row.answer
    with st.chat_message("user", avatar=":material/person:"):
        st.write(common.plain(row.question))
        if found.get("job"):
            st.caption("About " + common.plain(found["job"]))
    with st.chat_message("assistant", avatar=":material/support_agent:"):
        if found.get("advice"):
            st.markdown("**" + common.plain(found["advice"]) + "**")
        if found.get("sums"):
            st.markdown("\n".join("- " + common.plain(line) for line in found["sums"]))
        st.markdown(common.plain(found["answer"]))
        if found.get("skills"):
            st.markdown("\n".join(f"{number}. **{common.plain(name)}**, {common.plain(why)}. [Where to start]({url})"
                                  for number, (name, why, url) in enumerate(found["skills"], 1)))
        if found.get("points"):
            st.markdown("\n".join("- " + common.plain(point) for point in found["points"]))
        for part in found.get("plan", []):
            with st.container(border=True):
                st.markdown(f"**{common.plain(part['title'])}**\n" + "\n".join(f"- {common.plain(task)}" for task in part["tasks"])
                            + f"\n\n**Ready at the end:** {common.plain(part['finish'])}")
                if part["links"]:
                    st.caption("Where to start: " + ", ".join(f"[{common.plain(name)}]({url})" for name, url in part["links"]))
        if found.get("after"):
            st.markdown(common.plain(found["after"]))
        if found.get("say"):
            st.caption("You could say")
            st.code(found["say"], language=None, wrap_lines=True)
        if found.get("dropped"):
            st.caption("A sentence that could not be checked was left out.")
        if found.get("notes"):
            with st.expander("Guides behind this answer"):
                for note in found["notes"]:
                    st.markdown(f"{common.plain(note['title'])}: [{common.plain(note['source'])}]({note['url']})")
if rows:
    st.caption("This is general guidance from an AI model, not a promise. You know your situation best, so check before you act.")
    if st.button("Delete these questions"):
        adviser.clear()
        st.rerun()
if question := st.chat_input("Ask a career question", max_chars=1500):
    ask(question)
