"""Job search through SerpApi's Google Jobs engine. Every query uses one search of the monthly quota.

The website runs this once a day through its worker. Running this file directly also uses the quota.
"""
import os

import requests
from dotenv import load_dotenv

load_dotenv()

URL = "https://serpapi.com/search.json"
ACCOUNT_URL = "https://serpapi.com/account.json"
LOCATION = "Chennai, Tamil Nadu, India"
SEARCH_QUERIES = ["Data Scientist", "Data Science Engineer", "Machine Learning Engineer", "Senior Data Scientist"]


def _get(url, params):
    key = os.getenv("SERPAPI_KEY")
    if not key:
        raise RuntimeError("SERPAPI_KEY was not found in the .env file.")
    # The key is part of the address, so an error from requests must never be shown or saved.
    try:
        response = requests.get(url, params={**params, "api_key": key}, timeout=60)
    except requests.RequestException as error:
        raise RuntimeError(f"SerpApi could not be reached ({type(error).__name__}).") from None
    if response.status_code != 200:
        raise RuntimeError(f"SerpApi answered with error {response.status_code}.")
    return response.json()


def search_jobs(query, location=LOCATION):
    """Return the raw Google Jobs results for one query, from every site Google lists."""
    data = _get(URL, {"engine": "google_jobs", "q": query, "location": location, "hl": "en", "gl": "in"})
    return data.get("jobs_results") or []


def searches_left():
    """Ask SerpApi how many searches remain this month. This does not use one."""
    return _get(ACCOUNT_URL, {}).get("total_searches_left")


def apply_links(job):
    """Return (site name, address) for every place a job can be applied for."""
    links = [(option.get("title") or "Website", option["link"])
             for option in job.get("apply_options") or [] if option.get("link")]
    if not links and job.get("share_link"):
        links = [("Google Jobs", job["share_link"])]
    return links


def main():
    for query in SEARCH_QUERIES:
        for job in search_jobs(query):
            print(f"{job.get('title')} | {job.get('company_name')} | {job.get('location')}")
            for name, link in apply_links(job):
                print(f"    {name}: {link}")


if __name__ == "__main__":
    main()
