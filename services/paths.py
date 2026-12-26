"""Project folders and safe file names."""
import os
import re
from pathlib import Path

CODE = Path(__file__).resolve().parent.parent
ROOT = Path(os.getenv("AUTOAPPLY_HOME") or CODE)
RESUME_DIR = ROOT / "data" / "default_resume"
JOBS_DIR = ROOT / "data" / "jobs"
OUTPUT_DIR = ROOT / "generated_resumes"

for folder in (RESUME_DIR, JOBS_DIR, OUTPUT_DIR):
    folder.mkdir(parents=True, exist_ok=True)


def get_master_file():
    for suffix in (".docx", ".pdf"):
        for path in RESUME_DIR.iterdir():
            if path.name.lower() == f"master_resume{suffix}":
                return path
    return None


def safe_name(value):
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip()).strip("_")[:60] or "resume"
