"""Text for the user's own LinkedIn profile, for them to read and paste. The website never opens LinkedIn or signs in there.

Every sentence is the user's own resume line or Profile answer. No AI model is used.
"""
from collections import Counter

from sqlalchemy import select

from agents.evidence import best_lines
from agents.letter import own_words
from services import db, paths, profile
from services.matching import SKILLS, skills_in
from services.resume_parser import load_master, read_lines
from services.resume_validator import has_term

HEADLINE, ABOUT = 220, 2600  # LinkedIn's own limits


def wanted_skills():
    """The user's own skills, the ones that suitable jobs ask for most first."""
    resume, counts = profile.resume_text(), Counter()
    with db.session() as s:
        for job in s.scalars(select(db.Job).where(db.Job.closed.is_(False), db.Job.state != "hidden", db.Job.score >= 50)):
            counts.update(skills_in(job.description))
    mine = [skill for skill in SKILLS if has_term(resume, skill)]
    return sorted(mine, key=lambda skill: -counts[skill])


def headline():
    details, skills = profile.load() or {}, wanted_skills()
    title = details.get("current_title") or db.get_setting("search_queries")[0]
    text = title
    for skill in [item for item in skills if not has_term(title, item)][:8]:
        longer = f"{text}{' | ' if text == title else ', '}{skill}"
        if len(longer) > HEADLINE - 25:
            break
        text = longer
    years = details.get("years_experience")
    return f"{text} | {years} years" if years else text


def about():
    details, master = profile.load() or {}, paths.get_master_file()
    if not master:
        raise ValueError("Upload your resume on the Profile page first.")
    summary = " ".join(line.text for line in read_lines(load_master(master)) if line.section == "summary" and not line.is_heading)
    work = [text for line in best_lines(" ".join(db.get_setting("search_queries")) + " " + " ".join(wanted_skills()[:10]), 8) if (text := own_words(line))][:4]
    roles = ", ".join(db.get_setting("search_queries")[:3])
    parts = [summary, "What I have done:\n" + "\n".join(f"• {text}" for text in work) if work else "",
             f"I work with {', '.join(wanted_skills()[:12])}." if wanted_skills() else "",
             f"I am looking for roles such as {roles}" + (f" in {details['home_city']}" if details.get("home_city") else "") + "."]
    text = ""
    for part in filter(None, parts):
        if len(text) + len(part) + 2 <= ABOUT:
            text = f"{text}\n\n{part}".strip()
    return text
