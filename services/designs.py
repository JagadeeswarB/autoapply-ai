"""PDF designs for the resume and the cover letter.

The words come from the approved Word file and are only laid out again. After each PDF is made, its text is read back
and compared, so nothing can get lost on the way. The PDFs have one column and real text, which hiring systems can read.
"""
import hashlib
import io
import re
import subprocess
import sys
from html import escape

import pdfplumber
from docx import Document
from docx.shared import Pt

from services import paths
from services.resume_parser import BULLET, read_lines

DESIGNS = {"classic": "Classic PDF", "modern": "Modern PDF", "compact": "Compact PDF"}
ABOUT = {"": "The tailored Word file, in your own resume's design.",
         "classic": "Serif type with a centred name. Suits banks, government and research.",
         "modern": "Clean type with green headings. Suits most technology companies.",
         "compact": "Smaller type and tight spacing. Helps a long resume fit on fewer pages."}

BASE = """@page{size:A4;margin:14mm 15mm}*{box-sizing:border-box;font-variant-ligatures:none}
body{margin:0;color:#1b2523;font:10.4pt/1.42 Calibri,"Segoe UI",Arial,sans-serif}
h1{font-size:21pt;line-height:1.15;margin:0 0 3pt}h2{break-after:avoid;margin:11pt 0 4pt}p{margin:0 0 3pt}
.contact{margin:0;overflow-wrap:anywhere}.title{font-weight:700;break-after:avoid;margin-top:5pt}
.split{display:flex;justify-content:space-between;gap:12pt}ul{margin:0 0 3pt;padding-left:14pt}
li{margin:0 0 2pt;break-inside:avoid}.letter p{margin:0 0 9pt;white-space:pre-line}.letter header{margin-bottom:22pt}"""
STYLES = {
    "classic": """body{font-family:Cambria,Georgia,"Times New Roman",serif;color:#111}header{text-align:center}
h2{font-size:11.5pt;text-transform:none;border-bottom:.7pt solid #333;padding-bottom:1.5pt}""",
    "modern": """h1{color:#0f5c53}h2{font-size:12pt;color:#0f766e;border-bottom:.7pt solid #b9d6d0;padding-bottom:2pt}
header{border-left:3.5pt solid #0f766e;padding-left:10pt}li::marker{color:#0f766e}""",
    "compact": """@page{margin:10mm 12mm}body{font-size:9.2pt;line-height:1.3}h1{font-size:16pt}h2{font-size:10.2pt;
margin:7pt 0 2pt;border-bottom:.5pt solid #888}p{margin:0 0 1.5pt}li{margin:0 0 1pt}.title{margin-top:3pt}""",
}


def _page(body, design, kind=""):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{kind}</title><style>{BASE}{STYLES[design]}'
            f'</style></head><body class="{kind}">{body}</body></html>')


def _is_title(line):
    runs = [run for run in line.paragraph.runs if run.text.strip()]
    return bool(runs) and all(run.bold for run in runs)


def resume_html(document, design):
    """Lay out a resume's lines: name, contact details, headings, titles, bullets and plain text."""
    header, body, in_list = [], [], False
    for line in read_lines(document):
        if line.section == "header" and not line.is_heading:
            header.append(line.text)
            continue
        bullet = line.is_bullet and not line.is_heading and line.section not in ("summary", "skills", "header")
        if bullet != in_list:
            body.append("<ul>" if bullet else "</ul>")
            in_list = bullet
        parts = [escape(part) for part in re.split(r"\t+", line.text)]
        text = "".join(f"<span>{part}</span>" for part in parts) if len(parts) > 1 else parts[0]
        split = " split" if len(parts) > 1 else ""
        if line.is_heading:
            body.append(f"<h2>{text}</h2>")
        elif bullet:
            body.append(f"<li>{escape(BULLET.sub('', line.text))}</li>")
        else:
            body.append(f'<p class="{"title" if _is_title(line) else ""}{split}">{text}</p>')
    if in_list:
        body.append("</ul>")
    top = f"<h1>{escape(header[0])}</h1>" + "".join(f'<p class="contact">{escape(text)}</p>' for text in header[1:]) \
        if header else ""
    return _page(f"<header>{top}</header>" + "".join(body), design, "resume")


def _words(text):
    return re.findall(r"[^\W_]+", text.lower())


def _print(markup, target, text):
    """Print a page to PDF in a program of its own, then check that every word arrived."""
    page = target.with_suffix(".html")
    page.write_text(markup, encoding="utf-8")
    try:
        done = subprocess.run([sys.executable.replace("pythonw.exe", "python.exe"), "-m", "services.designs", str(page), str(target)],
                              cwd=paths.CODE, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        done = None
    finally:
        page.unlink(missing_ok=True)
    if not done or done.returncode or not target.exists():
        raise ValueError("The PDF could not be made. It needs Microsoft Edge or Google Chrome. You can still use the Word file.")
    with pdfplumber.open(target) as pdf:
        have = "".join(_words("\n".join(page.extract_text() for page in pdf.pages)))
    lost = [word for word in _words(text) if word not in have]
    if lost:
        target.unlink()
        raise ValueError("Some words did not reach the PDF, so it was not kept: " + ", ".join(lost[:8]))
    return target


def resume_pdf(source, design):
    """The PDF of a resume file. A resume file never changes after it is made, so each PDF is made once."""
    stamp = hashlib.sha256(source.read_bytes()).hexdigest()[:8]
    target = paths.OUTPUT_DIR / f"{source.stem}_{design}_{stamp}.pdf"
    if not target.exists():
        document = Document(source)
        _print(resume_html(document, design), target, " ".join(line.text for line in read_lines(document)))
    return target


def contact_line(details):
    return " | ".join(details[name] for name in ("email", "phone", "current_city", "linkedin") if details.get(name))


def letter_file(text, details, design=""):
    """A cover letter as the bytes of a Word file, or of a PDF in a design."""
    name, contact = details.get("full_name", ""), contact_line(details)
    parts = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    if not design:
        document = Document()
        document.styles["Normal"].font.name, document.styles["Normal"].font.size = "Calibri", Pt(11)
        if name:
            document.add_heading(name, 1)
        if contact:
            document.add_paragraph(contact)
        for part in parts:
            document.add_paragraph(part).paragraph_format.space_after = Pt(10)
        output = io.BytesIO()
        document.save(output)
        return output.getvalue()
    top = (f"<h1>{escape(name)}</h1>" if name else "") + (f'<p class="contact">{escape(contact)}</p>' if contact else "")
    markup = _page(f"<header>{top}</header>" + "".join(f"<p>{escape(part)}</p>" for part in parts), design, "letter")
    target = paths.OUTPUT_DIR / f"letter_{hashlib.sha256(markup.encode()).hexdigest()[:16]}.pdf"
    if not target.exists():
        _print(markup, target, text)
    return target.read_bytes()


def pictures(pdf_file):
    """Each page as a PNG picture, for the preview on the website."""
    result = []
    with pdfplumber.open(pdf_file) as pdf:
        for page in pdf.pages:
            output = io.BytesIO()
            page.to_image(resolution=110, antialias=True).original.save(output, "PNG")
            result.append(output.getvalue())
    return result


def _main(page, target):
    from pathlib import Path

    from playwright.sync_api import sync_playwright

    from agents.filler import open_browser
    with sync_playwright() as tool:
        browser = open_browser(tool, headless=True)
        tab = browser.new_page(java_script_enabled=False)
        tab.goto(Path(page).as_uri())
        tab.pdf(path=target, prefer_css_page_size=True, print_background=True)
        browser.close()


if __name__ == "__main__":
    _main(*sys.argv[1:])
