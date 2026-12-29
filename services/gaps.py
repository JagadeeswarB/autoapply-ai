"""What a job asks for that the resume does not show, and study plans for it.

The website finds the gaps and lays out the days with fixed rules. The AI model only suggests practice tasks.
"""
import re

from agents.evidence import best_lines
from services import learning, llm, profile
from services.matching import YEARS, skills_in
from services.resume_validator import has_term

NICE = re.compile(r"nice to have|good to have|bonus|desirable|preferred|an? (added )?advantage|\bplus\b", re.I)
MUST = re.compile(r"minimum|require|must|need|bring|responsib|day to day|what you|looking for|qualification|about", re.I)
DEGREE = re.compile(r"\b(bachelor|master|degree|ph\.?d|b\.?tech|m\.?tech|b\.?e\b|graduate)", re.I)
SENIOR = re.compile(r"\b(staff|principal|lead|head|architect|manager|director)\b", re.I)
# Topics beside the known skills that a post can ask for, with the words that name them.
TOPICS = {
    "Fraud detection": r"fraud", "Risk modelling": r"risk (assessment|model\w*|scor\w*|analy\w*)|credit risk", "Anomaly detection": r"anomal(y|ies)|outlier detection",
    "Payments": r"payments?\b(?! (terms|of))", "E-commerce": r"e-?commerce", "Healthcare data": r"healthcare|clinical", "Banking and finance": r"\bbanking|financial services|fintech",
    "Real-time systems": r"real[- ]time (decision\w*|scoring|inference|system\w*|data|stream\w*|monitor\w*|process\w*)|low[- ]latency", "Rule engines": r"rules? engines?",
    "Graph methods": r"\bgraph (neural|method|model|network|analytic|algorithm|learning)\w*|with graph,|\bGNNs?\b", "Model monitoring and drift": r"drift\w*|(model|and|ml) monitoring|monitoring (of )?models?",
    "Model evaluation": r"(model|llm|and|offline|own\w* of) evaluation|evaluat\w+ (models?|llms?|metrics)|evaluation (framework|metric|pipeline)s?",
    "AI agents": r"multi-?agent|agentic|\bai agents?\b|agent (orchestration|framework)s?", "Model Context Protocol": r"\bMCP\b|model context protocol", "Vector stores": r"vector (store|db|database|search)s?",
    "LLM cost and speed": r"(cost|latency) (and \w+ )?optimi[sz]ation|quanti[sz]ation|inference optimi[sz]ation|\bvllm\b", "Guardrails and responsible AI": r"guardrails?|responsible ai|ai (safety|governance|ethics)",
    "Data pipelines": r"data pipelines?", "Data modelling": r"data model(l?ing)\b", "Data warehousing": r"data (warehous\w+|lake\w*)", "Data quality": r"data (quality|validation|governance)",
    "System design": r"system design|distributed systems?|scalable (systems?|architectures?)", "Unit testing": r"unit test\w*|automated test\w*|test automation", "Monitoring tools": r"\b(prometheus|grafana|datadog|observability)\b",
    "Experiment design": r"experiment(al)? design|design\w* (of )?experiments?|hypothesis test\w*", "Bayesian methods": r"bayesian", "Optimisation": r"operations research|linear programming|mathematical optimi[sz]ation",
    "Survival analysis": r"survival analysis", "Marketing mix modelling": r"(marketing|media) mix|attribution model\w*", "Customer analytics": r"\bchurn|customer (segmentation|lifetime)|propensity",
    "Demand planning": r"demand (planning|forecast\w*)|supply chain", "Dashboards": r"dashboards?", "Diffusion models": r"diffusion models?|stable diffusion", "Multimodal models": r"multi-?modal",
    "Edge deployment": r"edge (device|deployment|ai)s?|on-device|tensorrt|\bonnx\b", "3D vision": r"\bslam\b|point clouds?|3d vision|lidar", "Research writing": r"publications?|peer[- ]reviewed",
    "Cloud infrastructure": r"infrastructure as code|cloud infrastructure", "Security": r"\b(cyber ?security|application security|owasp)\b", "Design patterns": r"design patterns?|object[- ]oriented"}
SAME = {"AI agents": ("LangGraph",), "Vector stores": ("Vector Database", "Embeddings"), "Demand planning": ("Forecasting",), "Dashboards": ("Tableau", "Power BI", "Looker")}
WHERE = ["asked for", "nice to have", "named only as a degree subject"]


def lines_of(post):
    """The post's lines once each, with whether a line is only nice to have."""
    seen, nice, rows = set(), False, []
    for line in re.split(r"\n+|(?<=[a-z)]\.)(?=[A-Z])", post or ""):
        line = " ".join(line.split())
        if not line or line in seen:
            continue
        seen.add(line)
        if len(line) < 90 and (line.endswith(":") or not re.search(r"[.!?,;]$", line)) and len(line.split()) < 13:
            nice = True if NICE.search(line) else False if MUST.search(line) else nice
        rows.append((line, nice or len(line) > 40 and bool(re.search(r"\b(is|are|would be) (a |an )?(big |huge |strong )?(plus|bonus|advantage|preferred)\b", line, re.I))))
    return rows


def short_post(post, limit=6500):
    """The post without repeated lines. A very long one keeps its start and the part from its requirements on."""
    lines = [line for line, _ in lines_of(post)]
    text = "\n".join(lines)
    if len(text) <= limit:
        return text
    start = next((text.index(line) for line in lines if len(line) < 90 and re.search(r"require|qualif|bring|need|must|looking for", line, re.I)), 0)
    return text[:limit // 4] + "\n...\n" + text[max(start, limit // 4):][:limit * 3 // 4]


def years_asked(post):
    """Every amount of experience the post asks for, the smallest first."""
    found = set()
    for line, _ in lines_of(post):
        for match in YEARS.finditer(line):
            around = line[max(0, match.start() - 60):match.end() + 60].lower()
            if int(match.group(1)) <= 25 and "experience" in around and not re.search(r"founded|history|over the last|past", around):
                found.add(int(match.group(1)))
    return sorted(found)


def my_years():
    try:
        return float((profile.load() or {}).get("years_experience") or 0)
    except ValueError:
        return 0


def experience(job, short=False):
    """One honest line about the years asked for, or "". The short form is for the AI model."""
    asked, have = years_asked(job.description), my_years()
    if not asked or not have:
        return ""
    if short:
        return f"Years of experience: the job wants {asked[-1]} or more, the person has {have:g}" + (", so they are below what it asks" if have < asked[-1] else "")
    show = f"{have:g} year{'' if have == 1 else 's'}"
    asks = f"{asked[-1]}+ years of experience" + (f" in one place and {asked[0]}+ in another" if asked[0] != asked[-1] else "")
    if have >= asked[-1]:
        return f"The post asks for {asks}. You have {show}, so you meet that."
    text = f"The post asks for {asks}. You have {show}. That is a real gap, and a course cannot close it."
    if SENIOR.search(job.title):
        text += " The title is also a senior one, so expect questions about leading work and people."
    return text


def missing(job):
    """[(skill, 0 to 2)] for the skills the resume does not show, the most important first. The number is a place in WHERE."""
    lines, rows = lines_of(job.description), []
    for skill in learning.missing_for(job):
        named = [(line, nice) for line, nice in lines if has_term(line, skill)]
        real = [nice for line, nice in named if not DEGREE.search(line)]
        rows.append((skill, 2 if named and not real else 1 if real and all(real) else 0, -len(real)))
    rows.sort(key=lambda row: row[1:])
    return [(skill, place) for skill, place, _ in rows]


def have(job):
    gone = {skill for skill, _ in missing(job)}
    return [skill for skill in skills_in(job.description) if skill not in gone] if profile.resume_text() else []


def others(job):
    """[(topic, 0 or 1)] beside the known skills, such as fraud detection, that the post names and the resume does not."""
    resume = profile.resume_text()
    if not resume:
        return []
    shown, lines, rows = set(skills_in(resume)), lines_of(job.description), []
    gone = {skill for skill, _ in missing(job)}
    for topic, rule in TOPICS.items():
        named = [nice for line, nice in lines if re.search(rule, line, re.I) and not DEGREE.search(line)]
        if named and not re.search(rule, resume, re.I) and not {*SAME.get(topic, ())} & (shown | gone):
            rows.append((topic, int(all(named)), -len(named)))
    rows.sort(key=lambda row: row[1:])
    return [(topic, place) for topic, place, _ in rows]


def topics(job=None, question="", limit=7):
    """What to study, the most important first: [(name, why)]."""
    asked = [skill for skill in skills_in(question)]
    if asked:
        return [(skill, "you asked about it") for skill in asked[:6]]
    if job:
        rows = sorted([*missing(job), *others(job)], key=lambda row: row[1])
        return [(name, WHERE[place]) for name, place in rows if place < 2][:limit]
    return [(skill, f"asked for by {count} job{'' if count == 1 else 's'} that suit you") for skill, count, _ in learning.suggestions(6)]


# ---------- the study plan ----------

NUMBER = {"one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10}
LENGTH = re.compile(r"\b(\d{1,3}|one|two|three|four|five|six|seven|ten|an?)[ -]*(day|week|month)s?\b", re.I)
PLAN = {"type": "object", "required": ["parts"], "properties": {"parts": {"type": "array", "items": {
    "type": "object", "required": ["tasks", "finish"], "properties": {
        "tasks": {"type": "array", "minItems": 2, "maxItems": 3, "items": {"type": "string"}}, "finish": {"type": "string"}}}}}}


def length(question):
    """(number of parts, "Day" or "Week"), or None when no time is named."""
    found = LENGTH.search(question)
    if not found:
        return None
    number, unit = found.group(1).lower(), found.group(2).lower()
    count = NUMBER.get(number) or int(number) if not number.isdigit() else int(number)
    if unit == "month":
        count, unit = count * 4, "week"
    if unit == "day" and count > 7:
        count, unit = -(-count // 7), "week"
    return max(1, min(count, 12)), unit.capitalize()


PRACTICE = "Practise explaining your work"


def _own_work(job, new):
    """The practice day. It is written here and not by the model, because it is about what the person really did."""
    try:
        lines = best_lines(job.description if job else " ".join(new), 2)
    except (ValueError, OSError):
        lines = []
    tasks = ["Write two of your own projects as short stories: the situation, your task, what you did and the result." +
             (f" Start from these resume lines: “{'” and “'.join(line.rstrip('.') for line in lines)}”." if lines else ""),
             "Say each story aloud in under two minutes, then shorten it."]
    if new:
        tasks.append(f"Prepare one honest sentence about what is new to you: “I have started learning {new[0]}, and I have built [your small example].”")
    return {"tasks": tasks, "finish": "Two stories you can tell without notes, and one honest answer about your gaps."}


def lay_out(rows, count, job):
    """Give every day or week its topics. The last one is for practice, when there are three or more."""
    names = [name for name, _ in rows]
    last = PRACTICE + (f" for {job.title}" if job else " in an interview")
    study = count - 1 if count >= 3 or not names else count
    if not names:
        return [["Practise your strongest skills"]] * study + [[last]] if study else [[last]]
    if len(names) >= study:
        # The first topics get a part of their own, and no part has more than two.
        parts = [[] for _ in range(study)]
        for index, name in enumerate(names[:study * 2]):
            parts[index % study].append(name)
    else:
        each, more = divmod(study, len(names))
        parts = []
        for index, name in enumerate(names):
            turns = each + (index < more)
            parts += [[name if turn == 0 else f"{name}: {'go deeper' if turn < turns - 1 else 'a small project'}"] for turn in range(turns)]
    return parts + ([[last]] if count > study else [])


def plan(question, job=None, size=None):
    """A study plan: {"topics": rows, "parts": [{"title", "tasks", "finish", "links"}]}."""
    count, unit = size or length(question) or (7, "Day")
    rows = topics(job, question)
    layout = lay_out(rows, count, job)
    practice = layout[-1][0] if len(layout[-1]) == 1 and layout[-1][0].startswith(PRACTICE) else ""
    strong = have(job)[:6] if job else list(skills_in(profile.resume_text()))[:6]
    study = layout[:-1] if practice else layout
    listed = "\n".join(f"{unit} {number}: {' and '.join(names)}" for number, names in enumerate(study, 1))
    found = {"parts": []} if not study else llm.ask_json(
        f"You are a practical study coach. For every {unit.lower()} in the list, in the same order, give 2 or 3 hands-on tasks and one 'finish': a small, "
        "concrete thing to have ready at the end, such as a notebook, a query or a one-minute answer. Each task is one plain sentence of at most 22 "
        "words that starts with a verb and says exactly what to do. Keep to the topics listed and make each task different. Never include links, "
        "prices or promises. Never say that the person has done something.",
        f"The person has {my_years():g} years of experience and already knows: {', '.join(strong) or 'not given'}.\n"
        + (f"The job: {job.title}. " if job else "") + f"Give exactly {len(study)} parts:\n{listed}", PLAN, 400 + 190 * len(study), 0.3)
    parts = []
    for index, names in enumerate(layout):
        if names == [practice]:
            parts.append({"title": f"{unit} {index + 1}: {practice}", "links": [], **_own_work(job, [name for name, _ in rows])})
            continue
        given = found["parts"][index] if index < len(found["parts"]) and isinstance(found["parts"][index], dict) else {}
        tasks = [_clean(task) for task in given.get("tasks", []) if _clean(task)][:3]
        base = [name.split(":")[0] for name in names]
        parts.append({"title": f"{unit} {index + 1}: {' and '.join(names)}",
                      "tasks": tasks or [f"Read a beginner's guide to {base[0]}.", f"Try one small example of {base[0]} yourself."],
                      "finish": _clean(given.get("finish")) or "A page of notes in your own words.",
                      "links": [[name, learning.link(name)[1]] for name in base if any(name == row[0] for row in rows)]})
    return {"topics": rows, "parts": parts}


def fit(job):
    """A plain answer to "is this job a good fit for me": [lines]. It does not predict an interview."""
    strong, lacking, asked, mine = have(job), [name for name, _ in topics(job)], years_asked(job.description), my_years()
    short = asked and mine and mine < asked[-1]
    share = len(strong) / max(1, len(strong) + sum(place < 2 for _, place in missing(job)))
    if short and mine < asked[0] * .6 or share < .4:
        verdict = "Probably not yet. Jobs closer to what you have done now are a better use of your time."
    elif short:
        verdict = "It is a stretch. Your skills fit, but the post asks for more years than you have. Apply if you really want it, and put easier matches first."
    elif share >= .7:
        verdict = "Yes, on paper it fits you well."
    else:
        verdict = "Partly. You have some of what it asks for, so check the missing parts before you spend time on it."
    return [verdict, f"Your resume shows: {', '.join(strong) or 'none of the skills the website knows'}.",
            f"It does not show: {', '.join(lacking)}." if lacking else "", experience(job)]


def _clean(text):
    text = " ".join(str(text or "").split())[:260]
    return "" if re.search(r"https?:|www\.", text) else text
