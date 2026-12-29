"""The form filler for Lever, Ashby and Greenhouse.

Semi apply: it fills in an approved application and stops before Submit. Auto apply, for Lever and Ashby only: it presses
Submit too, but only when every required field was filled in. It never solves a CAPTCHA, signs in or agrees to anything for the user. All
other sites stay prepare-only (see services/boards_rules.py).
"""
import re
import time
from urllib.parse import urlsplit

from playwright.sync_api import Error as BrowserError
from playwright.sync_api import sync_playwright

from agents import form_answers
from services import applications, autopilot, boards_rules, db, paths, questions
from services.boards_rules import HOSTS

PDF, WORD = "application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
KEEP_OPEN_SECONDS = 30 * 60
CONFIRM_SECONDS = 45
SUBMIT = re.compile(r"^\s*submit( your| my)?( application)?\s*$", re.I)
CONFIRMED = re.compile(r"application (was |has been |is )?(successfully )?(submitted|received)|thank(s| you) for (applying|your application)|"
                       r"(we have|we.ve) received your application", re.I)

# The browser extension uses the same two files, so a form is read and filled in the same way everywhere.
SCRIPTS = "\n".join((paths.CODE / "extension" / name).read_text(encoding="utf-8") for name in ("fields.js", "fill.js"))
CONFIRM = "() => {" + (paths.CODE / "extension" / "confirm.js").read_text(encoding="utf-8") + "; return autoapplyConfirmed(); }"
READ_FIELDS = "() => {" + SCRIPTS + "; return autoapplyFields(); }"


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


def _attach(page, fields, resume, letter):
    """Attach the files under ordinary names, because the employer sees them. Our own file names hold a job ID."""
    done = []
    places = form_answers.uploads(fields)
    for kind, file in (("resume", resume), ("letter", letter)):
        if file and kind in places:
            page.locator(f"[data-autoapply='{places[kind]}']").set_input_files(
                {"name": file[0], "mimeType": PDF if file[0].endswith(".pdf") else WORD, "buffer": file[1]})
            done += [kind.capitalize(), next(field["label"] for field in fields if field["index"] == places[kind])]
    return done


def fill_page(page, answers, resume, letter=None):
    """Fill in the open form from approved answers. resume and letter are (file name, bytes).

    Returns (labels filled, required questions left). Each question left is (label, choices).
    """
    attached = _attach(page, page.evaluate(READ_FIELDS), resume, letter)
    if attached:
        page.wait_for_timeout(4000)  # these sites read the resume and may fill in fields themselves
    fields = page.evaluate(READ_FIELDS)
    actions, done, left = form_answers.plan(fields, page.evaluate("() => autoapplyRequired()"), answers)
    for action in actions:
        box = page.locator(f"[data-autoapply='{action['index']}']")
        if action["act"] == "text":
            box.fill(action["value"])
        elif action["act"] == "select":
            box.select_option(label=action["value"])
        elif action["act"] == "check":
            box.check()
        elif not page.evaluate("([index, value]) => autoapplyChoose(index, value)", [action["index"], action["value"]]):
            done.remove(action["label"])
            if next(field["required"] for field in fields if field["index"] == action["index"]):
                left.append((action["label"], []))
    return attached + done, [(label, choices) for label, choices in left if label not in attached]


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
        link = boards_rules.form_link(application.job, boards_rules.AUTO if submit else tuple(HOSTS))
        if link is None:
            raise ValueError("The application link does not lead to a form this website may fill in.")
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
                *applications.files_to_send(application), application.job.code)


def fill(application_id, progress, submit=False, headless=False, keep_open=KEEP_OPEN_SECONDS):
    kind, address, answers, resume, letter, code = _checked(application_id, submit)
    with sync_playwright() as tool:
        browser = open_browser(tool, headless)
        page = browser.new_page(no_viewport=True)
        try:
            progress("Form filler: opening the form")
            page.goto(address, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)
            if urlsplit(page.url).hostname not in HOSTS[kind]:
                raise ValueError("The site sent the form to another address, so nothing was filled in.")
            stop = blocked_by(page)
            done, left = ([], []) if stop else fill_page(page, answers, resume, letter)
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
    applications.form_opened(application_id)
    before, seen, end = _confirmation(page), "", time.time() + keep_open
    while time.time() < end and browser.is_connected() and not page.is_closed():
        page.wait_for_timeout(500)
        if not seen and not before and (seen := _confirmation(page)):
            sent = applications.confirm_sent(application_id, f"the site showed “{seen}” at {page.url.split('?')[0]}")
            progress("The site confirmed it, so it is marked as applied. You can close the window." if sent else
                     "The site showed a thank-you page. Open the application to record it.")
    return "The site confirmed that your application arrived" if seen else "Window closed. Open the application to say whether you sent it."


def _confirmation(page):
    """The site's own words that the application arrived, or an empty text."""
    try:
        return page.evaluate(CONFIRM)
    except BrowserError:
        return ""  # the page is just changing, or the window was closed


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
