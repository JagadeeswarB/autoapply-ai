
import os
import requests

from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("SERPAPI_KEY")

LOCATION = "Chennai, Tamil Nadu, India"
MAX_JOBS = 10

SEARCH_QUERIES = [
    "Data Scientist",
    "Data Science Engineer",
    "Machine Learning Engineer",
    "Senior Data Scientist"
]


def search_jobs(query):

    url = "https://serpapi.com/search.json"

    params = {
        "engine": "google_jobs",
        "q": query,
        "location": LOCATION,
        "hl": "en",
        "gl": "in",
        "api_key": API_KEY
    }

    response = requests.get(
        url,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    return response.json()


def get_linkedin_jobs():

    all_jobs = {}

    for query in SEARCH_QUERIES:

        print(f"\nSearching LinkedIn jobs: {query}")

        data = search_jobs(query)

        jobs = data.get("jobs_results", [])

        for job in jobs:

            source = job.get("via", "").lower()

            # Keep only jobs identified as LinkedIn
            if "linkedin" not in source:
                continue

            # Remove duplicates
            job_id = job.get("job_id")

            if not job_id:
                job_id = (
                    job.get("title", "") + "_" +
                    job.get("company_name", "")
                ).lower()

            all_jobs[job_id] = job

    return list(all_jobs.values())


def get_application_link(job):

    # Prefer LinkedIn application link
    for option in job.get("apply_options", []):

        title = option.get("title", "").lower()
        link = option.get("link", "")

        if "linkedin" in title:
            return link

    # Fallback to LinkedIn job share link
    return job.get("share_link", "Not available")


def print_jobs(jobs):

    print("\n" + "=" * 90)
    print("TOP 10 LINKEDIN DATA SCIENCE JOBS - CHENNAI")
    print("=" * 90)

    if not jobs:
        print("\nNo LinkedIn jobs found.")
        return

    for index, job in enumerate(jobs[:MAX_JOBS], start=1):

        title = job.get("title", "N/A")
        company = job.get("company_name", "N/A")
        location = job.get("location", "N/A")

        posted = job.get(
            "detected_extensions", {}
        ).get("posted_at", "N/A")

        description = job.get(
            "description", "No description available"
        )

        application_link = get_application_link(job)

        print("\n" + "=" * 90)
        print(f"JOB #{index}")
        print("=" * 90)

        print(f"Title       : {title}")
        print(f"Company     : {company}")
        print(f"Location    : {location}")
        print(f"Posted      : {posted}")

        print("\nJOB DESCRIPTION")
        print("-" * 90)
        print(description)

        print("\nAPPLICATION LINK")
        print("-" * 90)
        print(application_link)

    print("\n" + "=" * 90)
    print(f"Total LinkedIn jobs found : {len(jobs)}")
    print(f"Jobs displayed            : {min(len(jobs), MAX_JOBS)}")
    print("=" * 90)


def main():

    if not API_KEY:
        print("ERROR: SERPAPI_KEY not found in .env")
        return

    try:
        jobs = get_linkedin_jobs()
        print_jobs(jobs)

    except requests.exceptions.RequestException as error:
        print("API request failed:", error)

    except Exception as error:
        print("Unexpected error:", error)


if __name__ == "__main__":
    main()
