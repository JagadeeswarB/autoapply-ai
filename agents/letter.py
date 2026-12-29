"""The cover letter writer.

The model writes only the sentences about the user's experience, each from one line of the resume, and every sentence is
checked against that line. The rest is fixed wording filled in from the Profile, so the letter makes no claims about the
company or the user's feelings.
"""
import re

from agents.evidence import best_lines
from services import profile
from services.llm import ask_json
from services.matching import SKILLS
from services.resume_validator import check_rewrite, has_term

SCHEMA = {"type": "object", "required": ["sentences"], "properties": {
    "sentences": {"type": "array", "minItems": 3, "maxItems": 3, "items": {
        "type": "object", "required": ["line", "text"],
        "properties": {"line": {"type": "integer"}, "text": {"type": "string"}}}}}}
SYSTEM = (
    "You write three sentences for a job application letter, in plain and polite first person. Each sentence retells ONE of "
    "the numbered resume lines, and gives that line's number. Start each sentence differently, for example: I built, "
    "In my work I, I also. Use only the facts, tools and numbers of that line. Never add a skill, result, company name, "
    "opinion or feeling. The job title is only for choosing which lines fit best.")
# A sentence may leave out part of its line, but it may not add anything.
SHORTER_IS_FINE = ("dropped", "much longer")
IRREGULAR = {"built", "led", "wrote", "ran", "made", "drove", "took", "gave", "won", "kept", "set", "taught", "began"}


def problems_with(source, sentence, resume, description):
    """Reasons a sentence says more than its resume line."""
    plain = re.sub(r"\b(I['’]ve|I|my|me)\b", "we", sentence, flags=re.I)
    skills = [skill for skill in SKILLS if has_term(description, skill) or has_term(sentence, skill)]
    found = [reason for reason in check_rewrite(source, plain, resume, description, skills)
             if not reason.startswith(SHORTER_IS_FINE)]
    if not re.search(r"\b(I|my)\b", sentence, re.I):
        found.append("not in first person")
    if len(sentence.split()) > 45:
        found.append("too long")
    return found


def own_words(source):
    """A resume line turned into a sentence without a model, or empty text when that would read badly."""
    first, _, rest = source.partition(" ")
    if not rest or not (first.lower() in IRREGULAR or re.fullmatch(r"[A-Z][a-z]+ed", first)):
        return ""
    return f"I {first.lower()} {rest.rstrip('.')}."


def _sentences(job, lines, resume):
    numbered = "\n".join(f"{index}. {text}" for index, text in enumerate(lines, 1))
    kept, avoid = {}, set()
    for _ in range(2):
        prompt = f"Job title: {job['title']}\n\nResume lines:\n{numbered}\n\nWrite 3 sentences from 3 different lines."
        if avoid:
            prompt += "\n\nAn earlier attempt was rejected. Avoid: " + "; ".join(sorted(avoid))
        try:
            found = ask_json(SYSTEM, prompt, SCHEMA, 500, 0.5)["sentences"]
        except (ValueError, KeyError):
            continue
        for item in found:
            number, text = item.get("line"), " ".join(str(item.get("text", "")).split())
            if not isinstance(number, int) or not 1 <= number <= len(lines) or number in kept:
                continue
            reasons = problems_with(lines[number - 1], text, resume, job["description"])
            if reasons:
                avoid.update(reasons)
            else:
                kept[number] = text if text.endswith(".") else text + "."
        if len(kept) >= 2:
            break
    result = [kept[number] for number in sorted(kept)][:3]
    for number, line in enumerate(lines, 1):
        if len(result) >= 2:
            break
        if number not in kept and own_words(line):
            result.append(own_words(line))
    return result


def write(job, details=None, progress=lambda text: None):
    """Return the text of a letter for a job, given as title, company and description."""
    progress("Cover letter writer: writing the letter")
    details, resume = details or profile.load() or {}, profile.resume_text()
    lines = best_lines(job["description"])
    sentences = _sentences(job, lines, resume) if lines else []
    return compose(job, details, resume, sentences)


def compose(job, details, resume, sentences=()):
    """Put a letter together. Without sentences it is a short note made only from the Profile and the resume's skills."""
    years, title, company = (details.get(name) for name in ("years_experience", "current_title", "current_company"))
    opening = f"I am applying for the {job['title']} role at {job['company']}."
    if years:
        article = "an" if title and title[0].lower() in "aeiou" else "a"
        opening += f" I have {years} years of experience"
        opening += f", and I currently work as {article} {title} at {company}." if title and company else "."
    # The fixed skill list is used here, because the model sometimes lists ordinary words as skills.
    matched = [skill for skill in SKILLS if has_term(job["description"], skill) and has_term(resume, skill)][:6]
    listed = " and ".join(filter(None, [", ".join(matched[:-1]), matched[-1]])) if matched else ""
    parts = ["Dear hiring team,", opening, " ".join(sentences),
             f"My resume covers {listed}, which your job description asks for." if listed else "",
             "I would welcome the chance to discuss the role.", details.get("full_name", "")]
    return "\n\n".join(part for part in parts if part)
