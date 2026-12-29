import hashlib

import streamlit as st
from sqlalchemy import select

from services import db, llm, marks, mock, voice
from website import common

SPEAK_CSS = """
button{font:inherit;font-weight:600;color:#f7effa;background:transparent;border:1px solid #cdb9d6;border-radius:2rem;padding:.5rem 1.1rem;cursor:pointer}
button:hover{background:#432a53}button:focus-visible{outline:3px solid #c7a9ff;outline-offset:3px}p{margin:0;color:#cdb9d6}
"""
# Only voices that are on the device are used, so the question is not sent to a speech service.
SPEAK_JS = """
export default function({parentElement, data}) {
  const button = parentElement.querySelector('button'), note = parentElement.querySelector('p'), synth = window.speechSynthesis;
  const pick = () => {
    const mine = synth ? synth.getVoices().filter(voice => voice.localService && voice.lang.startsWith('en')) : [];
    return ['en-IN', 'en-GB', 'en-US'].map(lang => mine.find(voice => voice.lang.replace('_', '-') === lang)).find(Boolean) || mine[0];
  };
  const speak = () => {
    const voice = pick();
    if (!voice) return;
    synth.cancel();
    const words = new SpeechSynthesisUtterance(data.text);
    words.voice = voice; words.lang = voice.lang; words.rate = .95;
    synth.speak(words);
  };
  const ready = () => {
    const found = Boolean(pick());
    button.hidden = !found; note.hidden = found;
    if (found && data.auto && button.dataset.said !== data.text) { button.dataset.said = data.text; speak(); }
  };
  button.onclick = speak;
  ready();
  if (synth) synth.addEventListener('voiceschanged', ready);
  return () => { if (synth) { synth.removeEventListener('voiceschanged', ready); synth.cancel(); } };
}
"""
speaker = st.components.v2.component("speak_question", html='<button type="button" hidden>🔊 Hear the question again</button>'
                                     '<p hidden>This browser has no English voice of its own, so read the question instead.</p>', css=SPEAK_CSS, js=SPEAK_JS)

common.head("Mock interview", "Practise aloud. You hear a question, answer it, and get feedback on what you said.")
common.show_live_tasks()
state = st.session_state

with db.session() as s:
    applications = [item for item in s.scalars(select(db.Application).order_by(db.Application.updated.desc())) if item.status not in (db.REJECTED, db.WITHDRAWN)]
    applications.sort(key=lambda item: item.status != db.INTERVIEW)
jobs = {item.job_id: item.job for item in applications}


def move(index, follow=""):
    """Go to a question, or to its follow-up."""
    state["mock_index"], state["mock_follow"] = index, follow


def number(value):
    return f"{value:g}"


def show_marks(found):
    """The mark, why each part got its points, and a plan for the next try made from the person's own words."""
    st.markdown(f"### {number(found['mark'])} out of 10  \n{marks.level(found['mark'])}")
    common.bar(found["mark"], 10)
    if found.get("most"):
        st.caption(f"An answer that {'only partly answers' if found['most'] > 2 else 'does not answer'} the question gets {found['most']} at most.")
    for part in found["parts"]:
        line = f"**{part['name']}: {number(part['got'])} of {part['of']}**"
        if part["said"]:
            line += f"  \nYou said: “{common.plain(part['said'])}”"
        if part["raise"]:
            line += f"  \nTo raise it: {common.plain(part['raise'])}"
        st.markdown(line)
    if any(part["got"] < part["of"] for part in found["parts"]):
        with st.expander("A plan for your next try"):
            first = found["parts"][0]["raise"]
            st.markdown((f"{common.plain(first)}\n\n" if first else "") + "\n".join(f"{place}. **{step['name']}:** " + (f"keep “{common.plain(step['said'])}”" if step["said"] else
                                  f"“{step['opening']} …” Finish this with something true from your own work.") for place, step in enumerate(found["plan"], 1)))


def show_turn(turn):
    """The feedback on one answer."""
    found = turn["feedback"]
    if turn.get("marks"):
        show_marks(turn["marks"])
    if found and found["good"]:
        st.markdown(f"**What worked:** {common.plain(found['good'])}")
    if found and found["missing"]:
        st.markdown("**What you could add**\n" + "\n".join(f"- {common.plain(point)}" for point in found["missing"]))
    if found and found["better"]:
        st.markdown(f"**How to say it better:** {common.plain(found['better'])}")
    if not found:
        st.caption("The AI model gave no comment this time, so these points are counted by the website only.")
    st.markdown("**How you said it**\n" + "\n".join(f"- {common.plain(remark)}" for remark in turn["remarks"]))


def set_up_speaking():
    """The one-time download, and the choice of speech model."""
    if any(task.kind == "voice" for task in common.active_tasks()):
        st.info("Speaking is being set up. You can type your answers until it is ready.")
        return
    with st.container(border=True, key="card_voice"):
        st.markdown("**Answer by speaking**")
        st.write("A free speech model (Whisper) turns your answer into text on this computer. It is a one-time download, plus about 300 MB for the "
                 "packages it needs, and can take 10 minutes. Until then, you can type your answers.")
        name = st.radio("Speech model", list(voice.MODELS), format_func=lambda name: f"{voice.MODELS[name][0]} ({voice.MODELS[name][1]})")
        if st.button("Download and set up", type="primary"):
            db.add_task("voice", model=name)
            st.rerun()


def choose():
    """Start a practice, or look at an old one."""
    if not jobs:
        st.info("A mock interview needs a job. Prepare an application first.")
        st.page_link("jobs.py", label="Go to Jobs", icon=":material/work:")
        return
    with st.container(border=True, key="card_start"):
        wanted = state.get("interview_job")
        ids = list(jobs)
        job_id = st.selectbox("Job", ids, ids.index(wanted) if wanted in ids else 0,
                              format_func=lambda key: f"{jobs[key].code}  {jobs[key].title} at {jobs[key].company}")
        left, right = st.columns(2)
        kind = left.selectbox("Round", list(mock.KINDS), format_func=mock.KINDS.get)
        count = right.selectbox("Questions", [3, 5, 8], 1)
        if st.button("Start the interview", type="primary", icon=":material/play_arrow:"):
            state["mock_id"] = mock.start(job_id, kind, count)
            move(0)
            st.rerun()
    if not voice.model():
        set_up_speaking()
    st.caption(("Your answers and the feedback stay on this computer. " if llm.is_local() else
                "The text of your answers goes to the AI company you chose in Settings. Recordings do not. ")
               + "A recording is only held in memory while you are on its question, and is never saved.")
    old = [row for row in mock.history() if row.turns]
    if old:
        st.subheader("Earlier practice")
    for row in old:
        with db.session() as s:
            job = s.get(db.Job, row.job_id)
        with st.expander(f"{row.at:%d %b, %H:%M}  {common.plain(job.title)} at {common.plain(job.company)}, {len(row.turns)} answers"):
            show_summary(row)
            with st.container(horizontal=True):
                if len([turn for turn in row.turns if not turn["follow_up"]]) < len(row.questions) and st.button("Go on with it", key=f"more{row.id}"):
                    open_again(row)
                if st.button("Delete", key=f"delete{row.id}"):
                    mock.delete(row.id)
                    st.rerun()
    if old and st.button("Delete all practice"):
        mock.delete()
        st.rerun()
    if voice.model():
        with st.expander("Speech model"):
            st.write(f"{voice.MODELS[voice.model()][0]} is in use. It is kept in the folder data/voice.")
            other = next(name for name in voice.MODELS if name != voice.model())
            with st.container(horizontal=True):
                if st.button(f"Use the other one: {voice.MODELS[other][0].lower()} ({voice.MODELS[other][1]})"):
                    db.add_task("voice", model=other)
                    st.rerun()
                if st.button("Delete the speech model"):
                    voice.remove()
                    st.rerun()


def open_again(row):
    answered = {turn["question"] for turn in row.turns}
    state["mock_id"] = row.id
    move(next((index for index, item in enumerate(row.questions) if item["question"] not in answered), 0))
    st.rerun()


def show_summary(row):
    total = marks.overall(row.turns)
    if total is not None:
        st.markdown(f"### {number(total)} out of 10 on average  \n{marks.level(total)}")
        common.bar(total, 10)
        st.markdown("\n".join(f"- {number(turn['marks']['mark'])} of 10: {common.plain(turn['question'])}" for turn in row.turns if turn.get("marks")))
    for heading, lines in mock.summary(row):
        st.markdown(f"**{heading}**\n" + "\n".join(f"- {common.plain(line)}" for line in lines))
    for turn in row.turns:
        st.markdown(f"**{'Follow-up: ' if turn['follow_up'] else ''}{common.plain(turn['question'])}**")
        st.text(turn["answer"])
        show_turn(turn)
        st.divider()


def interview(row):
    index = min(state.get("mock_index", 0), len(row.questions) - 1)
    item, follow = row.questions[index], state.get("mock_follow", "")
    question = follow or item["question"]
    job = jobs.get(row.job_id)
    st.markdown(f"**{mock.KINDS[row.kind]}**" + (f" for {common.plain(job.title)} at {common.plain(job.company)}" if job else ""))
    common.bar(index + 1, len(row.questions))
    turn = next((turn for turn in row.turns if turn["question"] == question), None)
    key = hashlib.sha1(f"{row.id}{question}".encode()).hexdigest()[:10]
    attempt = state.get(f"try{key}", 0)
    if turn and state.get(f"again{key}"):
        turn = None
    with st.container(border=True, key="card_question"):
        st.caption("Follow-up question" if follow else f"Question {index + 1} of {len(row.questions)}")
        st.subheader(common.plain(question), anchor=False)
        speaker(data={"text": question, "auto": turn is None}, key=f"speak{key}")
        if turn is None and item["points"] and not follow:
            with st.expander("What a good answer covers"):
                st.markdown("\n".join(f"- {common.plain(point)}" for point in item["points"]))
                if item["example"]:
                    st.caption("A line you can use")
                    st.text(item["example"])
    if turn is None:
        box, seconds = f"text{key}{attempt}", 0
        if voice.model():
            sound = st.audio_input("Record your answer", key=f"sound{key}{attempt}")
            if sound is not None:
                data = sound.getvalue()
                mark = hashlib.sha1(data).hexdigest()
                if state.get("heard", {}).get("mark") != mark:
                    try:
                        with st.spinner("Turning your answer into text"):
                            text, seconds = voice.hear(data, mock.hints(job) if job else ())
                        state["heard"] = {"mark": mark, "seconds": seconds}
                        state[box] = text
                    except (ValueError, RuntimeError) as error:
                        state["heard"] = {"mark": mark, "seconds": 0}
                        st.error(str(error))
                seconds = state["heard"]["seconds"]
        text = st.text_area("Your answer. Correct any word that was heard wrongly." if voice.model() else "Type your answer the way you would say it",
                            key=box, height=170)
        with st.container(horizontal=True):
            if st.button("Get feedback", type="primary"):
                try:
                    with st.spinner("Reading your answer. The model on this computer can take a minute." if llm.is_local() else "Reading your answer"):
                        mock.answer(row.id, question, text, seconds, bool(follow))
                    state.pop(f"again{key}", None)
                    state.pop("heard", None)
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
            if st.button("Skip" if index + 1 < len(row.questions) else "Skip and finish"):
                step(row, index)
            if st.button("Finish now"):
                finish(row)
        return
    with st.container(border=True, key="card_feedback"):
        show_turn(turn)
        with st.expander("Your answer"):
            st.text(turn["answer"])
    st.caption("The marks are practice guidance. They look at how complete your answer is, not at your voice or accent, and they do not check if a technical point is correct. The "
               "comments come from an AI model and can be wrong.")
    asked = turn["feedback"]["follow_up"] if turn["feedback"] else ""
    if asked:
        st.markdown(f"**They might ask next:** {common.plain(asked)}")
    with st.container(horizontal=True):
        if st.button("Next question" if index + 1 < len(row.questions) else "Finish", type="primary"):
            step(row, index)
        if asked and st.button("Answer the follow-up"):
            move(index, asked)
            st.rerun()
        if st.button("Try this one again"):
            state[f"again{key}"], state[f"try{key}"] = True, attempt + 1
            st.rerun()


def step(row, index):
    if index + 1 < len(row.questions):
        move(index + 1)
        st.rerun()
    finish(row)


def finish(row):
    state["mock_done"] = row.id
    state.pop("mock_id", None)
    st.rerun()


current = mock.get(state["mock_id"]) if state.get("mock_id") else None
finished = mock.get(state["mock_done"]) if state.get("mock_done") and not current else None
if current:
    interview(current)
elif finished and finished.turns:
    st.subheader("Your practice")
    if st.button("Start another practice", type="primary"):
        state.pop("mock_done")
        st.rerun()
    show_summary(finished)
    st.caption("The marks are practice guidance. They cannot predict a real interview.")
else:
    state.pop("mock_done", None)
    choose()
