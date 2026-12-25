"""The website's database: one SQLite file in the data folder."""
import json
import re
from contextlib import contextmanager
from datetime import date, datetime

from sqlalchemy import (JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, create_engine, event,
                        select)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from services import paths

# Application statuses, in the order an application normally moves.
DRAFT, APPROVED, APPLIED, INTERVIEW, OFFER, REJECTED, WITHDRAWN = (
    "Ready for review", "Approved", "Applied", "Interview", "Offer", "Rejected", "Withdrawn")
STATUSES = [DRAFT, APPROVED, APPLIED, INTERVIEW, OFFER, REJECTED, WITHDRAWN]

DEFAULT_SETTINGS = {
    "paused": False,
    "search_time": "07:00",
    "search_queries": ["Data Scientist", "Data Science Engineer", "Machine Learning Engineer",
                       "Senior Data Scientist"],
    "search_location": "Chennai, Tamil Nadu, India",
    "monthly_search_limit": 200,
    "daily_application_limit": 10,
    "auto_prepare": 2,
    "auto_prepare_min_score": 60,
    "follow_up_days": 7,
    "private_address": "",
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
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    links: Mapped[list["JobLink"]] = relationship(back_populates="job", cascade="all, delete-orphan",
                                                  lazy="selectin", order_by="JobLink.id")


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


def _maker():
    file = database_file()
    if file not in _engines:
        engine = create_engine(f"sqlite:///{file.as_posix()}", connect_args={"timeout": 20})

        @event.listens_for(engine, "connect")
        def _pragmas(connection, _record):
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(engine)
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


def dump(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)
