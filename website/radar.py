"""The map on Home. The nearer a dot is to the user, the better the job matches. The angle means nothing.

The picture is drawn here as an SVG. The best jobs are named and can be opened.
On a phone the names would be too small, so a list replaces it.
"""
import hashlib
import math
from html import escape

import streamlit as st

from services import job_store

WIDTH, HEIGHT, MIDDLE, FLOOR = 1000, 500, 500, 492
FAR, NEAR, LOWEST = 485, 92, 50  # the outer ring is a score of 50, and nothing is drawn on top of "You"
RINGS = ((50, "#321d3f"), (65, "#432a53"), (75, "#553768"), (85, "#6d4b82"))
NAMED, DOTS = 4, 70
CSS = """
.aa-radar svg{display:block;width:100%;height:auto}text{font-family:inherit;fill:#f7effa}
.n{font-size:20px;font-weight:600;letter-spacing:-.02em}.m,.s{font-size:17px}.y{font-size:18px;font-weight:600;fill:#21112b}
[data-job]{cursor:pointer}g[data-job]:hover .n,g[data-job]:focus-visible .n{text-decoration:underline}
[data-job]:focus{outline:0}[data-job]:focus-visible{outline:3px solid #c7a9ff;outline-offset:3px;border-radius:8px}
.aa-near{display:none;list-style:none;margin:0;padding:0}.aa-near li{margin:0 0 .5rem}
.aa-near button{display:flex;gap:1rem;align-items:center;width:100%;text-align:left;font:inherit;padding:.8rem 1.1rem;border:0;border-radius:1.2rem;background:#321d3f;color:#f7effa}
.aa-near b{font-size:1.7rem;font-weight:600;color:#ffab91}.aa-near span{font-weight:600;line-height:1.3}
.aa-near small{display:block;font-size:.92rem;font-weight:400;color:#cdb9d6}
@media(max-width:640px){.aa-radar{display:none}.aa-near{display:block}}
"""
JS = """
export default function({parentElement, data, setTriggerValue}) {
  const place = parentElement.querySelector('.place');
  if (place.dataset.shown !== data.shown) { place.innerHTML = data.html; place.dataset.shown = data.shown; }
  const open = event => {
    const job = event.target.closest('[data-job]');
    if (!job || event.type === 'keydown' && !(job.tagName === 'g' && (event.key === 'Enter' || event.key === ' '))) return;
    event.preventDefault();
    setTriggerValue('job', job.dataset.job);
  };
  place.addEventListener('click', open);
  place.addEventListener('keydown', open);
  return () => { place.removeEventListener('click', open); place.removeEventListener('keydown', open); };
}
"""
_map = st.components.v2.component("match_map", html='<div class="place"></div>', css=CSS, js=JS)


def radius(score):
    return max(NEAR, FAR - (min(score, 100) - LOWEST) * 9.34)


def _short(text, length=24):
    return text if len(text) <= length else text[:length - 1].rstrip() + "…"


def _overlap(one, two):
    return one[0] < two[2] and two[0] < one[2] and one[1] < two[3] and two[1] < one[3]


def _spot(job, label, boxes, points):
    """The roomiest free place for a job, or None. Returns (x, y, the box it needs, the side of its name)."""
    away, start, best = radius(job.score), int(hashlib.sha1(job.id.encode()).hexdigest(), 16) % 150, None
    for step in range(0, 150, 2):
        angle = math.radians(15 + (start + step) % 150)
        x, y = MIDDLE - away * math.cos(angle), FLOOR - away * math.sin(angle)
        space, wide = min(math.dist((x, y), point) for point in points), 26 + 11 * max(len(label), 11)
        for side in (1, -1) if label else (0,):
            box = {0: (x - 9, y - 9, x + 9, y + 9), 1: (x - 16, y - 24, x + wide, y + 34), -1: (x - wide, y - 24, x + 16, y + 34)}[side]
            if box[0] < 0 or box[2] > WIDTH or box[1] < 0 or label and box[3] > FLOOR - 28 or any(_overlap(box, other) for other in boxes):
                continue
            # A name to the right of its dot is easier to scan, so the left side must be clearly roomier.
            if best is None or space - (25 if side < 0 else 0) > best[0] + 1:
                best = (space - (25 if side < 0 else 0), x, y, box, side)
    return best and best[1:]


def place(jobs):
    """[(job, x, y, label or "", side of the label)]. Dots are spread out so that names stay readable. The same jobs always land in the same places."""
    placed, boxes, points = [], [], [(MIDDLE, FLOOR)]
    named = jobs[:NAMED]
    for job in jobs[:DOTS]:
        label = _short(job.company) if job in named else ""
        spot = _spot(job, label, boxes, points)
        if spot is None and label:  # many jobs at the same distance leave no room for a name, so it becomes a plain dot
            label, spot = "", _spot(job, "", boxes, points)
        if spot is None:
            continue  # the job is still on the Jobs page
        x, y, box, side = spot
        points.append((x, y))
        if label:
            boxes.append(box)
        placed.append((job, x, y, label, side))
    return placed


def draw(jobs):
    """Show the map for jobs that are already in order, the best first. Returns the named jobs and how many dots there are."""
    parts = [f'<path d="M{MIDDLE - radius(score):.0f} {FLOOR}a{radius(score):.0f} {radius(score):.0f} 0 0 1 {2 * radius(score):.0f} 0z" fill="{colour}"/>'
             f'<text x="{MIDDLE + radius(score) - 10:.0f}" y="{FLOOR - 12}" text-anchor="end" class="s">{score}</text>' for score, colour in RINGS]
    placed = place(jobs)
    for job, x, y, label, side in reversed(placed):
        about = escape(f"{job.title} at {job.company}, {job.score} percent match", quote=True)
        if label:
            parts.append(f'<g data-job="{escape(job.id)}" role="button" tabindex="0" aria-label="{about}"><circle cx="{x:.0f}" cy="{y:.0f}" r="13" fill="#ffab91"/>'
                         f'<text x="{x + 21 * side:.0f}" y="{y:.0f}" text-anchor="{"start" if side > 0 else "end"}" class="n">{escape(label)}</text><text x="{x + 21 * side:.0f}" y="{y + 23:.0f}" text-anchor="{"start" if side > 0 else "end"}" class="m">'
                         f'{job.score} match{", new" if job_store.is_fresh(job) else ""}</text></g>')
        else:
            parts.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="6.5" fill="#c7a9ff"><title>{about}</title></circle>')
    parts.append(f'<path d="M{MIDDLE - 38} {FLOOR + 2}a38 38 0 0 1 76 0z" fill="#f7effa"/><text x="{MIDDLE}" y="{FLOOR - 8}" text-anchor="middle" class="y">You</text>')
    named = jobs[:NAMED]
    told = "; ".join(f"{job.title} at {job.company}, {job.score}" for job in named) or "no jobs yet"
    rows = "".join(f'<li><button type="button" data-job="{escape(job.id)}"><b>{job.score}</b><span>{escape(job.title)}<small>{escape(job.company)}</small></span></button></li>'
                   for job in named)
    page = (f'<div class="aa-radar"><svg viewBox="0 0 {WIDTH} {HEIGHT}" role="group" aria-label="Map of your matches. Nearest: {escape(told, quote=True)}">'
            f'{"".join(parts)}</svg></div><ul class="aa-near">{rows}</ul>')
    # Everything from outside was escaped above, because the component shows this text as it is.
    answer = _map(data={"html": page, "shown": hashlib.sha1(page.encode()).hexdigest()}, key="match_map", on_job_change=lambda: None)
    if answer.job in {job.id for job in named}:
        st.session_state["job_from_home"] = answer.job
        st.switch_page("jobs.py")
    return named, len(placed)
