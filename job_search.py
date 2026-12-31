"""Job search through SerpApi's Google Jobs engine. Every query uses one search of the monthly quota.

The website runs this once a day through its worker. Running this file directly also uses the quota.
"""
import requests

from services import keys
from services.matching import INDIA

URL = "https://serpapi.com/search.json"
ACCOUNT_URL = "https://serpapi.com/account.json"
LOCATION = "Chennai, Tamil Nadu, India"
COUNTRIES = {"india": "in", "united states": "us", "united kingdom": "uk", "canada": "ca", "australia": "au",
             "germany": "de", "singapore": "sg", "united arab emirates": "ae", "ireland": "ie", "netherlands": "nl"}
SEARCH_QUERIES = ["Data Scientist", "Data Science Engineer", "Machine Learning Engineer", "Senior Data Scientist"]


def _get(url, params):
    key = keys.get(keys.SERPAPI)
    if not key:
        raise RuntimeError("Add a SerpApi key in Settings to search Google.")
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
    data = _get(URL, {"engine": "google_jobs", "q": query, "location": location, "hl": "en", **country(location)})
    return data.get("jobs_results") or []


def web_search(query, location=LOCATION, recent=True):
    """Return ordinary Google results, from the last week unless recent is False. This also uses one search."""
    data = _get(URL, {"engine": "google", "q": query, "hl": "en", "num": 20, **({"tbs": "qdr:w"} if recent else {}), **country(location)})
    return data.get("organic_results") or []


def country(location):
    last = (location or "").split(",")[-1].strip().lower()
    code = COUNTRIES.get(last) or ("in" if INDIA.search(last) else "")
    return {"gl": code} if code else {}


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
