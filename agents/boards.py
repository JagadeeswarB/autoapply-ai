"""Read open jobs from the public job lists of Greenhouse, Lever and Ashby. No key or login is used."""
import html
import re
from urllib.parse import parse_qs, urlsplit

import requests

NAMES = {"greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby"}
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
HOSTS = {"boards.greenhouse.io": "greenhouse", "job-boards.greenhouse.io": "greenhouse",
         "job-boards.eu.greenhouse.io": "greenhouse", "boards.eu.greenhouse.io": "greenhouse",
         "jobs.lever.co": "lever", "jobs.ashbyhq.com": "ashby"}


def parse_link(url):
    """Return (kind, company token, job id or None) for a career page address, or None."""
    url = url.strip()
    parts = urlsplit(url if "://" in url else "https://" + url)
    kind = HOSTS.get((parts.hostname or "").lower())
    if not kind:
        return None
    steps = [step for step in parts.path.split("/") if step]
    if kind == "greenhouse" and steps[:1] == ["embed"]:
        query = parse_qs(parts.query)
        steps = query.get("for", [])[:1] + (["jobs", query["token"][0]] if "token" in query else [])
    if not steps or not TOKEN.fullmatch(steps[0]):
        return None
    rest = steps[2:3] if kind == "greenhouse" and steps[1:2] == ["jobs"] else steps[1:2] if kind != "greenhouse" else []
    job_id = rest[0] if rest and re.fullmatch(r"[\w-]{4,60}", rest[0]) else None
    return kind, steps[0], job_id


def _get(url):
    try:
        response = requests.get(url, timeout=45, headers={"User-Agent": "Mozilla/5.0 (personal job tracker)"})
    except requests.RequestException as error:
        raise RuntimeError(f"The career page could not be reached ({type(error).__name__}).") from None
    if response.status_code == 404:
        raise LookupError("No public job list was found at this address.")
    if response.status_code != 200:
        raise RuntimeError(f"The career page answered with error {response.status_code}.")
    return response.json()


def plain_text(markup):
    text = html.unescape(html.unescape(markup or ""))
    text = re.sub(r"(?is)<(script|style).*?</\1>", "", text)
    text = re.sub(r"(?i)<li[^>]*>", "\n- ", text)
    text = re.sub(r"(?i)</(p|div|h\d|ul|ol|li)>|<br\s*/?>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).replace("\xa0", " ")
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


def _greenhouse_pay(job):
    ranges = [item for item in job.get("pay_input_ranges") or [] if item.get("min_cents") and item.get("max_cents")]
    if not ranges or len({item.get("currency_type") for item in ranges}) > 1:
        return ""
    low, high = min(item["min_cents"] for item in ranges) // 100, max(item["max_cents"] for item in ranges) // 100
    return f"{ranges[0].get('currency_type') or ''} {low:,} to {high:,} a year".strip() if low >= 5000 else ""


def _greenhouse(token, job):
    return {"external_id": str(job["id"]), "title": job["title"].strip(),
            "location": (job.get("location") or {}).get("name") or "", "url": job["absolute_url"],
            "posted": (job.get("first_published") or job.get("updated_at") or "")[:10],
            "description": plain_text(job.get("content")), "salary": _greenhouse_pay(job), "employment_type": "",
            "company": (job.get("company_name") or "").strip()}


def _lever(token, job):
    categories = job.get("categories") or {}
    lists = "\n\n".join(f"{part.get('text', '')}\n{plain_text(part.get('content'))}" for part in job.get("lists") or [])
    pay = job.get("salaryRange") or {}
    remote = " (remote)" if job.get("workplaceType") == "remote" else ""
    places = categories.get("allLocations") or [categories.get("location") or ""]
    return {"external_id": job["id"], "title": job["text"].strip(), "location": "; ".join(places)[:250] + remote,
            "url": job["hostedUrl"], "posted": "", "company": "",
            "description": "\n\n".join(filter(None, [job.get("descriptionPlain"), lists, job.get("additionalPlain")])),
            "salary": f"{pay.get('currency', '')} {pay['min']:,} to {pay['max']:,}".strip()
            if pay.get("min") and pay.get("max") else "",
            "employment_type": categories.get("commitment") or ""}


def _ashby(token, job):
    places = [job.get("location") or ""] + [
        place.get("location") or "" for place in job.get("secondaryLocations") or []]
    country = ((job.get("address") or {}).get("postalAddress") or {}).get("addressCountry") or ""
    if country and country not in places[0]:
        places[0] = f"{places[0]}, {country}"
    remote = " (remote)" if job.get("isRemote") else ""
    return {"external_id": job["id"], "title": job["title"].strip(), "location": "; ".join(places)[:250] + remote,
            "url": job["jobUrl"], "posted": (job.get("publishedAt") or "")[:10], "company": "",
            "description": job.get("descriptionPlain") or plain_text(job.get("descriptionHtml")),
            "salary": (job.get("compensation") or {}).get("compensationTierSummary") or "",
            "employment_type": job.get("employmentType") or ""}


def list_jobs(kind, token):
    """Return every open job. Greenhouse descriptions are left empty here, because large boards are slow."""
    if kind not in NAMES or not TOKEN.fullmatch(token):
        raise ValueError("Unknown career page.")
    if kind == "greenhouse":
        return [_greenhouse(token, job) for job in
                _get(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs").get("jobs", [])]
    if kind == "lever":
        return [_lever(token, job) for job in _get(f"https://api.lever.co/v0/postings/{token}?mode=json")]
    data = _get(f"https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=true")
    return [_ashby(token, job) for job in data.get("jobs", []) if job.get("isListed", True)]


def get_job(kind, token, job_id):
    if kind == "greenhouse":
        return _greenhouse(token, _get(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs/{job_id}?pay_transparency=true"))
    if kind == "lever":
        return _lever(token, _get(f"https://api.lever.co/v0/postings/{token}/{job_id}"))
    return next((job for job in list_jobs(kind, token) if job["external_id"] == job_id), None)


def questions(token, job_id):
    """The questions on a Greenhouse form, as (label, required, choices). Uploads are left out."""
    data = _get(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs/{job_id}?questions=true")
    found = []
    for question in data.get("questions") or []:
        fields = [field for field in question.get("fields") or [] if field["type"] not in ("input_file", "input_hidden")]
        if not fields or fields[0]["name"] in ("resume_text", "cover_letter_text"):
            continue
        choices = [value["label"] for value in fields[0].get("values") or []]
        found.append((plain_text(question["label"]), bool(question.get("required")), choices))
    return found


def company_name(kind, token):
    if kind == "greenhouse":
        name = (_get(f"https://boards-api.greenhouse.io/v1/boards/{token}").get("name") or "").strip()
        return re.sub(r"\s*job board$", "", name, flags=re.I) or token
    return token.replace("-", " ").replace("_", " ").title()
