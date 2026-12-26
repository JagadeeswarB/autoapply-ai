"""Questions from job forms that the Profile does not answer. Each is asked once, saved and used again."""
import re

from sqlalchemy import select

from services import db

# The answer depends on the company or role, so it is never reused.
ONE_COMPANY = re.compile(r"\b(why|this (company|role|position|job|team)|our|us|here|cover note|cover letter|refer\w*|"
                         r"previously (worked|employed|applied)|worked (for|at))\b", re.I)
# Only a person may agree to something. These are never saved or filled in.
CONSENT = re.compile(r"\b(i (agree|consent|certify|confirm|acknowledge|understand|have read)|agree to|consent|certif(y|ication "
                     r"statement)|acknowledge|privacy (policy|notice)|terms (and|&|of)|signature)\b", re.I)


def key(question):
    return db.normalise(question)[:300]


def reusable(question):
    return bool(key(question)) and not ONE_COMPANY.search(question) and not CONSENT.search(question)


def find(question, choices=()):
    """A saved answer to exactly this question, or an empty text."""
    if not reusable(question):
        return ""
    with db.session() as s:
        saved = s.get(db.SavedAnswer, key(question))
        answer = saved.answer if saved else ""
    if choices:
        return next((choice for choice in choices if choice.strip().lower() == answer.strip().lower()), "")
    return answer


def note(question, choices=()):
    """Remember that a form asked this, so the website can ask the user."""
    if not reusable(question):
        return
    with db.session() as s:
        saved = s.get(db.SavedAnswer, key(question))
        if saved is None:
            s.add(db.SavedAnswer(key=key(question), question=question[:1000], choices=list(choices)))
        elif choices and not saved.choices:
            saved.choices = list(choices)


def save(question, answer, choices=()):
    if not reusable(question):
        return
    note(question, choices)
    with db.session() as s:
        s.get(db.SavedAnswer, key(question)).answer = answer.strip()


def forget(question_key):
    with db.session() as s:
        saved = s.get(db.SavedAnswer, question_key)
        if saved:
            s.delete(saved)


def everything():
    with db.session() as s:
        return list(s.scalars(select(db.SavedAnswer).order_by(db.SavedAnswer.question)))


def unanswered():
    return [item for item in everything() if not item.answer]
