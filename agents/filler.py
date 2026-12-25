"""The form filler for Lever and Ashby. It fills in an approved application and stops before Submit.

It never presses a button, solves a CAPTCHA or signs in. Greenhouse, LinkedIn, Naukri, Indeed and Workday stay
prepare-only (see GUIDE.md for the reasons).
"""
import time
from urllib.parse import urlsplit

from playwright.sync_api import Error as BrowserError
from playwright.sync_api import sync_playwright

from agents.preparer import answer_for
from services import applications, db

HOSTS = {"lever": "jobs.lever.co", "ashby": "jobs.ashbyhq.com"}
FORM_PAGE = {"lever": "/apply", "ashby": "/application"}
KEEP_OPEN_SECONDS = 30 * 60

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
            label: name.replace(/[*✱]/g, '').trim(), filled: !!el.value, visible: seen(el),
            required: el.required || el.getAttribute('aria-required') === 'true' || /[*✱]\\s*$/.test(name)};
  });
}"""


def form_address(kind, url):
    """The form's address, only when it really is on Lever's or Ashby's own site."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != HOSTS.get(kind):
        return None
    path = parts.path.rstrip("/")
    return f"https://{parts.hostname}{path if path.endswith(FORM_PAGE[kind]) else path + FORM_PAGE[kind]}"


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


def fill_page(page, answers, resume_file):
    """Fill in the open form from approved answers. Returns (labels filled, required labels left)."""
    approved = {item["field"]: item["answer"] for item in answers if item.get("field") and item["answer"]}
    exact = {item["question"].lower(): item["answer"] for item in answers if item["answer"]}
    done, left = [], []

    uploads = [field for field in page.evaluate(READ_FIELDS) if field["type"] == "file"]
    upload = next((f for f in uploads if "resume" in f"{f['name']} {f['label']}".lower()
                   or "cv" in f["label"].lower().split()), None)
    if upload:
        page.locator(f"[data-autoapply='{upload['index']}']").set_input_files(str(resume_file))
        done.append("Resume")
        page.wait_for_timeout(4000)  # these sites read the resume and may fill in fields themselves

    groups = set()
    for field in page.evaluate(READ_FIELDS):
        kind, label = field["type"], field["label"]
        if not field["visible"] or kind in ("hidden", "file", "submit", "button"):
            continue
        if kind in ("radio", "checkbox"):
            # Choices, consents and personal questions always stay with the user.
            if field["required"] and field["name"] not in groups:
                groups.add(field["name"])
                left.append(label or "A choice")
            continue
        value = exact.get(label.lower()) or answer_for(label, approved)[0]
        if not value and "cover" in label.lower() and field["tag"] == "textarea":
            value = exact.get("cover note", "")
        box = page.locator(f"[data-autoapply='{field['index']}']")
        if value and field["tag"] == "select":
            options = [option.strip() for option in box.locator("option").all_inner_texts()]
            match = next((option for option in options if option.lower() == value.lower()), None)
            if match:
                box.select_option(label=match)
            value = match
        elif value:
            box.fill(value)
        if value:
            done.append(label)
        elif field["required"] and not field["filled"]:
            left.append(label or "A field without a name")
    return done, list(dict.fromkeys(left))


def fill(application_id, progress, headless=False, keep_open=KEEP_OPEN_SECONDS):
    with db.session() as s:
        application = s.get(db.Application, application_id)
        if not applications.is_approved(application):
            raise ValueError("This application is not approved in its present form.")
        link = next((link for link in application.job.links if link.kind in HOSTS), None)
        source = s.get(db.Source, link.source_id) if link and link.source_id else None
        if source is None or source.mode != "fill":
            raise ValueError("Form filling is turned off for this company. Turn it on in Connections.")
        address = form_address(link.kind, link.url)
        answers, resume_file = application.answers, applications.resume_path(application.resume)
    if not address:
        raise ValueError("The application link does not lead to Lever or Ashby.")

    with sync_playwright() as tool:
        try:
            browser = tool.chromium.launch(channel="msedge", headless=headless)
        except BrowserError:
            raise RuntimeError("Microsoft Edge could not be opened for form filling.") from None
        page = browser.new_page(no_viewport=True)
        try:
            progress("Form filler: opening the form")
            page.goto(address, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)
            if urlsplit(page.url).hostname != HOSTS[link.kind]:
                raise ValueError("The site sent the form to another address, so nothing was filled in.")
            stop = blocked_by(page)
            if stop:
                message = f"{stop} Nothing was filled in. Finish it yourself in the open window."
            else:
                done, left = fill_page(page, answers, resume_file)
                message = f"Filled in {len(done)} fields. Check the form in the open window, then press Submit yourself."
                if left:
                    message += " Still needs you: " + ", ".join(label[:80] for label in left[:10])
            applications.add_event(application_id, message)
            progress(message)
            confirmed = False
            end = time.time() + keep_open
            while time.time() < end and browser.is_connected() and not page.is_closed():
                page.wait_for_timeout(1000)
                if not confirmed and page.url.rstrip("/").endswith("/thanks"):
                    confirmed = True
                    applications.add_event(application_id, f"The site showed its thank-you page: {page.url}")
        except BrowserError as error:
            # Closing the window ends the wait with this error, which is the normal way to finish.
            if "closed" not in str(error).lower():
                raise RuntimeError("The form page stopped responding. Nothing was sent by this website.") from None
        finally:
            if browser.is_connected():
                browser.close()
    return "Window closed. If you pressed Submit, mark the application as applied."
