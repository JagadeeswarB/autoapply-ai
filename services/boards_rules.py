"""Which sites the website may fill in and submit. Everything else is prepared, and the user applies there.

LinkedIn, Naukri and Indeed restrict automation in their terms, and MyGreenhouse bars it. No rule for applicants was
found for Lever and Ashby (see GUIDE.md).
"""
from urllib.parse import urlsplit

HOSTS = {"lever": "jobs.lever.co", "ashby": "jobs.ashbyhq.com"}
FORM_PAGE = {"lever": "/apply", "ashby": "/application"}


def form_address(kind, url):
    """The form's address, only when it really is on Lever's or Ashby's own site."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != HOSTS.get(kind):
        return None
    path = parts.path.rstrip("/")
    return f"https://{parts.hostname}{path if path.endswith(FORM_PAGE[kind]) else path + FORM_PAGE[kind]}"


def form_link(job):
    """The job's link that leads to a form the website may fill in, or None."""
    return next((link for link in job.links if link.kind in HOSTS and form_address(link.kind, link.url)), None)
