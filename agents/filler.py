"""The form filler for Lever and Ashby.

Semi apply: it fills in an approved application and stops before Submit. Auto apply: it presses Submit too, but only
when every required field was filled in. It never solves a CAPTCHA, signs in or agrees to anything for the user. All
other sites stay prepare-only (see services/boards_rules.py).
"""
import re
import time
from urllib.parse import urlsplit

from playwright.sync_api import Error as BrowserError
from playwright.sync_api import sync_playwright

from agents.preparer import answer_for
from services import applications, autopilot, boards_rules, db, paths, questions
from services.boards_rules import HOSTS

KEEP_OPEN_SECONDS = 30 * 60
CONFIRM_SECONDS = 45
SUBMIT = re.compile(r"^\s*submit( your| my)?( application)?\s*$", re.I)
CONFIRMED = re.compile(r"application (was |has been |is )?(successfully )?(submitted|received)|thank(s| you) for (applying|your application)|"
                       r"(we have|we.ve) received your application", re.I)

# Reads each visible field with its label. Nothing is changed.
READ_FIELDS = """() => {
  const seen = el => { const b = el.getBoundingClientRect(), s = getComputedStyle(el);
    return b.width > 1 && b.height > 1 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const text = el => (el ? el.innerText || el.textContent || '' : '').replace(/\\s+/g, ' ').trim();
  const label = el => {
    // Lever writes the question beside the field. The field's own label is only "Yes" or "Type your response".
    const question = el.closest('.application-question');
    const own = question && text(question.querySelector('.application-label'));
    if (own) return own;
    if (['radio', 'checkbox'].includes(el.type)) {
      const group = el.closest('fieldset, [role=group], [role=radiogroup], [class*=fieldEntry]');
      const name = group && text(group.querySelector('legend, label'));
      if (name) return name;
    }
    if (el.labels && el.labels.length) return text(el.labels[0]);
    const by = el.getAttribute('aria-labelledby');
    if (by) return by.split(' ').map(id => text(document.getElementById(id))).join(' ').trim();
    if (el.getAttribute('aria-label')) return el.getAttribute('aria-label');
    const box = el.closest('.application-question, .application-field, [class*=fieldEntry], fieldset');
    return text(box && box.querySelector('.application-label, label, legend')) || el.placeholder || '';
  };
  return [...document.querySelectorAll('input, textarea, select')].map((el, index) => {
    el.setAttribute('data-autoapply', index);
    const name = label(el);
    return {index, tag: el.tagName.toLowerCase(), type: (el.type || '').toLowerCase(), name: el.name || el.id || '',
            label: name.replace(/[*✱]/g, '').trim(), filled: !!el.value, visible: seen(el), checked: !!el.checked,
            option: ['radio', 'checkbox'].includes(el.type) ? text(el.labels && el.labels[0]) || el.value : '',
            options: el.tagName === 'SELECT' ? [...el.options].map(o => o.text.trim()).filter(Boolean) : [],
            required: el.required || el.getAttribute('aria-required') === 'true' || /[*✱]\\s*$/.test(name)};
  });
}"""


# Every question the form marks as required, including ones built without an ordinary field.
REQUIRED_LABELS = """() => [...document.querySelectorAll('label, legend, .application-label')].filter(el => {
  const b = el.getBoundingClientRect();
  return b.width > 1 && b.height > 1 && (/[*✱]\\s*$/.test(el.innerText || '') || /required/i.test(String(el.className)));
}).map(el => el.innerText.replace(/[*✱]/g, '').replace(/\\s+/g, ' ').trim()).filter(Boolean)"""


def blocked_by(page):
    """Return why a person must take over, or an empty text."""
    if page.locator("input[type=password]:visible").count():
        return "The site asks for a login."
    for frame in page.locator("iframe[src*=captcha i], iframe[title*=captcha i], iframe[title*=challenge i]").all():
        box = frame.bounding_box() if frame.is_visible() else None
        # An invisible CAPTCHA badge is normal. A large one is a puzzle for a person.
        if box and box["width"] > 200 and box["height"] > 200:
            return "The site shows a CAPTCHA."
    return ""


def _upload_file(resume_file, answers):
    """The resume under an ordinary name, because the employer sees it. Our own file names hold a job ID."""
    name = next((item["answer"] for item in answers if item.get("field") == "full_name" and item["answer"]), "")
    kind = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return {"name": f"{paths.safe_name(name)}_Resume.docx" if name else "Resume.docx", "mimeType": kind,
            "buffer": resume_file.read_bytes()}


def fill_page(page, answers, resume_file):
    """Fill in the open form from approved answers.

    Returns (labels filled, required questions left). Each question left is (label, choices).
    """
    approved = {item["field"]: item["answer"] for item in answers if item.get("field") and item["answer"]}
    exact = {" ".join(item["question"].lower().split()): item["answer"] for item in answers if item["answer"]}
    done, left = [], {}

    uploads = [field for field in page.evaluate(READ_FIELDS) if field["type"] == "file"]
    upload = next((f for f in uploads if "resume" in f"{f['name']} {f['label']}".lower()
                   or "cv" in f["label"].lower().split()), None)
    if upload:
        page.locator(f"[data-autoapply='{upload['index']}']").set_input_files(_upload_file(resume_file, answers))
        done += ["Resume", upload["label"]]
        page.wait_for_timeout(4000)  # these sites read the resume and may fill in fields themselves

    fields = page.evaluate(READ_FIELDS)
    groups = {}
    for field in fields:
        kind, label = field["type"], field["label"]
        if not field["visible"] or kind in ("hidden", "file", "submit", "button"):
            continue
        if kind in ("radio", "checkbox"):
            groups.setdefault(field["name"] or label, []).append(field)
            continue
        value = exact.get(label.lower()) or answer_for(label, approved)[0]
        if not value and "cover" in label.lower() and field["tag"] == "textarea":
            value = exact.get("cover note", "")
        box = page.locator(f"[data-autoapply='{field['index']}']")
        if value and field["tag"] == "select":
            match = next((option for option in field["options"] if option.lower() == value.lower()), None)
            if match:
                box.select_option(label=match)
            value = match
        elif value:
            box.fill(value)
        if value or field["filled"]:
            done.append(label)
        elif field["required"]:
            left[label or "A field without a name"] = field["options"]
    for members in groups.values():
        label = members[0]["label"]
        options = [member["option"] for member in members if member["option"]]
        # Only the user's own approved answer to exactly this question picks a choice. Consent stays with the user.
        value = "" if questions.CONSENT.search(label) else exact.get(label.lower(), "")
        match = next((member for member in members if value and member["option"].lower() == value.lower()), None)
        if match:
            page.locator(f"[data-autoapply='{match['index']}']").check()
        if match or any(member["checked"] for member in members):
            done.append(label)
        elif any(member["required"] for member in members):
            left[label or "A choice"] = options
    known = {" ".join(label.lower().split()) for label in [*done, *left]}
    for label in page.evaluate(REQUIRED_LABELS):
        if label.lower() not in known and not any(label.lower() in name or name and name in label.lower() for name in known):
            left[label] = []
    return done, list(left.items())


def open_browser(tool, headless=False):
    """Use an installed browser first. Playwright's own Chromium is the last choice."""
    for channel in ("msedge", "chrome", None):
        try:
            return tool.chromium.launch(channel=channel, headless=headless)
        except BrowserError:
            continue
    raise RuntimeError("No browser could be opened for form filling. Install Microsoft Edge or Google Chrome.")


def _checked(application_id, submit):
    """Read an approved application and make sure that this run is allowed."""
    with db.session() as s:
        application = s.get(db.Application, application_id)
        if application is None or not applications.is_approved(application):
            raise ValueError("This application is not approved in its present form.")
        mode = db.get_setting("apply_mode")
        if mode == db.MANUAL:
            raise ValueError("Form filling is turned off. Choose Semi apply or Auto apply in Settings.")
        link = boards_rules.form_link(application.job)
        if link is None:
            raise ValueError("The application link does not lead to a Lever or Ashby form.")
        if link.source_id and s.get(db.Source, link.source_id).mode == "manual":
            raise ValueError("You chose to apply by hand at this company. Change it on the Portals page.")
        if application.submit_state:
            raise ValueError("Submit was already pressed for this application.")
        if submit:
            reasons = autopilot.blockers(s, application)
            if autopilot.sent_today(s) >= db.get_setting("daily_jobs"):
                reasons.append("today's number is reached")
            if reasons:
                raise ValueError("Not sent: " + "; ".join(reasons) + ".")
        return (link.kind, boards_rules.form_address(link.kind, link.url), application.answers,
                applications.resume_path(application.resume), application.job.code)


def fill(application_id, progress, submit=False, headless=False, keep_open=KEEP_OPEN_SECONDS):
    kind, address, answers, resume_file, code = _checked(application_id, submit)
    with sync_playwright() as tool:
        browser = open_browser(tool, headless)
        page = browser.new_page(no_viewport=True)
        try:
            progress("Form filler: opening the form")
            page.goto(address, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)
            if urlsplit(page.url).hostname != HOSTS[kind]:
                raise ValueError("The site sent the form to another address, so nothing was filled in.")
            stop = blocked_by(page)
            done, left = ([], []) if stop else fill_page(page, answers, resume_file)
            if submit:
                return _submit(application_id, page, stop, left, code, progress)
            return _hand_over(application_id, browser, page, stop, done, left, progress, keep_open)
        except BrowserError as error:
            # Closing the window ends the wait with this error, which is the normal way to finish.
            if submit:
                applications.recover_submits()
            if submit or "closed" not in str(error).lower():
                raise RuntimeError("The form page stopped responding. Open the application to see what happened.") from None
        finally:
            if browser.is_connected():
                browser.close()


def _hand_over(application_id, browser, page, stop, done, left, progress, keep_open):
    """Semi apply: leave the filled form open for the user, who presses Submit."""
    if stop:
        message = f"{stop} Nothing was filled in. Finish it yourself in the open window."
    else:
        message = f"Filled in {len(done)} fields. Check the form in the open window, then press Submit yourself."
        if left:
            message += " Still needs you: " + ", ".join(label[:80] for label, _ in left[:10])
        for label, choices in left:
            questions.note(label, choices)  # asked once on the website, for next time
    applications.add_event(application_id, message)
    progress(message)
    confirmed, end = False, time.time() + keep_open
    while time.time() < end and browser.is_connected() and not page.is_closed():
        page.wait_for_timeout(1000)
        if not confirmed and page.url.rstrip("/").endswith("/thanks"):
            confirmed = True
            applications.add_event(application_id, f"The site showed its thank-you page: {page.url}")
    return "Window closed. If you pressed Submit, mark the application as applied."


def _submit(application_id, page, stop, left, code, progress):
    """Auto apply: press Submit once, and only on a complete form. Anything unclear goes back to the user."""
    if stop:
        applications.set_hold(application_id, True, f"{stop} Nothing was sent. Please finish this one yourself.")
        return f"{stop} Nothing was sent. This one needs you."
    if left:
        personal = [label for label, _ in left if questions.CONSENT.search(label)]
        asked = [(label, choices) for label, choices in left if label not in personal]
        if asked:
            applications.add_questions(application_id, asked)
        if personal:
            applications.set_hold(application_id, True, "Only you can agree to this: " + "; ".join(personal)[:300])
        return f"Not sent. The form asks {len(left)} question{'s' if len(left) > 1 else ''} that need you."
    buttons = [button for button in page.get_by_role("button", name=SUBMIT).all() if button.is_visible()]
    if len(buttons) != 1:
        applications.set_hold(application_id, True, "The Submit button was not found. Please send this one yourself.")
        return "Not sent. The Submit button was not found, so this one needs you."
    progress("Form filler: sending the application")
    applications.start_submit(application_id)
    buttons[0].click()
    confirmed, end = False, time.time() + CONFIRM_SECONDS
    while time.time() < end and not confirmed:
        page.wait_for_timeout(1000)
        confirmed = page.url.rstrip("/").endswith("/thanks") or bool(CONFIRMED.search(page.inner_text("body")))
        if not confirmed and blocked_by(page):
            break
    folder = paths.JOBS_DIR.parent / "proof"
    folder.mkdir(exist_ok=True)
    picture = folder / f"{code}.png"
    page.screenshot(path=picture)
    if confirmed:
        applications.finish_submit(application_id, True, f"The site confirmed it at {page.url}. Picture: {picture.name}")
        return "Sent, and the site confirmed it"
    applications.finish_submit(application_id, False, "Submit was pressed, but the site did not confirm it. "
                               f"{blocked_by(page)} Picture: {picture.name}")
    return "Submit was pressed, but the site did not confirm it. Open the application and check."
