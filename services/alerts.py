"""Jobs from the job-alert emails that sites send to the user.

Only the email in the user's own mailbox is read. Its links are never opened, and only the jobs are kept, not the email.
An alert has no full description, so the user pastes that before a resume is tailored.
"""
import email
import re
from datetime import datetime, timedelta
from email.utils import parseaddr
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

from services import db, job_store
from services.matching import title_points

SENDERS = {"linkedin.com": "LinkedIn", "naukri.com": "Naukri", "indeed.com": "Indeed", "foundit.in": "Foundit", "glassdoor.com": "Glassdoor"}
BUTTON = re.compile(r"^(view|see|apply|save|show|open|easy apply|actively|be an early|new|promoted|unsubscribe|\d+ (school|connection|alum)|\W*$)", re.I)
MOST_EMAILS = 40


def sender_site(address):
    domain = address.rpartition("@")[2].lower()
    return next((name for site, name in SENDERS.items() if domain == site or domain.endswith("." + site)), "")


def job_address(url):
    """(site, number, clean address) of a job link, or None. Tracking parts are dropped."""
    parts = urlsplit(url)
    query, host = parse_qs(parts.query), (parts.hostname or "").lower()
    if inner := next((query[name][0] for name in ("url", "u", "redirect") if query.get(name, [""])[0].startswith("https://")), ""):
        parts = urlsplit(inner)
        query, host = parse_qs(parts.query), (parts.hostname or "").lower()
    ends = lambda site: host == site or host.endswith("." + site)
    if ends("linkedin.com") and (found := re.search(r"/jobs/view/(?:[^/]*-)?(\d{6,})", parts.path)):
        return "LinkedIn", found.group(1), f"https://www.linkedin.com/jobs/view/{found.group(1)}/"
    if ends("naukri.com") and (found := re.match(r"/job-listings-.*?(\d{9,})$", parts.path)):
        return "Naukri", found.group(1), f"https://www.naukri.com{parts.path}"
    if ends("indeed.com") and re.fullmatch(r"[0-9a-f]{12,20}", query.get("jk", [""])[0]):
        return "Indeed", query["jk"][0], f"https://{host}/viewjob?jk={query['jk'][0]}"
    if ends("foundit.in") and (found := re.search(r"/job/.*?(\d{6,})", parts.path)):
        return "Foundit", found.group(1), f"https://www.foundit.in{parts.path}"
    if ends("glassdoor.com") and re.fullmatch(r"\d{6,}", (query.get("jobListingId") or query.get("jl") or [""])[0]):
        number = (query.get("jobListingId") or query["jl"])[0]
        return "Glassdoor", number, f"https://www.glassdoor.com/job-listing/?jl={number}"
    return None


class _Reader(HTMLParser):
    """Splits an email into lines, each with the job link it belongs to."""
    BREAKS = {"p", "div", "tr", "td", "table", "br", "li", "h1", "h2", "h3", "a", "span"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines, self.words, self.hidden, self.job = [], [], 0, None

    def _flush(self):
        text = " ".join(" ".join(self.words).split())
        if text:
            self.lines.append((self.job, text[:300]))
        self.words = []

    def handle_starttag(self, tag, attributes):
        if tag in ("style", "script", "head"):
            self.hidden += 1
        if tag in self.BREAKS and tag != "span":
            self._flush()
        if tag == "a" and (found := job_address(dict(attributes).get("href") or "")):
            self.job = found

    def handle_endtag(self, tag):
        if tag in ("style", "script", "head"):
            self.hidden = max(0, self.hidden - 1)
        if tag in self.BREAKS and tag != "span":
            self._flush()

    def handle_data(self, data):
        if not self.hidden:
            self.words.append(data)


def jobs_in(html):
    """The jobs an alert lists: title, company, location and link. A job without a clear title and company is left out."""
    reader = _Reader()
    reader.feed(html)
    reader.close()
    reader._flush()
    groups = {}
    for job, text in reader.lines:
        if job and not BUTTON.match(text) and text not in groups.setdefault(job, []):
            groups[job].append(text)
    found = []
    for (site, number, url), lines in groups.items():
        if len(lines) < 2:
            continue
        title, place = lines[0], [piece.strip() for piece in re.split(r"\s+[·•|]\s+", lines[1]) if piece.strip()]
        company, location = place[0], place[1] if len(place) > 1 else lines[2] if len(lines) > 2 else ""
        if 3 < len(title) <= 150 and len(company) <= 100 and re.search(r"[a-z]", title, re.I):
            found.append({"site": site, "number": number, "url": url, "title": title, "company": company,
                          "location": location if len(location) <= 80 else ""})
    return found


def _html(message):
    for part in message.walk():
        if part.get_content_type() == "text/html" and not part.get_filename():
            data = part.get_payload(decode=True) or b""
            try:
                return data.decode(part.get_content_charset() or "utf-8", "replace")
            except LookupError:
                return data.decode("utf-8", "replace")
    return ""


def read(box, progress=lambda text: None):
    """Save the suitable jobs from new alert emails. Returns how many jobs are new."""
    if not db.get_setting("mail_alerts"):
        return 0
    done, new = list(db.get_setting("alerts_read")), 0
    first = datetime.now() - timedelta(days=7)
    month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[first.month - 1]
    numbers = []
    for site in SENDERS:
        numbers += box.uid("SEARCH", f'(SINCE {first.day:02d}-{month}-{first.year} FROM "{site}")')[1][0].split()
    numbers = list(dict.fromkeys(numbers))[-300:]
    if not numbers:
        return 0
    progress("Reply reader: looking for job alerts")
    wanted = []
    for answer in box.uid("FETCH", b",".join(numbers).decode(), "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID)])")[1]:
        if not isinstance(answer, tuple):
            continue
        head, number = email.message_from_bytes(answer[1]), re.search(rb"UID (\d+)", answer[0])
        key = str(head.get("Message-ID") or "").strip()[:200]
        if number and key and key not in done and sender_site(parseaddr(str(head.get("From") or ""))[1]) and \
                re.search(r"\bjobs?\b|hiring|opening|vacanc|scientist|engineer|analyst|developer", str(head.get("Subject") or ""), re.I):
            wanted.append((number.group(1).decode(), key))
    roles = db.get_setting("search_queries")
    for number, key in wanted[-MOST_EMAILS:]:
        for answer in box.uid("FETCH", number, "(BODY.PEEK[]<0.400000>)")[1]:
            if isinstance(answer, tuple):
                for job in jobs_in(_html(email.message_from_bytes(answer[1]))):
                    if title_points(job["title"], roles) >= 50:
                        new += job_store.save(job["title"], job["company"], "", job["location"], [(job["site"], job["url"])], kind="alert",
                                              external_id=f"{job['site']}{job['number']}")[1]
        done.append(key)
    db.set_setting("alerts_read", done[-400:])
    return new
