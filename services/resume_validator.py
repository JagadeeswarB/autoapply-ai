"""Python checks on text the model wrote. Nothing here trusts the model."""
import re
from functools import lru_cache

ALIASES = [
    {"machine learning", "ml"}, {"natural language processing", "nlp"}, {"artificial intelligence", "ai"},
    {"deep learning", "dl"}, {"scikit-learn", "sklearn", "scikit learn"}, {"power bi", "powerbi"},
    {"amazon web services", "aws"}, {"google cloud platform", "google cloud", "gcp"},
    {"postgresql", "postgres"}, {"large language models", "large language model", "llms", "llm"},
    {"a/b testing", "ab testing"}, {"javascript", "js"}, {"kubernetes", "k8s"},
    {"exploratory data analysis", "eda"}, {"tensorflow", "tensor flow"}, {"pytorch", "torch"},
    {"generative ai", "gen ai", "genai"}, {"sagemaker", "amazon sagemaker", "aws sagemaker"}, {"data visualization", "data visualisation"},
]
# Words that raise the level of a claim. They are allowed only if the source used them.
INFLATED = set("""led lead leading managed managing headed spearheaded architected owned directed mentored
supervised expert expertise senior principal deployed deploying deployment production productionized
enterprise award winning extensive proven advanced strategic significantly drastically
specializing specialized specialising specialised proficient skilled""".split())
# "Wrote queries for a model" must not become "Built a model".
OWNERSHIP = {"built", "build", "building", "developed", "developing", "designed", "designing", "created",
             "creating", "implemented", "implementing", "engineered", "launched", "established", "trained"}
LEADING = {"led", "lead", "leading", "managed", "managing", "headed", "supervised", "mentored", "directed"}
FILLER = {"worked", "work", "working", "responsible", "involved", "various", "helped", "etc"}
STOP = set("""a an and are as at be by for from in into is it its of on or that the their this to using
used use with within through via across while which who will you your we our new more other such""".split())


def _words(text):
    return re.findall(r"[a-z0-9][a-z0-9+#./-]*[a-z0-9+#]|[a-z0-9]", text.lower())


def _stem(word):
    for ending in ("isations", "izations", "isation", "ization", "ations", "ation", "ments", "ment",
                   "ising", "izing", "ised", "ized", "ings", "ing", "ies", "ers", "er", "ed", "es",
                   "ion", "s", "e", "y"):
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            return word[:-len(ending)]
    return word


def stems(text):
    parts = [piece for word in _words(text) for piece in [word, *re.split(r"[/.-]", word)] if piece]
    return {_stem(part) for part in parts}


def has_term(text, term):
    """Whether text names a skill, by whole words and common short forms."""
    pattern = _term_pattern(term.lower().strip())
    return bool(pattern and pattern.search(text.lower()))


@lru_cache(maxsize=2000)
def _term_pattern(term):
    names = {term}
    for group in ALIASES:
        if names & group:
            names |= group
    names = sorted(re.escape(name) for name in names if name)
    return re.compile(rf"(?<![a-z0-9])(?:{'|'.join(names)})(?![a-z0-9+#])") if names else None


def numbers(text):
    return {value.replace(",", "") for value in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def check_rewrite(original, rewritten, master, jd_text, jd_skills):
    """Return the reasons a rewrite is not supported by its original. Empty means it passed."""
    problems = []
    if not rewritten.strip():
        return ["empty text"]
    if len(rewritten) > max(1.6 * len(original), len(original) + 80):
        problems.append("much longer than the original")

    extra = sorted(numbers(rewritten) - numbers(original))
    if extra:
        problems.append("new number: " + ", ".join(extra))
    lost = sorted(numbers(original) - numbers(rewritten))
    if lost:
        problems.append("dropped number: " + ", ".join(lost))

    # A skill from elsewhere in the resume must not be moved into this role either.
    skills = [skill for skill in jd_skills if has_term(rewritten, skill) and not has_term(original, skill)]
    if skills:
        problems.append("skill not in the original line: " + ", ".join(skills))

    source, resume, job = stems(original), stems(master), stems(jd_text)
    words = [word for word in _words(rewritten) if word not in STOP and not word.isdigit()]
    added = [word for word in words if not stems(word) & source]

    inflated = sorted({word for word in added if word in INFLATED})
    if inflated:
        problems.append("stronger claim: " + ", ".join(inflated))
    if set(words) & OWNERSHIP and not set(_words(original)) & OWNERSHIP:
        problems.append("claims you built something the original does not say you built")
    details = {word for word in _words(original) if word not in STOP | FILLER}
    dropped = sorted(word for word in details if not stems(word) & stems(rewritten))
    if len(dropped) > 0.25 * len(details):
        problems.append("dropped details: " + ", ".join(dropped))
    if set(_words(original)) & LEADING and not set(words) & LEADING:
        problems.append("dropped that you led or managed people")
    copied = sorted({word for word in added if stems(word) & job and not stems(word) & resume})
    if copied:
        problems.append("job-description wording not in your resume: " + ", ".join(copied))

    # "A tool" must not become "tools".
    before = set(_words(original))
    several = sorted(word for word in set(words) - before if word.endswith("s") and not word.endswith("ss")
                     and word[:-1] in before and len(word) > 3)
    if several:
        problems.append("one thing became several: " + ", ".join(several))

    names = re.findall(r"(?<=[a-z,;] )[A-Z][\w+#.-]*|\b\w*[a-z][A-Z]\w*|\b[A-Z]{2,}\b", rewritten)
    unknown = sorted({name.rstrip(".") for name in names if not stems(name) & source})
    if unknown:
        problems.append("name not in the original line: " + ", ".join(unknown))
    return problems


def check_document(master_lines, output_lines, changed_originals):
    """Compare the saved resume with the master. Returns a list of problems."""
    problems = []
    master = "\n".join(master_lines)
    output = "\n".join(output_lines)
    extra = sorted(numbers(output) - numbers(master))
    if extra:
        problems.append("Numbers not in the master resume: " + ", ".join(extra))
    kept = {line.lower() for line in output_lines}
    missing = [line for line in master_lines if line not in changed_originals and line.lower() not in kept]
    if missing:
        problems.append("Lines missing from the new resume: " + "; ".join(line[:80] for line in missing))
    return problems
