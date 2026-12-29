"""Pieces shared by the website's pages."""
import time
from datetime import date, datetime
from html import escape
from urllib.parse import quote_plus

import streamlit as st
from sqlalchemy import func, select

from services import db, job_store, keys, llm, pay, spam

STATUS_COLOURS = {db.DRAFT: "orange", db.APPROVED: "blue", db.APPLIED: "green", db.INTERVIEW: "violet",
                  db.OFFER: "green", db.REJECTED: "gray", db.WITHDRAWN: "gray"}
TASK_NAMES = {"search": "Job search", "source": "Career page check", "prepare": "Prepare application",
              "fill": "Fill in form", "backup": "Backup", "learn": "Study plan",
              "letter": "Cover letter", "interview": "Interview questions", "rounds": "Interview rounds", "voice": "Speech set-up", "mail": "Reply check"}
MODES = {
    db.MANUAL: ("Manual apply", "The website prepares everything. You open the job and apply there yourself."),
    db.SEMI: ("Semi apply", "After you approve, the website fills in Lever, Ashby and Greenhouse forms in a window. You "
                            "check and press Submit."),
    db.AUTO: ("Auto apply", "The website also approves and submits strong matches on Lever and Ashby, up to your daily "
                            "number. Everything unclear comes to you."),
}

# The colours are the ones in .streamlit/config.toml, plus lavender for a chosen filter and the light panel for what matters most.
CSS = """<style>
.block-container{padding-top:3.2rem;max-width:1120px}
@media(min-width:641px){.block-container{padding-left:2.6rem;padding-right:2.6rem}}
[class*="st-key-card"]{background:#321d3f;border:0!important;border-radius:1.6rem;padding:1.25rem 1.4rem!important}
[class*="st-key-quiet"]{border:1px solid #523a61!important;border-radius:1.6rem;padding:1.1rem 1.4rem!important}
[class*="st-key-next"]{background:#f7effa;border:0!important;border-radius:1.6rem;padding:1.4rem 1.5rem!important}
[class*="st-key-next"] h3,[class*="st-key-next"] p{color:#21112b!important}[class*="st-key-next"] h3{padding:0 0 .3rem}
[class*="st-key-next"] button{background:#21112b!important;border:0!important}[class*="st-key-next"] button p{color:#f7effa!important}
button[kind^="primary"],button[kind^="primary"] p,[data-testid="stBaseLinkButton-primary"] p{color:#21112b!important}
button p,[data-testid^="stBaseLinkButton"] p{font-weight:600}
button[kind="secondary"],[data-testid="stBaseLinkButton-secondary"],button[kind="secondaryFormSubmit"]{background:transparent;border-color:#cdb9d6}
button:disabled{border-color:#523a61!important}button:disabled p{color:#a993b5!important}
[data-testid="stMarkdownContainer"] :is(p,li) code{font-size:.9rem;font-family:inherit}
button[data-variant][data-selected="true"]{background:#c7a9ff!important;border-color:#c7a9ff!important}button[data-variant][data-selected="true"] p{color:#21112b!important}
button:focus-visible,a:focus-visible{outline:3px solid #c7a9ff!important;outline-offset:2px}
[data-testid="stSidebar"]{border-right:1px solid #523a61}
[data-testid="stSidebarNavLink"]{border-radius:99px;padding:.45rem .9rem}
[data-testid="stSidebarNavLink"] *{color:#f7effa}
[data-testid="stSidebarNavLink"][aria-current="page"]{background:#ffab91!important}
[data-testid="stSidebarNavLink"][aria-current="page"] *{color:#21112b!important}
[data-testid="stCaptionContainer"],[data-testid="stCaptionContainer"] p{color:#cdb9d6;font-size:.92rem;opacity:1}
.aa-head h1{font-size:2.5rem;line-height:1.1;margin:0;padding:0;letter-spacing:-.025em;font-weight:600;text-wrap:balance}
.aa-head p{margin:.45rem 0 0;max-width:68ch;color:#cdb9d6}
.aa-job{display:flex;gap:1.1rem;align-items:flex-start}
.aa-job>div:last-child{min-width:0;flex:1}
.aa-title{font-weight:600;font-size:1.1rem;line-height:1.3;overflow-wrap:anywhere}
.aa-soft{color:#cdb9d6;font-size:.92rem;overflow-wrap:anywhere}
.aa-pay{font-size:.95rem;font-weight:600;margin-top:.2rem}.aa-pay.none{font-weight:400;color:#cdb9d6}
.aa-new{font-size:.875rem;font-weight:600;vertical-align:middle;border-radius:99px;padding:.05rem .55rem;margin-left:.3rem;color:#21112b;background:#c7a9ff}
.aa-id{white-space:nowrap}
.aa-score{flex:none;min-width:2.9rem;font-weight:600;font-size:2rem;line-height:1.1;letter-spacing:-.04em;font-variant-numeric:tabular-nums}
.aa-score.good{color:#ffab91}.aa-score.low{color:#cdb9d6}
.aa-big{display:flex;justify-content:space-between;align-items:flex-end}
.aa-big b{font-size:7rem;line-height:.85;font-weight:600;letter-spacing:-.06em;color:#ffab91}
.aa-big.low b{color:#cdb9d6}.aa-big span{color:#cdb9d6}
.aa-name{font-size:1.8rem;font-weight:600;line-height:1.15;letter-spacing:-.02em;margin:1rem 0 .3rem;overflow-wrap:anywhere}
.aa-meter{display:grid;grid-template-columns:5rem 1fr auto;gap:1rem;align-items:center;margin:.9rem 0 .2rem}
.aa-meter .aa-bar{margin:0}
.aa-label{color:#cdb9d6;margin:.9rem 0 .1rem}.aa-list{font-weight:600}
.aa-chips{display:flex;flex-wrap:wrap;gap:.35rem;margin-top:.55rem}
.aa-chip{font-size:.875rem;padding:.14rem .65rem;border-radius:99px;border:1px solid #6d4b82}
.aa-chip.have{background:#553768;border-color:#553768}.aa-chip.miss{border-color:#ffab91}
.aa-flow{display:grid;grid-template-columns:repeat(3,1fr);gap:1rem .6rem;border-radius:1.6rem;background:#321d3f;padding:1.3rem 1.5rem;height:100%}
.aa-flow b{display:block;font-size:2.1rem;font-weight:600;line-height:1.1;letter-spacing:-.03em;font-variant-numeric:tabular-nums}
.aa-flow span{font-size:.92rem;color:#cdb9d6}
.aa-steps{display:flex;flex-wrap:wrap;gap:.5rem;margin:.6rem 0 .2rem;padding:0!important;list-style:none}
.aa-steps li{margin:0;padding:.5rem 1.05rem;border-radius:99px;background:#432a53;color:#cdb9d6;font-weight:600;font-size:.95rem}
.aa-steps li.done{color:#f7effa}.aa-steps li.now{background:#c7a9ff;color:#21112b}
.aa-bar{height:.75rem;border-radius:99px;background:#523a61;overflow:hidden;margin:.55rem 0}
.aa-bar i{display:block;height:100%;border-radius:99px;background:#ffab91}
.aa-parts{display:flex;gap:.35rem;margin:.6rem 0 1.4rem}.aa-parts i{flex:1;height:.5rem;border-radius:99px;background:#523a61}.aa-parts i.on{background:#ffab91}
.aa-line small{display:block;font-size:1rem;color:#cdb9d6}.aa-line p{margin:.3rem 0 1.5rem;overflow-wrap:anywhere}
.aa-line .old{font-size:1.2rem;line-height:1.45;color:#cdb9d6}.aa-line .to{color:#ffab91}
.aa-line .new{font-size:1.75rem;line-height:1.25;font-weight:500;letter-spacing:-.015em}
.aa-warn{border-radius:1rem;padding:.75rem 1rem;margin-top:.6rem;font-size:.95rem;border:1px solid #ffab91}
.aa-warn.scam{background:#5a2036}.aa-warn ul{margin:.25rem 0 0;padding-left:1.1rem}
[class*="st-key-row_"] button{justify-content:flex-start;text-align:left;border-radius:1.2rem;border:0;background:#321d3f;padding:.8rem 1.1rem;min-height:4.6rem}
[class*="st-key-row_"] button>div,[class*="st-key-row_"] button [data-testid="stMarkdownContainer"]{width:100%;justify-content:flex-start;text-align:left}
[class*="st-key-row_"] button p{display:block;white-space:normal;font-weight:400;font-size:.95rem;line-height:1.4;padding-left:3.4rem;position:relative;color:#cdb9d6}
[class*="st-key-row_"] button p strong{font-weight:600;font-size:1rem;color:#f7effa}
[class*="st-key-row_"] button p em{position:absolute;left:0;top:50%;transform:translateY(-50%);font-style:normal;font-weight:600;font-size:1.75rem;letter-spacing:-.03em;color:#f7effa}
[class*="st-key-row_"] button:hover{background:#432a53}
[class*="st-key-row_"] button[kind="primary"]{background:#f7effa!important}[class*="st-key-row_"] button[kind="primary"] :is(p,strong,em){color:#21112b!important}
@media(max-width:640px){.block-container{padding-top:3.6rem}.aa-head h1{font-size:1.9rem}[class*="st-key-nearest"]{display:none}
.aa-big b{font-size:4.5rem}.aa-line .new{font-size:1.35rem}[class*="st-key-card"]{padding:1.1rem!important}}
</style>"""


def style():
    st.html(CSS)


def head(title, text=""):
    st.html(f'<div class="aa-head"><h1>{escape(title)}</h1>' + (f"<p>{escape(text)}</p>" if text else "") + "</div>")


def flash(message, icon="✅"):
    """Show a message after the page reloads."""
    st.session_state["flash"] = (message, icon)


def show_flash():
    if "flash" in st.session_state:
        message, icon = st.session_state.pop("flash")
        st.toast(message, icon=icon)


def ago(moment):
    if not moment:
        return "never"
    seconds = (datetime.now() - moment).total_seconds()
    if seconds < 90:
        return "just now"
    if seconds < 5400:
        return f"{round(seconds / 60)} minutes ago"
    if seconds < 129600:
        hours = round(seconds / 3600)
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    return moment.strftime("%d %b %Y")


def plain(text):
    """Text from outside, with Markdown and web page code switched off."""
    for sign in "\\`*_{}[]<>#$|~:":
        text = text.replace(sign, "\\" + sign)
    return text


# ---------- jobs ----------

NEW = ' <span class="aa-new">New</span>'


def score_html(score):
    if score is None:
        return '<div class="aa-score low" aria-label="Not scored">?</div>'
    level = " good" if score >= 65 else " low" if score < 50 else ""
    return f'<div class="aa-score{level}" aria-label="{int(score)} percent match">{int(score)}</div>'


def posted(job):
    """The age of a post, counted from today and not from the day it was saved."""
    if not job.posted:
        return ""
    days = job_store.age_days(job)
    return f"Posted {'today' if days == 0 else 'yesterday' if days == 1 else f'{days} days ago'}" if days < 60 else "Posted over two months ago"


def job_html(job, extra="", chips=""):
    """A job's score, title, job ID and facts. Everything from outside is escaped."""
    facts = [job.company, job.location, job.employment_type, posted(job)]
    stated = pay.show(job)
    return (f'<div class="aa-job">{score_html(job.score)}<div><div class="aa-title">{escape(job.title)}{NEW if not job.closed and job_store.is_fresh(job) else ""}</div>'
            f'<div class="aa-soft"><span class="aa-id">{escape(job.code)}</span> '
            f'{escape(" · ".join(fact for fact in facts if fact))}</div>'
            f'<div class="aa-pay{"" if stated else " none"}">{escape(stated or "Pay not disclosed")}</div>{extra}{chips}</div></div>')


def big_job_html(job, have=(), missing=()):
    """One job in large type, for the Jobs page."""
    known, asked = len(have), len(have) + len(missing)
    facts = ", ".join(filter(None, [job.company, job.location, job.employment_type]))
    line = lambda name, skills: f'<div class="aa-label">{name}</div><div class="aa-list">{escape(", ".join(skills))}</div>' if skills else ""
    score = "?" if job.score is None else int(job.score)
    return (f'<div class="aa-big{"" if (job.score or 0) >= 50 else " low"}"><b aria-label="{score} percent match">{score}</b><span>{escape(job.code)}</span></div>'
            f'<div class="aa-name">{escape(job.title)}{NEW if not job.closed and job_store.is_fresh(job) else ""}</div>'
            f'<div>{escape(facts)}. {escape(pay.show(job) or "Pay not disclosed")}.</div><div class="aa-soft">{escape(posted(job))}</div>'
            + (f'<div class="aa-meter"><span>Skills</span><div class="aa-bar"><i style="width:{round(100 * known / asked)}%"></i></div>'
               f'<span>{known} of {asked}</span></div>' if asked else "")
            + line("In your resume", have) + line("Worth learning", missing) + spam_html(job))


def chips(have=(), missing=()):
    parts = [f'<span class="aa-chip have">{escape(skill)}</span>' for skill in have]
    parts += [f'<span class="aa-chip miss">Learn {escape(skill)}</span>' for skill in missing]
    return f'<div class="aa-chips">{"".join(parts)}</div>' if parts else ""


def pay_details(job, jobs):
    """What the post says about pay, what similar saved posts pay, and where the user can look further."""
    st.markdown(f"**Pay: {plain(pay.show(job)) or 'not disclosed'}**")
    st.caption(plain(" ".join(filter(None, [pay.details(job), pay.compare_text(job, jobs)]))))
    search = quote_plus(f"{job.title} salary {job.company} AmbitionBox Glassdoor")
    st.link_button("Look up salaries on Google ↗", f"https://www.google.com/search?q={search}")


def spam_html(job):
    if not job.suspicious:
        return ""
    points = "".join(f"<li>{escape(reason)}</li>" for reason in job.spam_reasons)
    advice = "Do not pay, and do not send documents or bank details." if job.suspicious == spam.SCAM else \
        "Look up the company yourself before you apply."
    return f'<div class="aa-warn {job.suspicious}"><b>{spam.LABELS[job.suspicious]}</b><ul>{points}</ul>{advice}</div>'


def steps(names, now):
    """A row of numbered steps. now counts from 0."""
    rows = "".join(f'<li class="{"done" if i < now else "now" if i == now else ""}">{"✓" if i < now else f"{i + 1}."} '
                   f"{escape(name)}</li>" for i, name in enumerate(names))
    st.html(f'<ol class="aa-steps">{rows}</ol>')


def line_html(changes, at):
    """One changed resume line in large type, with the progress through all of them."""
    parts = "".join(f'<i class="{"on" if index <= at else ""}"></i>' for index in range(len(changes)))
    if at >= len(changes):
        return (f'<div class="aa-title">You have read all {len(changes)} changed lines</div><div class="aa-parts">{parts}</div>'
                '<div class="aa-soft">Next, check the answers. Then approve at the end of this page. Nothing has been sent.</div>')
    change = changes[at][1]
    return (f'<div class="aa-title">Changed line {at + 1} of {len(changes)}: {escape(change["section"].capitalize())}</div>'
            f'<div class="aa-parts" role="img" aria-label="Line {at + 1} of {len(changes)}">{parts}</div>'
            f'<div class="aa-line"><small>Your original</small><p class="old">{escape(change["before"])}</p>'
            f'<small class="to">New wording</small><p class="new">{escape(change["after"])}</p></div>')


def flow(rows):
    st.html('<div class="aa-flow">' + "".join(f"<div><b>{int(value)}</b><span>{escape(label)}</span></div>"
                                              for label, value in rows) + "</div>")


def bar(value, total):
    share = min(100, round(100 * value / total)) if total else 0
    st.html(f'<div class="aa-bar" role="img" aria-label="{value} of {total}"><i style="width:{share}%"></i></div>')


# ---------- the worker ----------

def applied_today():
    with db.session() as s:
        return s.scalar(select(func.count()).select_from(db.Application).where(db.Application.applied_on == date.today()))


def worker_alive():
    return time.time() - (db.get_setting("worker_seen") or 0) < 40


def active_tasks():
    with db.session() as s:
        return list(s.scalars(select(db.Task).where(db.Task.state.in_(["waiting", "running"])).order_by(db.Task.id)))


def task_title(task):
    name = TASK_NAMES.get(task.kind, task.kind)
    with db.session() as s:
        if task.kind in ("prepare", "interview", "rounds"):
            job = s.get(db.Job, task.payload.get("job_id"))
        else:
            application = s.get(db.Application, task.payload.get("application_id")) if task.kind in ("fill", "letter") else None
            job = application.job if application else None
        if job:
            return f"{name}: {job.code}, {job.title} at {job.company}"
    return f"{name}: {task.payload['skill']}" if task.kind == "learn" else name


def _live(known):
    tasks = active_tasks()
    # Reload the whole page once when work finishes, so its results appear.
    if {task.id for task in tasks} != known:
        st.rerun()
    off = db.get_setting("agents_off")
    with st.container(border=True, key="card_live"):
        for task in tasks:
            state = "Paused on the Agents page" if task.kind in off else plain(task.progress)
            st.markdown(f"{'⏳' if task.state == 'running' else '🕒'} **{plain(task_title(task))}**  \n{state}")


def show_live_tasks():
    """Show running and waiting work, updated every few seconds without disturbing the rest of the page."""
    tasks = active_tasks()
    if db.get_setting("paused"):
        st.warning("Everything is paused. Turn it back on in Settings.", icon="⏸️")
    elif not worker_alive():
        st.error("The background worker is not running. Stop the website and start it again.", icon="⚠️")
    if tasks:
        st.fragment(_live, run_every=4)({task.id for task in tasks})


def open_application(application_id):
    st.session_state["application_id"] = application_id
    st.switch_page("applications.py")


# ---------- choices used in both the setup and Settings ----------

def ai_choice(place):
    """Choose and test an AI model. Returns True when one was just connected."""
    names = list(llm.PROVIDERS)
    now = llm.provider()
    name = st.radio("AI model", names, names.index(now) if now else 0, key=f"{place}_provider", horizontal=True,
                    format_func=lambda item: llm.PROVIDERS[item]["name"])
    chosen = llm.PROVIDERS[name]
    st.caption(chosen["about"])
    options = list(chosen["models"])
    if name == "ollama":
        have = llm.ollama_models()
        if have is None:
            st.warning("Ollama is not running on this computer. Install it from https://ollama.com/download and open it.")
        else:
            options = [item for item in have if "embed" not in item] or options
            if not have:
                st.info("Ollama has no model yet. Run this in a terminal. It downloads about 2.5 GB.")
                st.code("ollama pull qwen3:4b", language=None)
    else:
        st.info(f"With {chosen['name']}, job descriptions and lines of your resume are sent to that company to be "
                "reworded. Your phone, email and links are not part of those lines.")
    current = llm.model(name)
    if current not in options and name != "ollama":
        options.append(current)
    with st.form(f"{place}_ai", border=False):
        model = st.selectbox("Model", options, options.index(current) if current in options else 0,
                             accept_new_options=True, help="You can type another model name.")
        key = ""
        if chosen["key"]:
            saved = keys.hint(chosen["key"])
            key = st.text_input(f"{chosen['name']} API key", type="password", autocomplete="off",
                                placeholder=f"Saved, {saved}" if saved else "",
                                help="Kept only in the .env file on this computer. Leave blank to keep the saved one.")
            st.markdown(f"[Get a {chosen['name']} key]({chosen['page']}). Set a monthly spending limit there too.")
        if st.form_submit_button("Test and use this model", type="primary"):
            before = keys.get(chosen["key"]) if chosen["key"] else ""
            try:
                if key.strip():
                    keys.save(chosen["key"], key)
                with st.spinner("Testing the model. The first answer from Ollama can take a minute."):
                    llm.test(name, model)
            except (llm.NotReady, ValueError) as error:
                if key.strip():
                    keys.save(chosen["key"], before)
                st.error(str(error))
                return False
            llm.choose(name, model)
            return True
    return False


def mode_choice(place):
    """Choose how far the website goes by itself. Returns (mode, whether the choice is complete)."""
    names = list(MODES)
    now = db.get_setting("apply_mode")
    mode = st.radio("How to apply", names, names.index(now), key=f"{place}_mode",
                    format_func=lambda item: MODES[item][0], captions=[text for _, text in MODES.values()])
    if mode != db.AUTO:
        return mode, True
    with st.container(border=True, key=f"card_{place}_auto"):
        st.markdown("**Before you turn on Auto apply**")
        st.markdown(
            "- It sends applications in your name **without you reading them first**. A sent one cannot be taken back.\n"
            "- The fact check stops most added claims, but it can miss a small change in meaning.\n"
            "- It works only on Lever and Ashby forms. Everything else is prepared, and you "
            "send it yourself.\n"
            "- Each one waits 30 minutes first, so you can read or stop it. It is never sent if the spam check finds "
            "a warning, a required answer is blank, or the site shows a login or CAPTCHA.")
        agreed = st.checkbox("I understand, and I want the website to send applications for me",
                             now == db.AUTO, key=f"{place}_agree")
    return mode, agreed
