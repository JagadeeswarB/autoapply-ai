"""First-time setup: what is done, and what is still missing."""
from sqlalchemy import func, select

from services import db, paths, profile

NEEDED = {"full_name": "your name", "email": "your email", "phone": "your phone number",
          "years_experience": "your years of experience"}
USEFUL = {"current_city": "City you live in", "current_company": "Current company", "current_title": "Current job title",
          "notice_period": "Notice period", "relocate": "Willing to relocate?", "expected_salary": "Expected salary"}


def adopt_earlier_version():
    """Someone who used the version before this setup existed keeps working as before, with Ollama."""
    if db.get_setting("setup_checked"):
        return
    with db.session() as s:
        used = s.scalar(select(func.count()).select_from(db.Application))
    if used and paths.get_master_file():
        if not db.get_setting("ai_provider"):
            db.set_setting("ai_provider", "ollama")
        db.set_setting("setup_done", True)
    db.set_setting("setup_checked", True)


def is_done():
    adopt_earlier_version()
    return bool(db.get_setting("setup_done") and db.get_setting("ai_provider"))


def blank_details():
    """Useful Profile details that are still blank, as labels."""
    details = profile.load() or {}
    return [label for name, label in USEFUL.items() if not details.get(name)]
