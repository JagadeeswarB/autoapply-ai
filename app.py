
import streamlit as st

from job_search import get_linkedin_jobs, get_application_link
from orchestration.resume_workflow import (
    latest_report, save_job, tailor_resume, tailor_with_hermes
)
from services import paths

# -----------------------------------
# PAGE CONFIGURATION
# -----------------------------------

st.set_page_config(
    page_title="AutoApply AI | Job Search",
    page_icon="💼",
    layout="wide"
)

# -----------------------------------
# CUSTOM CSS
# -----------------------------------

st.markdown("""
<style>
    .main-title {
        font-size: 32px;
        font-weight: 700;
        margin-bottom: 0;
    }

    .sub-title {
        color: #888888;
        font-size: 15px;
        margin-bottom: 25px;
    }

    .job-card {
        padding: 20px;
        border: 1px solid rgba(128,128,128,0.3);
        border-radius: 12px;
        margin-bottom: 12px;
    }

    .job-company {
        color: #888888;
        font-size: 14px;
    }
</style>
""", unsafe_allow_html=True)


# -----------------------------------
# HEADER
# -----------------------------------

st.markdown(
    '<div class="main-title">💼 AutoApply AI</div>',
    unsafe_allow_html=True
)

st.markdown(
    '<div class="sub-title">'
    'Discover and explore relevant LinkedIn job opportunities'
    '</div>',
    unsafe_allow_html=True
)

st.divider()


# -----------------------------------
# SIDEBAR
# -----------------------------------

st.sidebar.title("Job Search Settings")

st.sidebar.text_input(
    "Job Location",
    value="Chennai, Tamil Nadu, India",
    disabled=True
)

st.sidebar.text_input(
    "Target Experience",
    value="4 Years",
    disabled=True
)

st.sidebar.text_input(
    "Job Category",
    value="Data Science",
    disabled=True
)

use_hermes = st.sidebar.checkbox(
    "Run through Hermes",
    value=False,
    help="Experimental: it has not yet finished a run on this computer. "
         "When off, Python runs the same steps and checks directly."
)

if not paths.get_master_file():
    st.sidebar.warning(
        "No master resume. Save it as "
        "data/default_resume/master_resume.docx (or .pdf)."
    )

st.sidebar.info(
    "Currently searching LinkedIn listings through Google Jobs."
)

# -----------------------------------
# JOB FETCHING
# -----------------------------------

@st.cache_data(ttl=1800, show_spinner=False)
def fetch_jobs():
    return get_linkedin_jobs()


def show_tailored_resume(report):
    """Show what changed, what was rejected, and the download button."""

    score = report["match"]["score"]
    missing = (
        report["match"]["required_skills"]["missing"]
        + report["match"]["preferred_skills"]["missing"]
    )

    st.write(
        "**Job keywords found in your resume:** "
        + ("not scored" if score is None else f"{score}%")
    )

    if missing:
        st.write("**In the job but not in your resume:** " + ", ".join(missing))

    for problem in report["problems"]:
        st.error(problem)

    for note in report["notes"]:
        st.info(note)

    accepted = [c for c in report["changes"] if c["accepted"]]
    rejected = [c for c in report["changes"] if not c["accepted"]]

    with st.expander(f"Review the changes ({len(accepted)})"):
        for change in accepted:
            st.caption(change["section"].capitalize())
            st.text("Before: " + change["before"])
            st.text("After:  " + change["after"])

    if rejected:
        with st.expander(f"Rejected by the fact check ({len(rejected)})"):
            st.caption("Your original text was kept for these lines.")
            for change in rejected:
                st.text("Original:  " + change["before"])
                st.text("Suggested: " + (change["after"] or "none"))
                st.text("Reason:    " + "; ".join(change["problems"]))

    file_path = paths.OUTPUT_DIR / report["file"]

    if file_path.exists():
        st.caption("Read the changes before you send this resume.")
        st.download_button(
            "Download tailored resume",
            data=file_path.read_bytes(),
            file_name=report["file"],
            key=f"download_{report['job_id']}"
        )


if "jobs" not in st.session_state:
    st.session_state.jobs = None


col1, col2 = st.columns([5, 1])

with col1:
    st.subheader("LinkedIn Job Opportunities")

with col2:
    refresh = st.button(
        "🔄 Refresh Jobs",
        use_container_width=True
    )


if refresh:
    fetch_jobs.clear()
    st.session_state.jobs = None


if st.session_state.jobs is None:

    with st.spinner("Searching LinkedIn jobs..."):
        try:
            st.session_state.jobs = fetch_jobs()

        except Exception as error:
            st.error(f"Unable to fetch jobs: {error}")
            st.stop()


jobs = st.session_state.jobs or []


# -----------------------------------
# METRICS
# -----------------------------------

col1, col2, col3 = st.columns(3)

with col1:
    st.metric("Total Jobs Found", len(jobs))

with col2:
    st.metric("Jobs Displayed", min(len(jobs), 10))

with col3:
    st.metric("Location", "Chennai")


st.divider()


# -----------------------------------
# SEARCH AND FILTER
# -----------------------------------

search_col, company_col = st.columns(2)

with search_col:
    search_text = st.text_input(
        "🔍 Search job title",
        placeholder="Data Scientist, ML Engineer..."
    )

with company_col:
    companies = sorted(set(
        job.get("company_name", "Unknown")
        for job in jobs
    ))

    selected_company = st.selectbox(
        "Filter by company",
        ["All Companies"] + companies
    )


# -----------------------------------
# FILTER JOBS
# -----------------------------------

filtered_jobs = []
seen_jobs = set()

for job in jobs:

    title = job.get("title", "")
    company = job.get("company_name", "")

    if search_text and search_text.lower() not in title.lower():
        continue

    if (
        selected_company != "All Companies"
        and company != selected_company
    ):
        continue

    # The same listing can come back twice with different Google ids.
    identity = (title, company, job.get("description"))

    if identity in seen_jobs:
        continue

    seen_jobs.add(identity)
    filtered_jobs.append(job)


# -----------------------------------
# DISPLAY JOBS
# -----------------------------------

st.subheader(f"Available Jobs ({len(filtered_jobs)})")

if not filtered_jobs:

    st.warning("No matching jobs found.")

else:

    for index, job in enumerate(filtered_jobs[:10], start=1):

        title = job.get("title", "Untitled Role")
        company = job.get("company_name", "Unknown Company")
        location = job.get("location", "Location not available")

        posted = job.get(
            "detected_extensions", {}
        ).get("posted_at", "Not specified")

        description = job.get(
            "description", "No job description available."
        )

        application_url = get_application_link(job)

        with st.container(border=True):

            # Job heading
            st.markdown(f"### {index}. {title}")

            st.caption(f"🏢 {company}")

            # Job details
            col1, col2 = st.columns(2)

            with col1:
                st.write(f"📍 **Location:** {location}")

            with col2:
                st.write(f"🕒 **Posted:** {posted}")

            st.divider()

            # Job description
            with st.expander("📄 View Full Job Description"):

                st.write(description)

            # Tailored resume
            job_id = save_job(job)

            if st.button(
                "Tailor my resume",
                key=f"tailor_{job_id}",
                disabled=not paths.get_master_file()
            ):
                with st.status(
                    "Tailoring your resume. This takes several minutes.",
                    expanded=True
                ) as status:
                    try:
                        if use_hermes:
                            tailor_with_hermes(job_id)
                        else:
                            tailor_resume(job_id, st.write)
                        status.update(label="Resume ready", state="complete")

                    except Exception as error:
                        status.update(label="Tailoring failed", state="error")
                        st.error(str(error))

            report = latest_report(job_id)

            if report:
                show_tailored_resume(report)

            # Application link
            if (
                application_url
                and application_url != "Not available"
            ):
                st.link_button(
                    "Apply for this Job ↗",
                    application_url,
                    use_container_width=False
                )
            else:
                st.caption("Application link not available.")


# -----------------------------------
# FOOTER
# -----------------------------------

st.divider()

st.caption(
    "AutoApply AI | Job discovery prototype | "
    "Data sourced through Google Jobs / SerpApi"
)
