"""Career questions that the website can answer from the job post and the resume, without asking the AI model for facts.

They cover skills to learn, study plans, whether a job fits, strengths, the resume, the interview ahead and messages to send.
"""
import re

from sqlalchemy import select

from agents.evidence import best_lines
from services import db, gaps, interview, learning, outreach, profile, rounds
from services.matching import skills_in

PLANNING = re.compile(r"\b(study|learning|preparation|prep|revision|training)[ -](plan|schedule|routine|timetable)|\broad ?map\b|\b(plan|schedule|timetable) (for|to) (\w+ ){0,4}"
                      r"(days?|weeks?|months?|learn|study|prepar\w+)|\b(learn|study|prepare|revise)\b.*\bin (\d+|a|an|one|two|three|four|five|six|seven|ten) (days?|weeks?|months?)\b"
                      r"|\b\d+[ -](day|week|month)s? (study |learning |prep\w* )?plan\b", re.I)
SKILLS = re.compile(r"\b(what|which)\b.{0,30}\bskills?\b|\bskills? (gap|do i|should i|am i|i (need|lack|miss|should))|\bmissing skills?\b|\b(what|which)\b.{0,25}\b(should|do|must|can|to)\b"
                    r".{0,12}\b(learn|study|improve|upskill)\b|\bwhat am i (missing|lacking)\b", re.I)
FIT = re.compile(r"\b(good|right|strong) (fit|match|candidate)\b|\b(do|will|would|could) i (fit|match|qualify|suit)\b|\bam i (\w+ )?(qualified|suitable|eligible|ready)\b|\bshould i apply\b"
                 r"|\bmy chances?\b", re.I)
RESIZE = re.compile(r"\b(plan|shorter|longer|days?|weeks?|months?)\b", re.I)
STRENGTH = re.compile(r"\b(my|your) (\w+ )?(strengths?|strong points?|selling points?)\b|\bwhy should (we|they) hire (me|you)\b", re.I)
RESUME = re.compile(r"\b(improve|change|update|fix|better|tailor|add (to|in)|review|check)\b.{0,30}\b(resume|cv)\b|\b(resume|cv)\b.{0,25}\b(improve|change|better|wrong|missing|add|good)\b", re.I)
AHEAD = re.compile(r"\b(questions?|rounds?)\b.{0,30}\b(ask|expect|will|interview)|\b(ask|expect|prepare|ready)\b.{0,40}\b(interview|rounds?)\b|\binterview (questions?|rounds?|process)\b", re.I)
WRITE = re.compile(r"\b(write|draft|give|make|send|need|want)\b.{0,25}\b(message|e-?mail|mail|note|letter)\b", re.I)
MESSAGES = (("thanks", r"thank"), ("follow_up", r"follow"), ("referral", r"refer"), ("rounds", r"rounds?"), ("recruiter", r"recruiter|hr\b|hiring manager"))


def answer(question, job, before):
    """The parts of an answer, or None when the question needs the AI model."""
    has_resume, full = bool(profile.resume_text()), bool(job) and len(job.description or "") >= 200
    again = before and before.answer.get("plan") and len(question) < 60 and RESIZE.search(question) and gaps.length(question)
    if PLANNING.search(question) or again:
        # "Make it 5 days" keeps the skills that the first question named.
        return _plan(question, job, before.question if again else "")
    if WRITE.search(question) and job and (found := _message(question, job)):
        return found
    if RESUME.search(question) and has_resume:
        return _resume(job if full else None)
    if AHEAD.search(question) and job:
        return _interview(job)
    if SKILLS.search(question):
        return _skills(job)
    if full and has_resume and FIT.search(question):
        verdict, *rest = gaps.fit(job)
        return {"answer": "\n\n".join([verdict, *filter(None, rest)]),
                "after": "This compares words in the post with your resume. It does not predict an interview, and employers differ in how strict they are."}
    if has_resume and STRENGTH.search(question):
        return _strengths(job if full else None)
    return None


def _skills(job):
    if not profile.resume_text():
        raise ValueError("Upload your resume on the Profile page first, so it can be compared with the jobs.")
    if job and len(job.description or "") < 200:
        raise ValueError("This job has only a short summary. Open it on the Jobs page and paste its full description first.")
    rows, lines = gaps.topics(job), []
    if job:
        strong = gaps.have(job)
        lines.append((f"Your resume already shows {len(strong)} skill{'' if len(strong) == 1 else 's'} this post names: {', '.join(strong)}." if strong else
                      "Your resume shows none of the skills this post names that the website knows."))
        lines.append("It does not show these. Start at the top." if rows else "The website found no missing skill in this post. Read its requirements yourself too.")
    else:
        lines.append("Open jobs that suit you ask for these most often, and your resume does not show them. Start at the top." if rows else
                     "No missing skill was found in the jobs that suit you. Choose a job under About to compare one post.")
    return {"answer": "\n\n".join(lines), "skills": [[name, why, learning.link(name)[1]] for name, why in rows],
            "after": " ".join(filter(None, [gaps.experience(job) if job else "",
                                            "If you already know one of these, add it to your resume in your own true words." if rows else ""]))}


def _plan(question, job, earlier):
    asked = f"{question} {earlier}"
    found = gaps.plan(asked, job, gaps.length(question))
    names = [name for name, _ in found["topics"]]
    later = [name for name in names if not any(name in part["title"] for part in found["parts"])]
    text = ("This plan covers the skills you named." if names and skills_in(asked) else
            f"This plan covers what {'the post asks for' if job else 'your best matches ask for'} and your resume does not show, the most important first."
            if names else "No missing skill was found, so this plan is practice with what you know.")
    if later:
        text += f" There was no room for {', '.join(later)}."
    if names and found["parts"][0]["title"].startswith("Day") and len(found["parts"]) <= 5:
        text += " A few days give you the basics, not experience, so say that honestly in an interview."
    return {"answer": text, "plan": found["parts"], "after": gaps.experience(job) if job else ""}


def _message(question, job):
    kind = next((kind for kind, rule in MESSAGES if re.search(rule, question, re.I)), "")
    with db.session() as s:
        application = s.scalar(select(db.Application).where(db.Application.job_id == job.id))
    if not kind or application is None:
        return None
    return {"answer": f"Here is a draft message. {outreach.WHEN[kind]} It uses your Profile and one line of your resume. "
                      "Fill in anything in [brackets], check that every word is true, and send it yourself.",
            "say": outreach.write(kind, application),
            "after": "The Messages tab of the application has the other drafts, and a button to record what you sent."}


def _lines(job, limit):
    try:
        return best_lines(job.description if job else " ".join(db.get_setting("search_queries")), limit)
    except (ValueError, OSError):
        return []


def _strengths(job):
    named = gaps.have(job) if job else skills_in(profile.resume_text())[:10]
    lines = _lines(job, 3)
    text = (f"For this job, your strongest points are the skills it names and you have: {', '.join(named)}." if job and named else
            f"Your resume shows these skills: {', '.join(named)}." if named else "Your resume names none of this job's skills, so lead with your best project.")
    return {"answer": text + "\n\nPick two or three, and give a real example of each. These lines of your resume fit best:", "points": lines,
            "after": "For each one, be ready to say what the problem was, what you did yourself, and what changed."}


def _resume(job):
    """Advice about the resume that can be checked: what a post names, and lines without a result."""
    lines = _lines(job, 20)
    bare = [line for line in lines if not re.search(r"\d", re.sub(r"\w*[A-Za-z]-?\w*\d\w*", "", line))]
    points = []
    if job:
        lacking = [name for name, _ in gaps.topics(job)]
        if lacking:
            points.append(f"The post names these and your resume does not: {', '.join(lacking)}. Add only the ones you have really used, with where you used them.")
        if lines:
            points.append(f"Put this line near the top, because it fits the post best: “{lines[0]}”")
    if bare:
        points.append(f"{len(bare)} of {len(lines)} work and project lines have no number. Add a true result, such as time saved, users or accuracy. Start with: “{bare[0]}”")
    points.append("Keep it plain, with one column and normal headings, so that hiring systems can read it.")
    return {"answer": "These points come from comparing your resume with " + ("this post." if job else "general advice. Choose a job under About to compare it with one post."),
            "points": points, "after": "Prepare application makes a tailored copy of your resume for a job. It never adds a skill for you."}


def _interview(job):
    found, guide, prep = rounds.reported(job), rounds.typical(job), interview.get(job.id)
    named = ", ".join(label for label, _ in rounds.mentions(found.pages)) if found and found.pages else ""
    text = (f"Pages about interviews at {job.company} mention: {named}. They may be about another role or year." if named else
            f"Nothing was found or looked up yet about interviews at {job.company}.")
    text += f"\n\nUsual rounds for {guide['name']}: " + "; ".join(item["name"] for item in guide["rounds"]) + "."
    if prep is None:
        return {"answer": text, "points": [f"{item['name']}: {item['prepare']}" for item in guide["rounds"]],
                "after": "Open this job on the Interview page and press Prepare questions to get likely questions with examples from your resume."}
    order = {"technical": 0, "experience": 1, "gap": 2, "standard": 3}
    asked = sorted(prep.questions, key=lambda item: order.get(item["kind"], 4))
    return {"answer": text + "\n\nPractise these questions first:", "points": [item["question"] for item in asked[:8]],
            "after": "They are guesses. The Interview page has all of them, with advice and a place for your answers."}
