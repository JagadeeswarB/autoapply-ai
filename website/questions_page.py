import streamlit as st

from services import applications, questions
from website import common

common.head("Questions", "When a job form asks something your Profile does not cover, it appears here. You answer once, "
                         "and the answer is used again whenever a form asks exactly the same.")
common.show_live_tasks()
rows = questions.everything()
new, saved = [item for item in rows if not item.answer], [item for item in rows if item.answer]


def field(item):
    if item.choices:
        options = ["", *item.choices]
        return st.selectbox("Your answer", options, options.index(item.answer) if item.answer in options else 0,
                            key=f"q{item.key}")
    return st.text_input("Your answer", item.answer, key=f"q{item.key}")


def show(item):
    with st.container(border=True, key=f"card_q{abs(hash(item.key))}"):
        st.markdown(f"**{common.plain(item.question)}**")
        with st.form(f"f{item.key}", border=False):
            answer = field(item)
            with st.container(horizontal=True):
                save = st.form_submit_button("Save answer", type="primary" if not item.answer else "secondary")
                remove = st.form_submit_button("Remove")
        if save and answer.strip():
            questions.save(item.question, answer)
            count = applications.use_saved_answer(item.question)
            common.flash(f"Saved, and filled in for {count} applications" if count else "Saved for next time")
            st.rerun()
        if remove:
            questions.forget(item.key)
            st.rerun()


st.subheader(f"New ({len(new)})")
if not new:
    st.success("No open questions.")
for item in new:
    show(item)
if saved:
    st.subheader(f"Your saved answers ({len(saved)})")
    for item in saved:
        show(item)
st.caption("Consent boxes, signatures and questions about one company, such as why you want to work there, are never saved. "
           "You answer those on the application itself.")
