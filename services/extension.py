"""What the browser extension may ask the website. Every request needs the connection code.

The code is shown once, when the user makes it, and only its hash is kept. Approved answers are given out only for
applications the user approved, and nothing is given out for pages of sites that restrict automation.
"""
import base64
import hashlib
import hmac
import secrets

from sqlalchemy import select

from agents import finder, form_answers
from services import applications, boards_rules, db, profile, questions

BLOCKED = "This site restricts automation, so nothing is read or filled in here. Copy your answers from the website instead."
PDF = "application/pdf"
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def new_code():
    """Make a connection code. An earlier one stops working."""
    code = secrets.token_urlsafe(24)
    db.set_setting("extension_token", hashlib.sha256(code.encode()).hexdigest())
    return code


def disconnect():
    db.set_setting("extension_token", "")


def allowed(code):
    kept = db.get_setting("extension_token")
    return bool(kept and code) and hmac.compare_digest(kept, hashlib.sha256(code.encode()).hexdigest())


def _open_application(application_id):
    with db.session() as s:
        application = s.get(db.Application, int(application_id))
    if application is None or not applications.is_approved(application):
        raise ValueError("This application is not approved in its present form. Review it on the website first.")
    if application.submit_state:
        raise ValueError("Submit was already pressed for this application. Check it on the website first.")
    return application


def _same_page(first, second):
    clean = lambda url: url.split("#")[0].split("?")[0].rstrip("/").removesuffix("/apply").removesuffix("/application").lower()
    return clean(first) == clean(second) if first and second else False


def status(data):
    url = str(data.get("url", ""))
    with db.session() as s:
        rows = list(s.scalars(select(db.Application).where(db.Application.status.in_([db.DRAFT, db.APPROVED]),
                                                           db.Application.submit_state == "").order_by(db.Application.updated.desc())))
    # The query part of an address can hold the job's number, so an exact address wins.
    match = next((row.id for row in rows for link in row.job.links if link.url == url), None) or \
        next((row.id for row in rows for link in row.job.links if _same_page(link.url, url) and "?" not in link.url), None)
    return {"blocked": BLOCKED if boards_rules.keep_out(url) else "", "match": match,
            "applications": [{"id": row.id, "code": row.job.code, "title": row.job.title, "company": row.job.company,
                              "approved": applications.is_approved(row)} for row in rows]}


def _clean_fields(fields):
    """The page's fields in a known shape, because they come from outside."""
    kept = []
    for field in list(fields)[:400]:
        texts = {name: str(field.get(name, ""))[:1000] for name in ("tag", "type", "name", "label", "option")}
        flags = {name: bool(field.get(name)) for name in ("filled", "visible", "checked", "required")}
        kept.append({**texts, **flags, "index": int(field["index"]), "options": [str(o)[:300] for o in list(field.get("options") or [])[:300]]})
    return kept


def answers(data):
    if data.get("application"):
        approved, own = _open_application(data["application"]).answers, False
    else:
        details, own = profile.load() or {}, True
        approved = [{"question": label, "answer": details.get(name, ""), "field": name}
                    for name, label, kind in profile.FIELDS if kind != "private"]
    actions, _, left = form_answers.plan(_clean_fields(data.get("fields", [])), [str(x)[:500] for x in data.get("required", [])][:200],
                                         approved, use_saved=True)
    for label, choices in left:
        questions.note(label, choices)  # asked once on the website, for next time
    if not own:
        applications.add_event(int(data["application"]), f"The browser extension filled in {len(actions)} fields. You submit it yourself.")
        applications.form_opened(int(data["application"]))
    return {"actions": actions, "left": [label[:200] for label, _ in left]}


def files(data):
    application = _open_application(data["application"])
    places = form_answers.uploads(_clean_fields(data.get("uploads", [])))
    resume, letter = applications.files_to_send(application) if places else (None, None)
    return {"files": [{"index": places[kind], "name": item[0], "type": PDF if item[0].endswith(".pdf") else WORD,
                       "data": base64.b64encode(item[1]).decode()}
                      for kind, item in (("resume", resume), ("letter", letter)) if item and kind in places]}


def save(data):
    url, text = str(data.get("url", "")), str(data.get("text", ""))
    if boards_rules.keep_out(url):
        raise ValueError(BLOCKED)
    if finder.boards.parse_link(url) and finder.boards.parse_link(url)[2]:
        job_id, is_new = finder.add_pasted("", "", url, "")
    else:
        job_id, is_new = finder.add_page_text(f"{data.get('title', '')}\n{text}"[:40000], url)
    with db.session() as s:
        job = s.get(db.Job, job_id)
        return {"message": f"{'Saved' if is_new else 'Already saved'} as {job.code}: {job.title} at {job.company}, {job.score}% match."}


def applied(data):
    application = _open_application(data["application"])
    applications.set_status(application.id, db.APPLIED, "Marked in the browser extension")
    return {"message": f"{application.job.code} is now marked as applied."}


def confirmed(data):
    """The extension saw the site's thank-you message in the tab whose form it had filled in."""
    application = _open_application(data["application"])
    if not application.form_opened:
        raise ValueError("No form was filled in for this application.")
    words = " ".join(str(data.get("words", "")).split())[:200]
    sent = applications.confirm_sent(application.id, f"the site showed “{words}” at {str(data.get('url', '')).split('?')[0][:300]}")
    return {"sent": sent}


ACTIONS = {"status": status, "answers": answers, "files": files, "save": save, "applied": applied, "confirmed": confirmed}


def answer(action, code, data):
    """Handle one request. Returns (web status, answer)."""
    if not allowed(code):
        return 401, {"error": "Not connected"}
    if action not in ACTIONS:
        return 404, {"error": "Unknown request"}
    if action != "status" and boards_rules.keep_out(str(data.get("url", ""))):
        return 200, {"error": BLOCKED}
    try:
        return 200, ACTIONS[action](data)
    except (ValueError, LookupError, RuntimeError, TypeError, AttributeError) as error:
        plain = str(error) if type(error) in (ValueError, LookupError) or isinstance(error, RuntimeError) else ""
        return 200, {"error": plain or "The page could not be handled."}
