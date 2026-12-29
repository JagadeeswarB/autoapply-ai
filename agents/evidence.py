"""Lines of the master resume that speak to one job. The letter writer and the interview coach use only these."""
from services import paths
from services.matching import skills_in
from services.resume_parser import BULLET, load_master, read_lines
from services.resume_validator import stems


def best_lines(description, limit=8):
    """The user's own experience and project lines, the most relevant first."""
    master = paths.get_master_file()
    if not master:
        raise ValueError("Upload your resume on the Profile page first.")
    lines = [BULLET.sub("", line.text) for line in read_lines(load_master(master))
             if line.section in ("experience", "projects") and not line.is_heading and line.is_bullet and len(line.text) > 25]
    skills, words = set(skills_in(description)), stems(description)
    ranked = sorted(lines, key=lambda text: (-len(skills & set(skills_in(text))), -len(words & stems(text))))
    return ranked[:limit]
