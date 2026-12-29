"""What the website and the browser extension may do on each site (see GUIDE.md for the reasons).

Lever and Ashby: fill in, and submit in Auto apply. No rule for applicants was found.
Greenhouse: fill in only, and the user submits. The MyGreenhouse agreement bars automated means. It covers that account,
not the companies' own forms, but nothing says that sending without a person is fine, so it is not done.
Workday and other sites: the user signs in there, and the browser extension fills in the page when they press its button.
LinkedIn, Naukri and Indeed restrict automation in their terms, so neither one touches their pages.
"""
import re
from urllib.parse import urlsplit

HOSTS = {"lever": ("jobs.lever.co",), "ashby": ("jobs.ashbyhq.com",),
         "greenhouse": ("job-boards.greenhouse.io", "job-boards.eu.greenhouse.io", "boards.greenhouse.io", "boards.eu.greenhouse.io")}
FORM_PAGE = {"lever": "/apply", "ashby": "/application", "greenhouse": ""}
AUTO = ("lever", "ashby")
KEEP_OUT = ("linkedin.com", "naukri.com", "indeed.com", "my.greenhouse.io")


def form_address(kind, url):
    """The form's address, only when it really is on that service's own site."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in HOSTS.get(kind, ()):
        return None
    path = parts.path.rstrip("/")
    return f"https://{parts.hostname}{path if path.endswith(FORM_PAGE[kind]) else path + FORM_PAGE[kind]}"


def form_link(job, kinds=tuple(HOSTS)):
    """The job's link that leads to a form the website may fill in, or None. Pass AUTO for forms it may also submit."""
    links = sorted((link for link in job.links if link.kind in kinds and form_address(link.kind, link.url)),
                   key=lambda link: link.kind not in AUTO)
    return links[0] if links else None


def keep_out(url):
    """Whether a page belongs to a site that restricts automation. Country sites such as in.indeed.com count too."""
    host = (urlsplit(url).hostname or "").lower()
    return any(host == name or host.endswith("." + name) for name in KEEP_OUT) or bool(re.search(r"(^|\.)indeed\.[a-z.]+$", host))
