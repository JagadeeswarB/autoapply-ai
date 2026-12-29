"""Pay stated in a job post. It is only read, never guessed.

Most employers in India leave pay out, so a job without it is shown as "Not disclosed". Comparisons use only other saved posts
that state their pay, and always say so.
"""
import re
from dataclasses import dataclass
from functools import lru_cache
from statistics import median

SIGNS = {"₹": "INR", "rs": "INR", "inr": "INR", "$": "USD", "usd": "USD", "€": "EUR", "eur": "EUR", "£": "GBP", "gbp": "GBP"}
UNITS = {"k": 1e3, "l": 1e5, "lac": 1e5, "lacs": 1e5, "lakh": 1e5, "lakhs": 1e5, "lpa": 1e5, "m": 1e6, "cr": 1e7, "crore": 1e7,
         "crores": 1e7}
MONEY = r"(₹|\brs\.?|\binr|\$|\busd|€|\beur|£|\bgbp)?\s*(\d[\d,]*(?:\.\d+)?)\s*(lpa|lakhs?|lacs?|crores?|cr|k|l|m)?(?![a-z])"
RANGE = MONEY + r"(?:\s*(?:-|–|—|\bto\b|\band\b)?\s*" + MONEY + r")?"
PERIOD = re.compile(r"^[\s.,)]*(?:(?:a|an|per|/|every)\s*(year|annum|yr|month|hour|hr|day|week)\b|(p\.?\s?a\b|annually|yearly|p\.?\s?m\b|monthly|hourly))",
                    re.I)
# A number counts only right after a word for pay, so sales figures and insurance cover are left alone.
LABEL = re.compile(r"\b(salary|pay|ctc|compensation|package|stipend|remuneration)\b[^\d₹$€£.%\n]{0,40}?\n{0,3}[^\d₹$€£.%\n]{0,12}?(?=" + MONEY + ")", re.I)
OTHER_MONEY = re.compile(r"^[^.\n]{0,25}\b(bonus|insurance|cover|allowance|credit|advance|referral|reimburse\w*|revenue|funding)", re.I)
NOT_OFFERED = re.compile(r"\b(current|present|last|previous|expected|your|existing)\s*$", re.I)
FEWEST = 4           # fewer posts than this say nothing about usual pay
NOT_THE_ROLE = set("senior sr junior jr lead principal staff engineer developer specialist associate manager intern the and of for in at with "
                   "to years experience remote onsite hybrid chennai bengaluru bangalore india i ii iii full time".split())


@dataclass(frozen=True)
class Pay:
    low: float | None
    high: float
    currency: str
    period: str      # year, month, week, day or hour
    source: str = ""  # listing or description

    @property
    def odd(self):
        """A very wide range is probably a typing mistake in the post."""
        return bool(self.low and self.high / self.low > 5)

    def yearly(self):
        times = {"year": 1, "month": 12}.get(self.period)
        return None if times is None or self.odd else ((self.low or self.high) * times, self.high * times)


def _amounts(match, first=1):
    """The two ends of a matched range, and its currency."""
    sign, low, low_unit, sign2, high, high_unit = match.groups()[first - 1:first + 5]
    low_unit, high_unit = (low_unit or "").lower(), (high_unit or "").lower()
    value = lambda text, unit: float(text.replace(",", "")) * UNITS.get(unit, 1)
    # "12 - 18 lakhs" means lakhs at both ends.
    start = value(low, low_unit or (high_unit if high and float(low.replace(",", "")) < 1000 else ""))
    end = value(high, high_unit) if high else None
    units = {low_unit, high_unit} - {"", "k", "m"}
    named = (sign or sign2 or "").lower().rstrip(".")
    return start, end, SIGNS.get(named, "INR" if units else ""), "lpa" in units, bool(units)


def _read(text, start=0, source=""):
    match = re.compile(RANGE, re.I).search(text, start)
    if not match:
        return None
    try:
        low, high, currency, yearly, lakhs = _amounts(match)
    except ValueError:
        return None
    if high is not None and high < low:
        high = None  # two unrelated numbers
    after = text[match.end():match.end() + 40]
    if not currency or OTHER_MONEY.search(after):
        return None
    found = PERIOD.search(after)
    word = (found.group(1) or found.group(2)).lower().replace(".", "").replace(" ", "") if found else ""
    period = "year" if yearly else {"annum": "year", "yr": "year", "pa": "year", "annually": "year", "yearly": "year", "pm": "month",
                                    "monthly": "month", "hr": "hour", "hourly": "hour"}.get(word, word)
    top = high or low
    if not period:
        if not lakhs and top < (100000 if currency == "INR" else 10000):
            return None
        period = "year"
    limit = re.search(r"\b(up ?to|max(imum)?|upto)\W*$", text[max(0, match.start() - 14):match.start()], re.I)
    return Pay(None if limit and high is None else low, top, currency, period, source)


@lru_cache(maxsize=4000)
def _stated(salary, description):
    if salary and (found := _read(salary, source="listing")):
        return found
    for label in LABEL.finditer(description or ""):
        if NOT_OFFERED.search(description[max(0, label.start() - 12):label.start()]):
            continue
        # The label's own match ends where the number starts, so "up to" before it is still seen.
        found = _read(description, label.end(), "description")
        if found and re.compile(MONEY, re.I).match(description, label.end()):
            return found
    return None


def stated(job):
    """The pay a post states, or None."""
    return _stated(job.salary or "", job.description or "")


def money(value, currency="INR"):
    if currency == "INR":
        for size, name in ((1e7, "crore"), (1e5, "lakh")):
            if value >= size:
                return f"₹{value / size:.2f}".rstrip("0").rstrip(".") + f" {name}"
        return f"₹{value:,.0f}"
    return {"USD": "$", "EUR": "€", "GBP": "£"}.get(currency, currency + " ") + f"{value:,.0f}"


def _span(low, high, currency):
    if low is None:
        return f"Up to {money(high, currency)}"
    return money(low, currency) if low == high else f"{money(low, currency)} to {money(high, currency)}"


def show(job):
    """One line about a job's pay, such as "₹15 lakh to ₹18 lakh a year". Empty when the post does not state it."""
    found = stated(job)
    if not found:
        return (job.salary or "").strip()
    return f"{_span(found.low, found.high, found.currency)} {'an' if found.period == 'hour' else 'a'} {found.period}"


def details(job):
    """More about the stated pay: each month, where it was read, and a warning about odd figures."""
    found = stated(job)
    if not found:
        return ("As the job site wrote it." if job.salary else
                "The post does not state its pay. Many employers leave it out. Ask for the range in the first call.")
    parts = []
    if found.odd:
        parts.append("The range is unusually wide, so the post may have a typing mistake. Ask before you rely on it")
    elif found.period == "year":
        low, high = found.yearly()
        monthly = _span(None if found.low is None else low / 12, high / 12, found.currency)
        parts.append(f"{monthly} a month before tax and deductions")
    parts.append("Read from the job description" if found.source == "description" else "Stated by the job site")
    return ". ".join(parts) + "."


def _role(title):
    text = re.sub(r"[^a-z ]", " ", title.lower())
    text = re.sub(r"\bml\b", "machine learning", re.sub(r"\bartificial intelligence\b", "ai", text))
    return {word for word in text.split() if word not in NOT_THE_ROLE}


def compare(job, jobs):
    """What similar saved posts pay each year, as (low, high, currency, number of posts), or None when there are too few."""
    role, mine = _role(job.title), stated(job)
    found = {}
    for other in jobs:
        words, item = _role(other.title), stated(other)
        if other.id == job.id or not item or not item.yearly() or other.suspicious or not words or not role:
            continue
        if len(role & words) / min(len(role), len(words)) < .6 or mine and item.currency != mine.currency:
            continue
        found.setdefault(item.currency, {})[(other.company.lower(), item.yearly())] = item.yearly()
    currency = max(found, key=lambda name: len(found[name]), default=None)
    rows = list(found[currency].values()) if currency else []
    if len(rows) < FEWEST:
        return None
    return median(low for low, _ in rows), median(high for _, high in rows), currency, len(rows)


def compare_text(job, jobs):
    found = compare(job, jobs)
    if not found:
        return ""
    low, high, currency, count = found
    return (f"{count} other posts in your list for similar titles state their pay. Their middle is {_span(low, high, currency)} a year. "
            "It mixes experience levels, and it is not this employer's figure.")


# ---------- amounts the user types ----------

def typed(text):
    """A yearly amount from something like "12 LPA", "12", "₹12,00,000" or "1 lakh a month". Returns (amount, currency) or None."""
    text = (text or "").strip()
    if re.fullmatch(r"\d{1,3}(\.\d+)?", text):
        return (float(text) * 1e5, "INR") if float(text) else None  # a bare small number means lakhs a year
    if re.fullmatch(r"\d[\d,]*", text):
        text = f"₹{text}"
    found = _read(text)
    if not found or found.period not in ("year", "month"):
        return None
    return found.high * (12 if found.period == "month" else 1), found.currency


def amounts(text):
    """Every yearly amount written in a question, in order."""
    found = []
    for match in re.compile(RANGE, re.I).finditer(text or ""):
        item = _read(match.group(0) + text[match.end():match.end() + 20])
        if item and item.period in ("year", "month") and not item.odd:
            times = 12 if item.period == "month" else 1
            found += [(value * times, item.currency) for value in ([item.low] if item.low and item.low != item.high else []) + [item.high]]
    return list(dict.fromkeys(found))
