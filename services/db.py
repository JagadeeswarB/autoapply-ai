"""The website's database: one SQLite file in the data folder."""
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, datetime

from sqlalchemy import (JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, create_engine, event,
                        func, select)
from sqlalchemy.orm import DeclarativeBase, Mapped, aliased, mapped_column, relationship, sessionmaker

from services import paths

# Application statuses, in the order an application normally moves.
DRAFT, APPROVED, APPLIED, INTERVIEW, OFFER, REJECTED, WITHDRAWN = (
    "Ready for review", "Approved", "Applied", "Interview", "Offer", "Rejected", "Withdrawn")
STATUSES = [DRAFT, APPROVED, APPLIED, INTERVIEW, OFFER, REJECTED, WITHDRAWN]

# How far the website goes by itself. The user chooses one in Settings.
MANUAL, SEMI, AUTO = "manual", "semi", "auto"

DEFAULT_SETTINGS = {
    "apply_mode": MANUAL,
    "daily_jobs": 3,
    "auto_min_score": 75,
    "agents_off": [],
    "ai_provider": "",
    "ai_models": {},
    "setup_done": False,
    "paused": False,
    "search_time": "07:00",
    "search_queries": ["Data Scientist", "Data Science Engineer", "Machine Learning Engineer",
                       "Senior Data Scientist"],
    "search_location": "Chennai, Tamil Nadu, India",
    "monthly_search_limit": 200,
    "daily_application_limit": 10,
    "auto_prepare_min_score": 60,
    "follow_up_days": 7,
    "private_address": "",
    "resume_design": "",
    "mail_address": "",
    "mail_server": "",
    "extension_token": "",
    "auto_track": True,
    "mail_alerts": True,
    "alerts_read": [],
    "auto_rounds": True,
    "roles_since": "",  # when the job titles last changed
    "demo": False,
    "voice_model": "",  # the speech model for the mock interview, once it is downloaded
}


class Base(DeclarativeBase):
    pass


class Source(Base):
    """A company career page, or the daily Google Jobs search."""
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # google, greenhouse, lever, ashby
    token: Mapped[str] = mapped_column(String(120), default="")
    name: Mapped[str] = mapped_column(String(200))
    mode: Mapped[str] = mapped_column(String(20), default="prepare")  # prepare or fill
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_checked: Mapped[datetime | None] = mapped_column(DateTime)
    last_result: Mapped[str] = mapped_column(Text, default="Not checked yet")


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(String(8), primary_key=True)
    number: Mapped[int | None] = mapped_column(Integer)  # shown to the user as a job ID, such as AA-0012
    title: Mapped[str] = mapped_column(String(400))
    company: Mapped[str] = mapped_column(String(300))
    location: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    posted: Mapped[str] = mapped_column(String(100), default="")
    salary: Mapped[str] = mapped_column(String(200), default="")
    employment_type: Mapped[str] = mapped_column(String(100), default="")
    dedupe_key: Mapped[str] = mapped_column(String(700), index=True)
    state: Mapped[str] = mapped_column(String(20), default="new")  # new, saved, hidden
    closed: Mapped[bool] = mapped_column(Boolean, default=False)
    score: Mapped[int | None] = mapped_column(Integer)
    score_reasons: Mapped[list] = mapped_column(JSON, default=list)
    spam_level: Mapped[str] = mapped_column(String(10), default="ok")  # ok, check, scam
    spam_reasons: Mapped[list] = mapped_column(JSON, default=list)
    spam_cleared: Mapped[bool] = mapped_column(Boolean, default=False)  # the user looked and trusts it
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    links: Mapped[list["JobLink"]] = relationship(back_populates="job", cascade="all, delete-orphan",
                                                  lazy="selectin", order_by="JobLink.id")

    @property
    def code(self):
        return f"AA-{self.number:04d}" if self.number else self.id

    @property
    def suspicious(self):
        return "" if self.spam_cleared or self.spam_level == "ok" else self.spam_level


class JobLink(Base):
    """One place where a job can be applied for. A job found on two sites has two links."""
    __tablename__ = "job_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id"))
    external_id: Mapped[str] = mapped_column(String(300), default="")
    label: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(Text)
    job: Mapped[Job] = relationship(back_populates="links")


class Resume(Base):
    __tablename__ = "resumes"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    file: Mapped[str] = mapped_column(String(400))
    origin: Mapped[str] = mapped_column(String(40), default="tailored")  # tailored, line restored, uploaded
    report: Mapped[dict] = mapped_column(JSON, default=dict)
    created: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), unique=True)
    resume_id: Mapped[int | None] = mapped_column(ForeignKey("resumes.id"))
    status: Mapped[str] = mapped_column(String(30), default=DRAFT)
    answers: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[str] = mapped_column(Text, default="")
    approved_fingerprint: Mapped[str] = mapped_column(String(64), default="")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    applied_on: Mapped[date | None] = mapped_column(Date)
    follow_up_on: Mapped[date | None] = mapped_column(Date)
    proof: Mapped[str] = mapped_column(Text, default="")
    # Set just before the website presses Submit: sending, unknown or sent. It is never pressed twice.
    submit_state: Mapped[str] = mapped_column(String(10), default="")
    hold: Mapped[bool] = mapped_column(Boolean, default=False)  # never send this one automatically
    approved_by: Mapped[str] = mapped_column(String(10), default="")  # you, or auto
    design: Mapped[str] = mapped_column(String(20), default="")  # a PDF design, or empty for the Word file
    contacted: Mapped[date | None] = mapped_column(Date)  # when the user last wrote to someone there
    form_opened: Mapped[datetime | None] = mapped_column(DateTime)  # the job's form was opened, and the result is not known yet
    created: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)
    job: Mapped[Job] = relationship(lazy="joined")
    resume: Mapped[Resume | None] = relationship(lazy="joined")
    events: Mapped[list["ApplicationEvent"]] = relationship(cascade="all, delete-orphan",
                                                            order_by="ApplicationEvent.id")


class ApplicationEvent(Base):
    __tablename__ = "application_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    text: Mapped[str] = mapped_column(Text)


class SavedAnswer(Base):
    """A question a job form asked that the Profile does not cover. It is asked once and then remembered."""
    __tablename__ = "saved_answers"
    key: Mapped[str] = mapped_column(String(300), primary_key=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text, default="")
    choices: Mapped[list] = mapped_column(JSON, default=list)
    updated: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)


class Learning(Base):
    """A skill the user chose to learn."""
    __tablename__ = "learning"
    skill: Mapped[str] = mapped_column(String(100), primary_key=True)
    state: Mapped[str] = mapped_column(String(20), default="learning")  # learning, learned
    plan: Mapped[list] = mapped_column(JSON, default=list)
    updated: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)


class InterviewPrep(Base):
    """Likely questions for one job, and the answers the user wrote for them."""
    __tablename__ = "interview_prep"
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), primary_key=True)
    questions: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[dict] = mapped_column(JSON, default=dict)
    updated: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)


class CompanyRounds(Base):
    """Search results about interviews at one company. They are looked up once and kept."""
    __tablename__ = "company_rounds"
    company: Mapped[str] = mapped_column(String(300), primary_key=True)
    pages: Mapped[list] = mapped_column(JSON, default=list)
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Reply(Base):
    """An email that looks like an employer's answer to an application. Only these emails are kept."""
    __tablename__ = "replies"
    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[str] = mapped_column(String(400), unique=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # received, interview, offer, rejected, other
    sender: Mapped[str] = mapped_column(String(300))
    subject: Mapped[str] = mapped_column(Text)
    snippet: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[datetime] = mapped_column(DateTime)
    state: Mapped[str] = mapped_column(String(10), default="new")  # new, accepted, ignored
    application: Mapped["Application"] = relationship(lazy="joined")


class MockInterview(Base):
    """One practice interview: its questions, and the answers with their feedback. Recordings are never kept."""
    __tablename__ = "mock_interviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="mixed")
    questions: Mapped[list] = mapped_column(JSON, default=list)
    turns: Mapped[list] = mapped_column(JSON, default=list)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Advice(Base):
    """A question to the career adviser and its answer."""
    __tablename__ = "advice"
    id: Mapped[int] = mapped_column(primary_key=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[dict] = mapped_column(JSON, default=dict)
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[str] = mapped_column(String(20), default="waiting", index=True)
    progress: Mapped[str] = mapped_column(Text, default="Waiting")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    started: Mapped[datetime | None] = mapped_column(DateTime)
    finished: Mapped[datetime | None] = mapped_column(DateTime)


class Setting(Base):
    __tablename__ = "settings"
    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict | list | str | int | None] = mapped_column(JSON)


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires: Mapped[datetime] = mapped_column(DateTime)


_engines = {}


def database_file():
    return paths.JOBS_DIR.parent / "autoapply.db"


# Columns added after the first version, as (table, column, definition).
NEW_COLUMNS = [
    ("jobs", "number", "INTEGER"), ("jobs", "spam_level", "VARCHAR(10) NOT NULL DEFAULT 'ok'"),
    ("jobs", "spam_reasons", "JSON NOT NULL DEFAULT '[]'"), ("jobs", "spam_cleared", "BOOLEAN NOT NULL DEFAULT 0"),
    ("applications", "submit_state", "VARCHAR(10) NOT NULL DEFAULT ''"),
    ("applications", "hold", "BOOLEAN NOT NULL DEFAULT 0"),
    ("applications", "approved_by", "VARCHAR(10) NOT NULL DEFAULT ''"),
    ("applications", "design", "VARCHAR(20) NOT NULL DEFAULT ''"), ("applications", "form_opened", "DATETIME"),
    ("applications", "contacted", "DATE"),
]


def _upgrade(file):
    """Bring a database from an earlier version up to date. A copy of the old one is kept beside it."""
    with closing(sqlite3.connect(file, timeout=60, isolation_level=None)) as live:
        def missing():
            return [(table, name, kind) for table, name, kind in NEW_COLUMNS
                    if name not in {row[1] for row in live.execute(f"PRAGMA table_info({table})")}]
        if missing():
            copy = file.with_name(f"before_upgrade_{datetime.now():%Y%m%d_%H%M%S}.db")
            with closing(sqlite3.connect(copy)) as target:
                live.backup(target)
        # The website and the worker may start together, so the check is repeated under the write lock.
        live.execute("BEGIN IMMEDIATE")
        for table, name, kind in missing():
            live.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
        last = live.execute("SELECT COALESCE(MAX(number), 0) FROM jobs").fetchone()[0]
        old = live.execute("SELECT id FROM jobs WHERE number IS NULL ORDER BY first_seen, id").fetchall()
        for number, (job_id,) in enumerate(old, last + 1):
            live.execute("UPDATE jobs SET number = ? WHERE id = ?", (number, job_id))
        live.execute("CREATE UNIQUE INDEX IF NOT EXISTS jobs_number ON jobs (number)")
        live.execute("COMMIT")


def next_number():
    """The next free job number, worked out by the database itself while it saves the job."""
    other = aliased(Job)
    return select(func.coalesce(func.max(other.number), 0) + 1).scalar_subquery()


def _maker():
    file = database_file()
    if file not in _engines:
        engine = create_engine(f"sqlite:///{file.as_posix()}", connect_args={"timeout": 20})

        @event.listens_for(engine, "connect")
        def _pragmas(connection, _record):
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(engine)
        _upgrade(file)
        _engines[file] = sessionmaker(engine, expire_on_commit=False)
    return _engines[file]


def close():
    """Release the database file. Used by tests."""
    maker = _engines.pop(database_file(), None)
    if maker:
        maker.kw["bind"].dispose()


@contextmanager
def session():
    """A session that saves on success and undoes everything on an error."""
    with _maker()() as current:
        try:
            yield current
            current.commit()
        except BaseException:
            current.rollback()
            raise


# ---------- settings and tasks ----------

def get_setting(name, default=None):
    with session() as s:
        row = s.get(Setting, name)
        return row.value if row else DEFAULT_SETTINGS.get(name, default)


def set_setting(name, value):
    with session() as s:
        s.merge(Setting(name=name, value=value))


def add_task(kind, **payload):
    """Queue work for the worker. The same work is never queued twice."""
    with session() as s:
        for task in s.scalars(select(Task).where(Task.kind == kind, Task.state.in_(["waiting", "running"]))):
            if {k: v for k, v in task.payload.items() if k != "done"} == payload:
                return task.id
        task = Task(kind=kind, payload=payload)
        s.add(task)
        s.flush()
        return task.id


def normalise(text):
    return " ".join(re.sub(r"[^a-z0-9+#]+", " ", (text or "").lower()).split())


ENDINGS = {"inc", "ltd", "limited", "llc", "llp", "pvt", "private", "corp", "corporation", "gmbh", "plc", "co", "company", "india"}


def company_words(company):
    """A company's name without endings such as Pvt Ltd."""
    words = normalise(company).split()
    while len(words) > 1 and words[-1] in ENDINGS:
        words.pop()
    return " ".join(words)


def dump(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)
