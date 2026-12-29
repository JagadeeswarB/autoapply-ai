"""Pieces shared by the website's pages."""
import time
from datetime import date, datetime
from html import escape
from urllib.parse import quote_plus

import streamlit as st
from sqlalchemy import func, select

from services import db, keys, llm, pay, spam

STATUS_COLOURS = {db.DRAFT: "orange", db.APPROVED: "blue", db.APPLIED: "green", db.INTERVIEW: "violet",
                  db.OFFER: "green", db.REJECTED: "gray", db.WITHDRAWN: "gray"}
TASK_NAMES = {"search": "Job search", "source": "Career page check", "prepare": "Prepare application",
              "fill": "Fill in form", "backup": "Backup", "learn": "Study plan",
              "letter": "Cover letter", "interview": "Interview questions", "mail": "Reply check"}
MODES = {
    db.MANUAL: ("Manual apply", "The website prepares everything. You open the job and apply there yourself."),
    db.SEMI: ("Semi apply", "After you approve, the website fills in Lever, Ashby and Greenhouse forms in a window. You "
                            "check and press Submit."),
    db.AUTO: ("Auto apply", "The website also approves and submits strong matches on Lever and Ashby, up to your daily "
                            "number. Everything unclear comes to you."),
}

# Text and lines are mixed from the current text colour, so they follow the light and dark theme.
CSS = """<style>
.block-container{padding-top:3.2rem;max-width:1180px}
[class*="st-key-card"]{background:[card];border-radius:.9rem;box-shadow:0 1px 2px rgba(10,40,33,.05)}
[class*="st-key-next"]{background:[next];border:0!important;border-radius:1rem}
[class*="st-key-next"] h3,[class*="st-key-next"] p{color:#fff!important}
[class*="st-key-next"] button{background:#fff!important;color:#0c4f48!important;border:0!important;font-weight:650}
[class*="st-key-next"] button p{color:#0c4f48!important}
[data-testid="stSidebarNavLink"]{border-radius:.6rem}
.aa-head h1{font-size:2rem;line-height:1.15;margin:0;padding:0;letter-spacing:-.02em;text-wrap:balance}
.aa-head p{margin:.4rem 0 0;max-width:68ch;color:color-mix(in srgb,currentColor 72%,transparent)}
[class*="st-key-next"]{padding:1.3rem 1.5rem!important}[class*="st-key-next"] h3{padding:0 0 .3rem}
.aa-job{display:flex;gap:1rem;align-items:flex-start}
.aa-job>div:last-child{min-width:0;flex:1}
.aa-title{font-weight:680;font-size:1.06rem;line-height:1.3;overflow-wrap:anywhere}
.aa-soft{color:color-mix(in srgb,currentColor 68%,transparent);font-size:.9rem;overflow-wrap:anywhere}
.aa-pay{font-size:.92rem;font-weight:620;margin-top:.2rem}.aa-pay.none{font-weight:400;color:color-mix(in srgb,currentColor 62%,transparent)}
.aa-id{font-family:Consolas,"SF Mono",monospace;font-size:.8rem;padding:.1rem .42rem;border-radius:.35rem;white-space:nowrap;
background:color-mix(in srgb,currentColor 9%,transparent)}
.aa-ring{--c:#8a9692;width:3.3rem;height:3.3rem;flex:none;border-radius:50%;display:grid;place-items:center;
font-weight:750;font-size:.98rem;font-variant-numeric:tabular-nums;
background:radial-gradient(closest-side,[card] 79%,transparent 81%),conic-gradient(var(--c) calc(var(--v)*1%),
color-mix(in srgb,currentColor 13%,transparent) 0)}
.aa-chips{display:flex;flex-wrap:wrap;gap:.35rem;margin-top:.55rem}
.aa-chip{font-size:.8rem;padding:.14rem .55rem;border-radius:99px;border:1px solid color-mix(in srgb,currentColor 20%,transparent)}
.aa-chip.have{background:color-mix(in srgb,#0f9d86 17%,transparent);border-color:transparent}
.aa-chip.miss{background:color-mix(in srgb,#e08a00 17%,transparent);border-color:transparent}
.aa-flow{display:grid;grid-template-columns:repeat(auto-fit,minmax(112px,1fr));border-radius:.9rem;overflow:hidden;
background:[card];border:1px solid color-mix(in srgb,currentColor 14%,transparent)}
.aa-flow div{padding:.95rem 1.1rem;border-left:1px solid color-mix(in srgb,currentColor 11%,transparent)}
.aa-flow div:first-child{border-left:0}
.aa-flow b{display:block;font-size:1.65rem;line-height:1.1;font-variant-numeric:tabular-nums}
.aa-flow span{font-size:.86rem;color:color-mix(in srgb,currentColor 70%,transparent)}
.aa-steps{display:flex;flex-wrap:wrap;gap:.5rem 1.4rem;margin:.2rem 0 .4rem;padding:0!important;list-style:none}
.aa-steps li{display:flex;gap:.5rem;align-items:center;margin:0;font-size:.93rem;color:color-mix(in srgb,currentColor 62%,transparent)}
.aa-steps li b{width:1.55rem;height:1.55rem;border-radius:50%;display:grid;place-items:center;font-size:.82rem;
border:1.5px solid color-mix(in srgb,currentColor 45%,transparent)}
.aa-steps li.done b{background:#0f8a78;border-color:#0f8a78;color:#fff}
.aa-steps li.now{color:inherit;font-weight:680}.aa-steps li.now b{border-color:#0f9d86;box-shadow:0 0 0 3px color-mix(in srgb,#0f9d86 25%,transparent)}
.aa-bar{height:.6rem;border-radius:99px;background:color-mix(in srgb,currentColor 13%,transparent);overflow:hidden;margin:.55rem 0}
.aa-bar i{display:block;height:100%;border-radius:99px;background:#0f9d86}
.aa-warn{border-radius:.6rem;padding:.65rem .85rem;margin-top:.6rem;font-size:.92rem;background:color-mix(in srgb,#e08a00 15%,transparent)}
.aa-warn.scam{background:color-mix(in srgb,#d23c2f 16%,transparent)}.aa-warn ul{margin:.25rem 0 0;padding-left:1.1rem}
@media(max-width:640px){.block-container{padding-top:3.6rem}.aa-flow{grid-template-columns:repeat(3,1fr)}.aa-head h1{font-size:1.6rem}}
</style>"""


def style():
    dark = st.context.theme.type == "dark"
    st.html(CSS.replace("[card]", "#14211e" if dark else "#ffffff")
            .replace("[next]", "linear-gradient(110deg,#0c4f48,#12695f)" if dark else "linear-gradient(110deg,#0f5c53,#14796d)"))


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

def ring(score):
    if score is None:
        return '<div class="aa-ring" style="--v:0" aria-label="Not scored">?</div>'
    colour = "#0f9d86" if score >= 70 else "#d98200" if score >= 50 else "#8a9692"
    return f'<div class="aa-ring" style="--v:{int(score)};--c:{colour}" aria-label="{int(score)} percent match">{int(score)}</div>'


def job_html(job, extra="", chips=""):
    """A job's score, title, job ID and facts. Everything from outside is escaped."""
    facts = [job.company, job.location, job.employment_type, f"Posted {job.posted}" if job.posted else ""]
    stated = pay.show(job)
    return (f'<div class="aa-job">{ring(job.score)}<div><div class="aa-title">{escape(job.title)}</div>'
            f'<div class="aa-soft"><span class="aa-id">{escape(job.code)}</span> '
            f'{escape(" · ".join(fact for fact in facts if fact))}</div>'
            f'<div class="aa-pay{"" if stated else " none"}">{escape(stated or "Pay not disclosed")}</div>{extra}{chips}</div></div>')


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
    rows = "".join(f'<li class="{"done" if i < now else "now" if i == now else ""}"><b>{"✓" if i < now else i + 1}</b>'
                   f"{escape(name)}</li>" for i, name in enumerate(names))
    st.html(f'<ol class="aa-steps">{rows}</ol>')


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
        if task.kind in ("prepare", "interview"):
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
