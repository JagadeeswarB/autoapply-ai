"""The resume tailor, and undoing one of its changes."""
import hashlib
import json
from datetime import datetime

from docx import Document

from orchestration.resume_workflow import _editable, _replace, tailor_resume
from services import paths
from services.resume_parser import load_master, read_lines
from services.resume_validator import check_document

__all__ = ["tailor_resume", "restore_line", "save_upload"]


def _new_name(old_name):
    stem = old_name.rsplit(".", 1)[0].split("_v2")[0]
    return f"{stem}_v2{datetime.now().strftime('%H%M%S%f')[:9]}.docx"


def restore_line(file_name, report, index):
    """Save a new version of the resume with one accepted change put back to the original wording."""
    changes = [dict(change) for change in report["changes"]]
    change = changes[index]
    document = Document(paths.OUTPUT_DIR / file_name)
    for line in read_lines(document):
        part = _editable(line)
        if not part:
            continue
        body, lead, text = part
        if text == change["after"]:
            _replace(body, lead, change["before"])
            break
        if line.text == change["after"] and line.text.endswith(text):
            label = line.text[:len(line.text) - len(text)]
            if change["before"].startswith(label):
                _replace(body, lead, change["before"][len(label):])
                break
    else:
        raise ValueError("This line could not be found in the resume. Edit it in Word and upload your version.")
    change.update(accepted=False, problems=["You restored the original line"])
    name = _new_name(file_name)
    document.save(paths.OUTPUT_DIR / name)
    master = [line.text for line in read_lines(load_master(paths.get_master_file()))]
    changed = {item["original_line"] for item in changes if item["accepted"]}
    problems = check_document(master, [line.text for line in read_lines(Document(paths.OUTPUT_DIR / name))], changed)
    return name, {**report, "file": name, "changes": changes, "problems": problems}


def save_upload(data, old_name, report):
    """Keep a resume the user edited in Word as a new version. The user's own edits are not fact-checked."""
    name = _new_name(old_name or "resume.docx")
    path = paths.OUTPUT_DIR / name
    path.write_bytes(data)
    try:
        if len("".join(line.text for line in read_lines(Document(path)))) < 200:
            raise ValueError
    except Exception:
        path.unlink()
        raise ValueError("This file could not be read as a Word resume.") from None
    digest = hashlib.sha256(data).hexdigest()
    return name, {**json.loads(json.dumps(report)), "file": name, "problems": [], "uploaded": digest}
