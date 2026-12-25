"""The candidate's own details. Answers come only from here, so nothing is guessed."""
import re

from services import db, paths
from services.resume_parser import load_master, read_lines, resume_text as join_lines

# name, label, kind. "private" values are never put into an answer.
FIELDS = [
    ("full_name", "Full name", "text"), ("email", "Email", "text"), ("phone", "Phone", "text"),
    ("linkedin", "LinkedIn profile link", "text"), ("github", "GitHub or portfolio link", "text"),
    ("current_city", "City you live in", "text"), ("home_city", "Preferred job city", "text"),
    ("current_company", "Current company", "text"), ("current_title", "Current job title", "text"),
    ("years_experience", "Years of experience", "text"), ("notice_period", "Notice period", "text"),
    ("work_mode", "Work preference (office, hybrid, remote)", "text"), ("relocate", "Willing to relocate?", "text"),
    ("current_salary", "Current salary, as you want to state it", "sensitive"),
    ("expected_salary", "Expected salary, as you want to state it", "sensitive"),
    ("work_authorisation", "Work authorisation or visa answer", "sensitive"),
    ("minimum_salary", "Minimum salary you would accept", "private"),
]
_resume_cache = {}


def resume_text():
    master = paths.get_master_file()
    if not master:
        return ""
    key = (str(master), master.stat().st_mtime_ns)
    if key not in _resume_cache:
        _resume_cache.clear()
        _resume_cache[key] = join_lines(read_lines(load_master(master)))
    return _resume_cache[key]


def from_resume():
    """Contact details written in the resume's header."""
    text = resume_text()
    if not text:
        return {}
    lines = text.splitlines()
    top = "\n".join(lines[:8])
    found = {"full_name": lines[0].title() if lines[0].isupper() else lines[0]}
    if match := re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", top):
        found["email"] = match.group(0).lower()
    if match := re.search(r"(?<!\d)(?:\+?\d{1,3}[ -]?)?\d{5}[ -]?\d{5}(?!\d)", top):
        found["phone"] = match.group(0)
    if match := re.search(r"https?://(?:www\.)?linkedin\.com/in/[\w%-]+", text):
        found["linkedin"] = match.group(0)
    if match := re.search(r"https?://github\.com/[\w-]+", text):
        found["github"] = match.group(0)
    return found


def load():
    saved = db.get_setting("profile")
    if saved is None:
        saved = {"years_experience": "4", "home_city": "Chennai", **from_resume()}
        if resume_text():
            db.set_setting("profile", saved)
    return saved


def save(values):
    known = {name for name, _, _ in FIELDS}
    db.set_setting("profile", {name: str(value).strip() for name, value in values.items() if name in known})
