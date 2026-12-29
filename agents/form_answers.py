"""Decides what goes into each field of a job form. The form filler and the browser extension both use it.

Only approved answers and Profile details are used. A question without one stays blank and is reported.
"""
from agents.preparer import answer_for
from services import questions


def plan(fields, required_labels, answers, use_saved=False):
    """Return (actions, labels already done, required questions left as (label, choices)).

    An action is {index, label, act, value}, where act is text, select, list or check.
    """
    approved = {item["field"]: item["answer"] for item in answers if item.get("field") and item["answer"]}
    exact = {" ".join(item["question"].lower().split()): item["answer"] for item in answers if item["answer"]}
    actions, done, left, groups = [], [], {}, {}

    def add(field, act, value):
        actions.append({"index": field["index"], "label": field["label"], "act": act, "value": value})

    def saved(label, choices=()):
        return questions.find(label, choices) if use_saved else ""

    for field in fields:
        kind, label = field["type"], field["label"]
        if not field["visible"] or kind in ("hidden", "file", "submit", "button", "password", "search"):
            continue
        if kind in ("radio", "checkbox"):
            groups.setdefault(field["name"] or label, []).append(field)
            continue
        if questions.CONSENT.search(label) and field["tag"] != "textarea" and kind in ("list", "select-one"):
            value = ""  # only the user may agree to something
        else:
            value = exact.get(label.lower()) or answer_for(label, approved)[0] or saved(label, field["options"])
        if not value and "cover" in label.lower() and field["tag"] == "textarea":
            value = exact.get("cover note", "")
        if value and field["tag"] == "select":
            value = next((option for option in field["options"] if option.lower() == value.lower()), None)
            if value:
                add(field, "select", value)
        elif value and kind == "list":
            if not field["filled"]:
                add(field, "list", value)
        elif value:
            add(field, "text", value)
        if value or field["filled"]:
            done.append(label)
        elif field["required"]:
            left[label or "A field without a name"] = field["options"]
    for members in groups.values():
        label = members[0]["label"]
        options = [member["option"] for member in members if member["option"]]
        # Only the user's own approved answer to exactly this question picks a choice. Consent stays with the user.
        value = "" if questions.CONSENT.search(label) else exact.get(label.lower(), "") or saved(label, options)
        match = next((member for member in members if value and member["option"].lower() == value.lower()), None)
        if match:
            add(match, "check", value)
        if match or any(member["checked"] for member in members):
            done.append(label)
        elif any(member["required"] for member in members):
            left[label or "A choice"] = options
    known = {" ".join(label.lower().split()) for label in [*done, *left]}
    for label in required_labels:
        if label.lower() not in known and not any(label.lower() in name or name and name in label.lower() for name in known):
            left[label] = []
    return actions, done, list(left.items())


def uploads(fields):
    """Which file fields take the resume and the cover letter, as {"resume": index, "letter": index}."""
    found = {}
    for field in fields:
        words = f"{field['name']} {field['label']}".lower()
        if field["type"] != "file":
            continue
        if "cover" in words:
            found.setdefault("letter", field["index"])
        elif "resume" in words or "cv" in words.replace("/", " ").split():
            found.setdefault("resume", field["index"])
    return found
