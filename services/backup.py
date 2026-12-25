"""A daily copy of the database and resumes in a second folder, next to the project's code."""
import shutil
import sqlite3
from contextlib import closing
from datetime import date

from services import db, paths

KEEP_DAYS = 14


def folder():
    return paths.JOBS_DIR.parent.parent.parent / "AutoApply_backups"


def run():
    target = folder() / date.today().isoformat()
    target.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db.database_file())) as live, closing(sqlite3.connect(target / "autoapply.db")) as copy:
        live.backup(copy)
    # Resume files never change after they are made, so one shared copy of each is enough.
    for source, name in ((paths.OUTPUT_DIR, "generated_resumes"), (paths.RESUME_DIR, "master_resume")):
        store = folder() / name
        store.mkdir(exist_ok=True)
        for file in source.iterdir():
            copy_to = store / file.name
            if file.is_file() and (not copy_to.exists() or copy_to.stat().st_size != file.stat().st_size
                                   or file.stat().st_mtime > copy_to.stat().st_mtime + 2):
                shutil.copy2(file, copy_to)
    dated = sorted(path for path in folder().iterdir() if path.is_dir() and path.name[:2] == "20")
    for old in dated[:-KEEP_DAYS]:
        shutil.rmtree(old)
    return f"Backup saved in {target.name}"
