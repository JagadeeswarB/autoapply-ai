"""Load the master resume and split it into sections.

Everything works on an in-memory Document. The master file is only ever read.
"""
import re
from collections import Counter
from statistics import median

import pdfplumber
from docx import Document
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from docx.text.paragraph import Paragraph

HEADINGS = {
    "summary": ["summary", "professional summary", "career summary", "profile", "professional profile",
                "profile summary", "summary of qualifications", "about me", "about", "objective", "career objective", "executive summary"],
    "skills": ["skills", "technical skills", "key skills", "core skills", "core competencies", "skill set",
               "technical expertise", "technologies", "tools and technologies", "technical proficiency",
               "skills and tools", "skills summary"],
    "experience": ["experience", "work experience", "professional experience", "employment history",
                   "work history", "employment", "career history", "internship", "internships"],
    "projects": ["projects", "key projects", "personal projects", "academic projects", "project experience",
                 "selected projects", "relevant projects", "projects undertaken"],
    "education": ["education", "academic background", "educational qualifications", "academic qualifications",
                  "education and training", "academics", "qualifications", "educational background"],
    "other": ["certifications", "certificates", "certifications and training", "awards", "achievements",
              "publications", "languages", "interests", "hobbies", "declaration", "references",
              "personal details", "personal information", "courses", "volunteering", "contact"],
}
HEADING_LOOKUP = {name: section for section, names in HEADINGS.items() for name in names}
BULLET = re.compile(r"^\s*[•●▪■◦‣⁃∙·➢➤✓\uf0b7\uf0a7*–-]\s*(?=\S)")


def heading_section(text):
    name = re.sub(r"[^a-z ]", " ", text.lower().replace("&", " and "))
    return HEADING_LOOKUP.get(" ".join(name.split()))


class Line:
    """One non-empty paragraph, with the section it belongs to."""

    def __init__(self, paragraph, section, is_heading):
        self.paragraph = paragraph
        self.section = section
        self.is_heading = is_heading
        self.text = paragraph.text.strip()

    @property
    def is_bullet(self):
        properties = self.paragraph._p.pPr
        numbered = properties is not None and properties.numPr is not None
        style = (self.paragraph.style.name or "").lower() if self.paragraph.style is not None else ""
        # Some resumes write achievements as plain sentences, without bullets.
        sentence = len(self.text) > 90 or (len(self.text) > 60 and self.text.endswith("."))
        return bool(numbered or "list" in style or BULLET.match(self.text) or sentence)


def _pdf_line_text(chars):
    """Return a line's text, closing up headings written as "S K I L L S"."""
    text = chars[0]["text"]
    usual = max(0, median([right["x0"] - left["x1"] for left, right in zip(chars, chars[1:])] or [0]))  # wide lettering
    for left, right in zip(chars, chars[1:]):
        # Some PDFs move the pen instead of writing a space.
        moved = right["x0"] - left["x1"] > usual + 0.2 * right["size"] and left["text"].strip() and right["text"].strip()
        text += (" " if moved else "") + right["text"]
    words = text.split()
    if len(words) < 5 or sum(len(word) == 1 for word in words) < 0.8 * len(words):
        return " ".join(words)
    letters = [char for char in chars if char["text"].strip()]
    gaps = [right["x0"] - left["x1"] for left, right in zip(letters, letters[1:])]
    wide = 2 * median(gaps)
    return letters[0]["text"] + "".join(
        (" " if gap > wide else "") + char["text"] for gap, char in zip(gaps, letters[1:]))


def _pdf_rows(pdf):
    """Return the visual rows of a PDF from top to bottom."""
    rows = []
    for page in pdf.pages:
        pieces = []
        for piece in page.dedupe_chars().extract_words(keep_blank_chars=True, x_tolerance_ratio=1, return_chars=True):
            text = _pdf_line_text(piece["chars"])
            if text:
                pieces.append({"text": text, "x0": piece["x0"], "x1": piece["x1"], "y": piece["bottom"],
                               "font": piece["chars"][0]["fontname"]})
        pieces.sort(key=lambda piece: piece["y"])
        same_row = []
        for piece in pieces:
            if same_row and piece["y"] - same_row[-1][0]["y"] < 3:
                same_row[-1].append(piece)
            else:
                same_row.append([piece])
        for row in same_row:
            row.sort(key=lambda piece: piece["x0"])
            separator = " " if len(row[0]["text"]) == 1 else "\t"  # a lone bullet mark
            rows.append({**row[0], "x1": row[-1]["x1"], "text": separator.join(piece["text"] for piece in row)})

    # Bold flags in PDFs are unreliable, so titles are rows that do not use the most common font.
    letters = Counter()
    for row in rows:
        letters[row["font"]] += len(row["text"])
    for row in rows:
        row["bold"] = row["font"] != letters.most_common(1)[0][0]
    return rows


def _pdf_items(rows):
    """Join wrapped rows and label each item as a heading, bullet, title or plain text."""
    left = min(row["x0"] for row in rows)
    right = max(row["x1"] for row in rows)
    items, section, previous = [], "header", None
    for row in rows:
        text = row["text"]
        found = heading_section(text)
        if found:
            section = found
            items.append({"kind": "heading", "text": text})
            previous = None
            continue
        first_word = text.split()[0]
        letter_width = (row["x1"] - row["x0"]) / max(len(text), 1)
        # A row continues the one above when its first word would not have fitted there.
        continues = (
            previous and section != "header" and not row["bold"] and not BULLET.match(text)
            and not re.match(r"[A-Z][\w &/]{2,40}:", text)
            and (text[0].islower() or not re.search(r"[.!?]$", previous["text"]))
            and previous["x1"] + (len(first_word) + 1) * letter_width > right - 5)
        if continues:
            items[-1]["text"] += " " + text
        else:
            # Many PDFs draw bullets as shapes, so the only trace in the text is the indent.
            indented = section in ("summary", "experience", "projects") and row["x0"] - left > 5
            bullet = BULLET.match(text) or (indented and not row["bold"])
            items.append({"kind": "bullet" if bullet else "title" if row["bold"] else "text",
                          "text": BULLET.sub("", text) if bullet else text})
        previous = None if row["bold"] else row
    return items


def _pdf_to_document(path):
    """Rebuild a PDF as a simple one-column Document. The PDF's design is not kept."""
    with pdfplumber.open(path) as pdf:
        rows = _pdf_rows(pdf)
        links = [link["uri"] for page in pdf.pages for link in page.hyperlinks if (link.get("uri") or "").startswith("http")]
    document = Document()
    if not rows:
        return document
    section = document.sections[0]
    section.top_margin = section.bottom_margin = Inches(0.5)
    section.left_margin = section.right_margin = Inches(0.6)
    width = section.page_width - section.left_margin - section.right_margin
    for name, size in (("Normal", 10), ("Heading 1", 16), ("Heading 2", 11.5)):
        style = document.styles[name]
        style.font.name, style.font.size = "Arial", Pt(size)
        style.element.rPr.rFonts.attrib.pop(qn("w:asciiTheme"), None)
        style.element.rPr.rFonts.attrib.pop(qn("w:hAnsiTheme"), None)
        style.paragraph_format.space_after = Pt(2)
    document.styles["Heading 2"].paragraph_format.space_before = Pt(8)

    for index, item in enumerate(_pdf_items(rows)):
        if index == 0:
            document.add_heading(item["text"], level=1)
            continue
        if item["kind"] == "heading":
            if links:  # link targets are invisible in the text, so write them out once
                document.add_paragraph(" | ".join(dict.fromkeys(links)))
                links = []
            document.add_heading(item["text"], level=2)
            continue
        paragraph = document.add_paragraph(style="List Bullet" if item["kind"] == "bullet" else None)
        paragraph.add_run(item["text"]).bold = item["kind"] == "title" or None
        if "\t" in item["text"]:
            paragraph.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
    return document


def load_master(path):
    """Return the master resume as an in-memory Document."""
    if path.suffix.lower() == ".pdf":
        return _pdf_to_document(path)
    return Document(path)


def read_lines(document):
    """Return every non-empty paragraph in order, including those in tables."""
    lines, section = [], "header"
    for element in document.element.body.iter(qn("w:p")):
        # Word stores a second copy of each text box for older versions.
        if any(parent.tag.endswith("}Fallback") for parent in element.iterancestors()):
            continue
        paragraph = Paragraph(element, document._body)
        if not paragraph.text.strip():
            continue
        found = heading_section(paragraph.text)
        section = found or section
        lines.append(Line(paragraph, section, bool(found)))
    return lines


def resume_text(lines):
    return "\n".join(line.text for line in lines)


def bullet_groups(lines, section):
    """Group consecutive bullets, which normally means one group per role or project."""
    groups, current = [], []
    for line in lines:
        if line.section == section and not line.is_heading and line.is_bullet:
            current.append(line)
        elif current:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups
