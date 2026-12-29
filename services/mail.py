"""Finds employers' answers in the user's mailbox.

It signs in over IMAP with an app password that the user makes for this website. The mailbox is opened read-only, so
nothing is marked, moved, deleted or sent. Only the sender, subject and a short part of emails that belong to an
application are kept. Fixed rules sort them, no AI model sees them, and a status changes only when the user agrees.
"""
import email
import imaplib
import re
from datetime import datetime, timedelta
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime

from sqlalchemy import select

from agents.boards import plain_text
from services import applications, db, keys

SERVERS = {"gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com", "yahoo.com": "imap.mail.yahoo.com",
           "yahoo.in": "imap.mail.yahoo.com", "yahoo.co.in": "imap.mail.yahoo.com", "icloud.com": "imap.mail.me.com",
           "zohomail.in": "imap.zoho.in", "zohomail.com": "imap.zoho.com"}
NEWEST = 2000        # the most emails whose headers are read in one check
EARLIEST_DAYS = 90
BODY_BYTES = 80000
HOURS_BETWEEN = 3
LABELS = {"received": "They got your application", "interview": "Interview or test", "offer": "Offer", "rejected": "Rejected",
          "other": "Needs a look"}
SUGGESTS = {"interview": db.INTERVIEW, "offer": db.OFFER, "rejected": db.REJECTED, "received": db.APPLIED}

REJECTED = re.compile(
    r"(not (be )?(moving|move|proceeding|proceed|progressing|progress|going|taking)[^.]{0,30}(forward|ahead|further|with your|your application)|"
    r"(decided|chosen|chose|elected) (not )?to (pursue|proceed with|move forward with|go with|continue with) (an)?other|"
    r"not (been )?(selected|shortlisted|successful)|unsuccessful|regret to inform|"
    r"(position|role|vacancy) (has|have) (now )?been (filled|closed)|other candidates (who|whose)|no longer (being )?consider)", re.I)
OFFER = re.compile(r"(pleased|happy|delighted|excited|thrilled) to (offer you|extend)|\b(offer letter|letter of offer|job offer|your offer)\b", re.I)
INTERVIEW = re.compile(
    r"\b(invit\w+|schedul\w+|book|arrange|set up|availab\w+|slot)\b[^.]{0,80}\b(interview|call|chat|conversation|meeting|discussion)\b|"
    r"\binterview\b[^.]{0,60}\b(invit\w+|schedul\w+|confirm\w+|availab\w+|slot|round)|"
    r"\b(complete|take|start)\b[^.]{0,40}\b(assessment|coding (test|challenge)|online test|hackerrank|codility|hackerearth)|"
    r"calendly\.com|shortlisted", re.I)
RECEIVED = re.compile(r"(thank(s| you) for (your )?(applying|application|interest|submitting)|(received|got) your application|"
                      r"application (has been |was |is )?(successfully )?(received|submitted|sent))", re.I)
ABOUT_WORK = re.compile(r"\b(appl(y|ied|ying|ication)|interview|candida\w+|position|role|recruit\w*|hiring|assessment|offer|job)\b", re.I)
# "If your profile fits, we will schedule an interview" is not an invitation.
CONDITIONAL = re.compile(r"\b(if|should (you|your|we)|may|might|in case|once we)\b", re.I)
ENDINGS = {"inc", "ltd", "limited", "llc", "llp", "pvt", "private", "corp", "corporation", "gmbh", "plc", "co", "company", "india"}


class MailProblem(RuntimeError):
    """The mailbox cannot be read, with a reason the user can act on."""


def server_for(address):
    return SERVERS.get(address.rpartition("@")[2].lower(), "")


def connected():
    return bool(db.get_setting("mail_address") and keys.get(keys.MAIL))


def _open(address, password, server):
    try:
        box = imaplib.IMAP4_SSL(server, 993, timeout=40)
    except OSError:
        raise MailProblem(f"{server} could not be reached. Check the internet connection and the mail server.") from None
    try:
        box.login(address, password)
        if box.select("INBOX", readonly=True)[0] != "OK":
            raise MailProblem("The inbox could not be opened.")
        return box
    except (imaplib.IMAP4.error, UnicodeError):
        # The server's own words are left out, because they can repeat the address.
        _close(box)
        raise MailProblem("The mail server did not accept this address and app password.") from None


def _close(box):
    try:
        box.logout()
    except (OSError, imaplib.IMAP4.error):
        pass


def connect(address, password, server=""):
    """Test the sign-in once, then keep it. The app password goes only into the .env file."""
    address, password = address.strip(), "".join(password.split())  # Google shows it with spaces
    server = (server.strip() or server_for(address)).lower()
    if not re.fullmatch(r"[^@\s\"\\]+@[\w.-]+\.\w+", address):
        raise ValueError("Type your full email address.")
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", server):
        raise ValueError("Type your mail server, such as imap.example.com.")
    if server == "imap.gmail.com" and not re.fullmatch(r"[a-z]{16}", password, re.I):
        raise ValueError("A Google app password has 16 letters. Do not use your normal Google password here.")
    if not password:
        raise ValueError("Paste the app password.")
    _close(_open(address, password, server))
    keys.save(keys.MAIL, password)
    db.set_setting("mail_address", address)
    db.set_setting("mail_server", server)


def disconnect():
    keys.save(keys.MAIL, "")
    db.set_setting("mail_address", "")
    db.set_setting("mail_problem", "")


# ---------- reading ----------

def _header(message, name):
    try:
        return " ".join(str(make_header(decode_header(message.get(name) or ""))).split())
    except (LookupError, UnicodeError, ValueError):
        return " ".join(str(message.get(name) or "").split())


def _body(message):
    """The readable text of an email. Attachments are never opened."""
    plain, rich = "", ""
    for part in message.walk():
        if part.is_multipart() or part.get_filename():
            continue
        if part.get_content_type() in ("text/plain", "text/html"):
            data = part.get_payload(decode=True) or b""
            try:
                text = data.decode(part.get_content_charset() or "utf-8", "replace")
            except LookupError:
                text = data.decode("utf-8", "replace")
            if part.get_content_type() == "text/plain":
                plain = plain or text
            else:
                rich = rich or plain_text(text)
    return plain if len(plain.strip()) > 40 else rich or plain


def sort_email(subject, body):
    """Say what an email is about: rejected, offer, interview, received or other."""
    # Only the newest part counts, not the older emails quoted under it.
    body = re.split(r"\n\s*(?:On .{5,120}wrote:|-{3,} ?Original Message|From: )", body)[0][:6000]
    text = " ".join(f"{subject}. {body}".split())
    if REJECTED.search(text):
        return "rejected"
    certain = ". ".join(part for part in re.split(r"(?<=[.!?])\s+", text) if not CONDITIONAL.search(part))
    for name, rule in (("offer", OFFER), ("interview", INTERVIEW), ("received", RECEIVED)):
        if rule.search(certain):
            return name
    return "other"


def _company_words(company):
    words = [word for word in db.normalise(company).split()]
    while len(words) > 1 and words[-1] in ENDINGS:
        words.pop()
    return " ".join(words)


def _names(company, name, address, subject):
    """Whether an email's sender or subject names the company."""
    words = _company_words(company)
    if len(words) < 2:
        return False
    domain = address.rpartition("@")[2].lower()
    labels = re.split(r"[.-]", domain) + domain.split(".")
    if words.replace(" ", "") in labels:
        return True
    inside = lambda text: f" {words} " in f" {db.normalise(text)} "
    return bool(inside(name) or inside(subject) and ABOUT_WORK.search(subject))


def _best(candidates, subject, body, sent):
    """The application an email belongs to, when the user applied more than once at a company."""
    text = db.normalise(f"{subject} {body}")
    in_time = [item for item in candidates if (item.applied_on or item.created.date()) <= sent.date()] or candidates
    named = [item for item in in_time if db.normalise(item.job.title) in text]
    return max(named or in_time, key=lambda item: (item.status != db.DRAFT, item.applied_on or item.created.date(), item.id))


def _waiting(s):
    """Applications that an employer may still answer."""
    rows = s.scalars(select(db.Application).where(db.Application.status.in_(
        [db.APPLIED, db.INTERVIEW, db.OFFER, db.APPROVED, db.DRAFT]) | (db.Application.submit_state == "unknown")))
    return list(rows)


def check(progress=lambda text: None):
    """Look for new answers. Returns one line for the task list."""
    if not connected():
        raise MailProblem("Connect your mailbox on the Replies page first.")
    with db.session() as s:
        waiting = _waiting(s)
        known = set(s.scalars(select(db.Reply.message_id)))
    db.set_setting("mail_checked", datetime.now().isoformat())
    if not waiting:
        return "No sent applications to check yet"
    progress("Reply reader: opening your inbox, read-only")
    address = db.get_setting("mail_address")
    try:
        box = _open(address, keys.get(keys.MAIL), db.get_setting("mail_server"))
    except MailProblem as error:
        db.set_setting("mail_problem", str(error))
        raise
    db.set_setting("mail_problem", "")
    try:
        found = _read(box, waiting, known, address, progress)
    except (imaplib.IMAP4.error, OSError):
        raise MailProblem("The mail server stopped answering. It will be tried again later.") from None
    finally:
        _close(box)
    return f"{found} new {'reply' if found == 1 else 'replies'} found" if found else "No new replies"


def _read(box, waiting, known, own_address, progress):
    first = min(item.applied_on or item.created.date() for item in waiting)
    first = max(first, (datetime.now() - timedelta(days=EARLIEST_DAYS)).date())
    month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[first.month - 1]
    numbers = box.uid("SEARCH", f"(SINCE {first.day:02d}-{month}-{first.year})")[1][0].split()[-NEWEST:]
    found = 0
    for start in range(0, len(numbers), 200):
        progress(f"Reply reader: checking {min(start + 200, len(numbers))} of {len(numbers)} recent emails")
        batch = b",".join(numbers[start:start + 200]).decode()
        for answer in box.uid("FETCH", batch, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID)])")[1]:
            if not isinstance(answer, tuple):
                continue
            head = email.message_from_bytes(answer[1])
            name, sender = parseaddr(_header(head, "From"))
            subject, key = _header(head, "Subject"), _header(head, "Message-ID")[:400]
            number = re.search(rb"UID (\d+)", answer[0])
            if not key or key in known or not number or sender.lower() == own_address.lower():
                continue
            candidates = [item for item in waiting if _names(item.job.company, name, sender, subject)]
            if not candidates:
                continue
            body = _fetch_body(box, number.group(1).decode())
            kind = sort_email(subject, body)
            if kind == "other" and not ABOUT_WORK.search(f"{subject} {body[:1500]}"):
                continue  # a newsletter or an order from the same company
            best = _best(candidates, subject, body, _when(head))
            if kind == "other" and best.status == db.DRAFT:
                continue  # nothing was sent yet, so this is about something else
            known.add(key)
            number = _save(key, best, kind, name or sender, sender, subject, body, _when(head))
            if kind == "received" and _certain(best, candidates, f"{subject} {body}", _when(head)) and \
                    applications.confirm_sent(best.id, f"the email “{subject[:200]}”", _when(head).date()):
                set_state(number, "accepted")
            else:
                found += 1
    return found


def _certain(application, candidates, text, sent):
    """Whether a receipt is surely for this application: approved before the email came, and the only one whose title it names."""
    named = [item for item in candidates if f" {db.normalise(item.job.title)} " in f" {db.normalise(text)} "]
    return bool(application.status == db.APPROVED and application.approved_at and sent >= application.approved_at
                and [item.id for item in named] == [application.id])


def _fetch_body(box, number):
    for answer in box.uid("FETCH", number, f"(BODY.PEEK[]<0.{BODY_BYTES}>)")[1]:
        if isinstance(answer, tuple):
            return _body(email.message_from_bytes(answer[1]))
    return ""


def _when(head):
    try:
        moment = parsedate_to_datetime(head.get("Date"))
        return moment.astimezone().replace(tzinfo=None) if moment.tzinfo else moment
    except (TypeError, ValueError):
        return datetime.now()


def _save(key, application, kind, name, sender, subject, body, at):
    with db.session() as s:
        row = db.Reply(message_id=key, application_id=application.id, kind=kind, sender=f"{name} <{sender}>"[:300],
                       subject=subject[:500], snippet=" ".join(body.split())[:400], at=at)
        s.add(row)
        s.flush()
        number = row.id
    applications.add_event(application.id, f"Email found: {subject[:200]}")
    return number


# ---------- the user's decision ----------

def suggestion(reply):
    """The status this email points to, or an empty text when it changes nothing."""
    status, application = SUGGESTS.get(reply.kind, ""), reply.application
    if reply.kind == "received":
        return status if application.status in (db.DRAFT, db.APPROVED) or application.submit_state == "unknown" else ""
    return "" if status == application.status else status


def new_replies():
    with db.session() as s:
        return list(s.scalars(select(db.Reply).where(db.Reply.state == "new").order_by(db.Reply.at.desc())))


def everything():
    with db.session() as s:
        return list(s.scalars(select(db.Reply).order_by(db.Reply.at.desc()).limit(200)))


def accept(reply_id, status=""):
    """The user agrees with an email's meaning, so its application moves on."""
    with db.session() as s:
        reply = s.get(db.Reply, reply_id)
        application, wanted, proof = reply.application, status or suggestion(reply), f"Email: {reply.subject}"[:500]
    if wanted:
        if application.submit_state == "unknown":
            applications.settle_submit(application.id, True)
        elif application.applied_on is None:
            # An answer from the employer proves that it was sent, even if it was never marked here.
            applications.set_status(application.id, db.APPLIED, proof, elsewhere=True, applied_on=reply.at.date())
        applications.set_status(application.id, wanted, proof)
    set_state(reply_id, "accepted")


def set_state(reply_id, state):
    with db.session() as s:
        s.get(db.Reply, reply_id).state = state


def due(now=None):
    """Whether it is time to look again."""
    last = db.get_setting("mail_checked")
    now = now or datetime.now()
    return connected() and (not last or now - datetime.fromisoformat(last) >= timedelta(hours=HOURS_BETWEEN))
