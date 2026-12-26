import streamlit as st

from services import db, job_store, paths, profile
from website import common

common.head("Profile", "Form answers come from here and from your saved answers. Anything blank stays blank, because nothing is guessed.")
common.show_live_tasks()

master = paths.get_master_file()
with st.container(border=True, key="card_resume"):
    st.markdown("**Master resume**")
    if master:
        st.caption(f"{master.name}, {len(profile.resume_text().split())} words read. The website only reads this file.")
        if master.suffix.lower() == ".pdf":
            st.caption("Tailored resumes get a plain layout, because the original is a PDF. "
                       "A Word version would keep its own design.")
        with st.expander("Text the website reads"):
            st.text(profile.resume_text())
    else:
        st.warning("No resume yet. Upload it below.")
    with st.expander("Upload a new version" if master else "Upload your resume", expanded=not master):
        st.caption("Your present file is kept beside the new one as earlier_resume. Applications already prepared stay as they are.")
        upload = st.file_uploader("Word or PDF file", type=["docx", "pdf"])
        if upload and st.button("Use this as my master resume", type="primary"):
            try:
                profile.save_master(upload.getvalue(), upload.name)
                job_store.rescore_all()
                common.flash("New master resume saved, and jobs scored again")
                st.rerun()
            except ValueError as error:
                st.error(str(error))

details = profile.load() or {}
groups = [("About you", "text", ""),
          ("Personal answers", "sensitive", "Used in an application only when the form asks. Never guessed."),
          ("Private", "private", "Never put into an application. For your own reference.")]
with st.form("profile"):
    values = {}
    for title, kind, note in groups:
        st.markdown(f"#### {title}")
        if note:
            st.caption(note)
        columns = st.columns(2)
        for index, (name, label, _) in enumerate(field for field in profile.FIELDS if field[2] == kind):
            values[name] = columns[index % 2].text_input(label, details.get(name, ""))
    if st.form_submit_button("Save profile", type="primary"):
        try:
            float(values["years_experience"] or 0)
        except ValueError:
            st.error("Years of experience must be a number, such as 4 or 4.5.")
        else:
            profile.save(values)
            job_store.rescore_all()
            common.flash("Profile saved, and jobs scored again")
            st.rerun()
