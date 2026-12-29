"""Short messages the user can send: a referral request, a note to the recruiter, a follow-up and a thank-you.

They are put together from the Profile and one line of the user's own resume. No AI model is used, and nothing is ever sent.
"""
from datetime import date, timedelta
from urllib.parse import quote_plus

from agents.evidence import best_lines
from agents.letter import own_words
from services import applications, db, profile

KINDS = {"referral": "Ask someone there to refer you", "recruiter": "Write to the recruiter", "follow_up": "Follow up on your application",
         "rounds": "Ask which rounds to expect", "thanks": "Say thank you after an interview"}
WHEN = {"referral": "Best before you apply, or in the first days after. Send it to someone you know there, or who does similar work.",
        "recruiter": "For the person named in the job post.", "follow_up": "One or two weeks after you applied. Skip it if the post asks you not to contact them.",
        "rounds": "When they invite you.", "thanks": "On the same day or the next one."}


def _example(job):
    try:
        lines = best_lines(job.description, 5)
    except (ValueError, OSError):
        return ""
    return next((text for line in lines if len(line) < 220 and (text := own_words(line))), "")


def best_kind(application):
    if application.status == db.INTERVIEW:
        return "rounds"
    if application.status == db.APPLIED:
        return "follow_up" if application.follow_up_on and application.follow_up_on <= date.today() else "referral"
    return "referral"


def write(kind, application):
    job, details = application.job, profile.load() or {}
    name, title, years = (details.get(field, "") for field in ("full_name", "current_title", "years_experience"))
    role, example = f"{job.title} role at {job.company}", _example(job)
    link = next((link.url for link in job.links if link.kind != "google"), job.links[0].url if job.links else "")
    who = " ".join(filter(None, [f"I work as {'an' if title[:1].lower() in 'aeiou' else 'a'} {title}" if title else "",
                                 f"{'with' if title else 'I have'} {years} years of experience" if years else ""]))
    applied = f" on {application.applied_on:%d %B}" if application.applied_on else ""
    sent = application.applied_on is not None
    parts = {
        "referral": ["Hi [name],", f"I {'applied for' if sent else 'am interested in'} the {role}. {who + '.' if who else ''} {example}",
                     "Would you be comfortable referring me, or telling me who to speak to? I can send my resume. "
                     "If not, no problem at all, and thank you for reading.", f"The job: {link}" if link else ""],
        "recruiter": ["Hello [name],", f"I {'applied' + applied + ' for' if sent else 'am interested in'} the {role}. {who + '.' if who else ''} {example}",
                      "Are you the right person to ask about it? I would be glad to send anything else you need."],
        "follow_up": [f"Subject: {job.title} application, {name}", "Hello [name],", f"I applied for the {role}{applied}, and I am still very interested. {example}",
                      "Is there any news about my application, or anything else you need from me? Thank you for your time."],
        "rounds": ["Hello [name],", f"Thank you for the invitation to interview for the {role}.",
                   "So that I can prepare well, could you tell me how many rounds there are, what each one covers, how long it takes, and whether I should "
                   "expect a test or a coding task?"],
        "thanks": ["Hello [name],", f"Thank you for your time today. I enjoyed talking about [topic], and I remain very interested in the {role}.",
                   "Please tell me if you need anything else. When may I expect to hear about the next step?"]}[kind]
    return "\n\n".join([" ".join(part.split()) for part in parts if part.strip()] + [name]).strip()


def people_link(job):
    """LinkedIn's own people search, for the user to open and use by hand."""
    return f"https://www.linkedin.com/search/results/people/?keywords={quote_plus(f'{job.company} {job.title}')}"


def mark_sent(application_id, kind):
    """The user says they sent a message. A follow-up moves the next reminder on."""
    applications.add_event(application_id, f"You sent a message: {KINDS[kind]}")
    with db.session() as s:
        application = s.get(db.Application, application_id)
        application.contacted = date.today()
        if application.status == db.APPLIED and (kind == "follow_up" or application.follow_up_on and application.follow_up_on <= date.today()):
            application.follow_up_on = date.today() + timedelta(days=db.get_setting("follow_up_days"))
