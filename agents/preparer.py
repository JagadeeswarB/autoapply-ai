"""The application preparer: answers from the Profile, and nothing else.

It never guesses. A question without a matching Profile entry stays blank for the user.
"""
import re

from agents import boards
from services import db, profile, questions
from services.matching import SKILLS
from services.resume_validator import has_term

# Question wording -> Profile field. Checked in order against short questions only.
RULES = [
    (r"^(legal |given )?first name", "first_name"), (r"^(legal )?(last name|surname|family name)", "last_name"),
    (r"^(full |legal |your )*name$", "full_name"), (r"^(your )?e-?mail", "email"),
    (r"^(your )?(phone|mobile|contact number)", "phone"), (r"linkedin", "linkedin"),
    (r"github|portfolio|personal website|^website", "github"),
    (r"notice period", "notice_period"),
    (r"(expected|desired).*(salary|ctc|compensation|pay)|(salary|ctc|compensation) expect", "expected_salary"),
    (r"current.*(salary|ctc|compensation)", "current_salary"),
    (r"current (or most recent )?(company|employer|organi[sz]ation)", "current_company"),
    (r"current (or most recent )?(job title|title|designation|role)", "current_title"),
    (r"^(total |overall )?(years of )?(work |professional |total )?experience( \(?in years\)?)?$|^total years", "years_experience"),
    (r"relocat", "relocate"), (r"work authori[sz]|visa|sponsor|right to work", "work_authorisation"),
    (r"^(current )?(location|city)", "current_city"),
]
YES_NO_START = re.compile(r"^(do|are|have|did|will|would|can|is|has|were)\b", re.I)
STANDARD = ["Full name", "Email", "Phone", "LinkedIn profile", "Current company", "Years of experience",
            "Current job title", "Notice period", "Current location", "Willing to relocate?", "GitHub or portfolio link",
            "Current salary", "Expected salary"]


def answer_for(question, details):
    """Return (answer, Profile field). Both are empty when the Profile does not cover the question."""
    text = " ".join(question.lower().replace("*", " ").split()).strip(" ?:.")
    if len(text) > 110 or "refer" in text:
        return "", ""
    for rule, field in RULES:
        if not re.search(rule, text):
            continue
        if YES_NO_START.match(text) and field not in ("relocate", "work_authorisation"):
            return "", ""
        names = (details.get("full_name") or "").split()
        if field == "first_name":
            return (names[0] if names else ""), "full_name"
        if field == "last_name":
            return (" ".join(names[1:])), "full_name"
        return details.get(field, ""), field
    return "", ""


def _item(question, required, choices, details):
    answer, field = answer_for(question, details)
    saved = "" if answer else questions.find(question, choices)
    if saved:
        return {"question": question, "answer": saved, "required": required, "choices": choices, "source": "saved",
                "field": ""}
    if choices:
        # A list answer is used only when it is exactly one of the choices.
        answer = next((choice for choice in choices if choice.strip().lower() == answer.strip().lower()), "")
    return {"question": question, "answer": answer, "required": required, "choices": choices,
            "source": "profile" if answer else "", "field": field}


def cover_note(job, details):
    """A short note built only from the Profile and skills found in the resume."""
    # The fixed skill list is used here, because the model sometimes lists ordinary words as skills.
    resume = profile.resume_text()
    matched = [skill for skill in SKILLS if has_term(job["description"], skill) and has_term(resume, skill)][:6]
    years, name = details.get("years_experience"), details.get("full_name")
    lines = ["Dear hiring team,", "",
             f"I am applying for the {job['title']} role at {job['company']}."
             + (f" I have {years} years of experience." if years else "")]
    if matched:
        lines.append(f"My resume covers {', '.join(matched)}, which your job description asks for.")
    return "\n".join(lines + ["", "I would welcome the chance to discuss the role.", "", name or ""]).strip()


def draft_answers(job, links):
    """links holds (kind, external id, address) for each place the job was found."""
    details = profile.load()
    asked = []
    for kind, external_id, url in links:
        parsed = boards.parse_link(url) if kind == "greenhouse" else None
        if parsed:
            try:
                asked = boards.questions(parsed[1], external_id)
            except (RuntimeError, LookupError, KeyError):
                asked = []
            break
    items = [_item(question, required, choices, details) for question, required, choices in asked] or \
        [_item(question, False, [], details) for question in STANDARD]
    if asked:
        for item in items:
            # A blank Profile entry is asked for on the Profile page instead.
            if item["required"] and not item["answer"] and not item["field"]:
                questions.note(item["question"], item["choices"])
    items.append({"question": "Cover note", "answer": cover_note(job, details), "required": False,
                  "choices": [], "source": "drafted", "field": ""})
    return items


def links_of(job_id):
    with db.session() as s:
        job = s.get(db.Job, job_id)
        return [(link.kind, link.external_id, link.url) for link in job.links]
