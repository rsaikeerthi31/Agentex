"""Accounts, projects and their activity log, in PostgreSQL or SQLite."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, ForeignKey, Text, create_engine, delete, func, inspect, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.config import settings

url = settings.db_url
if settings.is_postgres:
    url = "postgresql+psycopg://" + url.split("://", 1)[1]
engine = create_engine(url, pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: uuid.uuid4().hex)
    name: Mapped[str]
    email: Mapped[str] = mapped_column(unique=True)
    password: Mapped[str]  # a salted hash, never the password itself


class SignIn(Base):
    __tablename__ = "sign_ins"
    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[float]


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: uuid.uuid4().hex)
    owner: Mapped[str] = mapped_column(default="")  # a user id
    name: Mapped[str]
    requirement: Mapped[str] = mapped_column(Text)
    # running, waiting, completed or failed
    status: Mapped[str] = mapped_column(default="running")
    step: Mapped[str] = mapped_column(default="analyse")  # the current step in graph.py
    error: Mapped[str] = mapped_column(Text, default="")
    state: Mapped[dict] = mapped_column(JSON, default=dict)  # the team's shared state, for display
    created_at: Mapped[str] = mapped_column(default=now)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    agent: Mapped[str]
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(default=now)


def create_tables():
    Base.metadata.create_all(engine)
    # Databases made before accounts existed have no owner column yet.
    if "owner" not in {column["name"] for column in inspect(engine).get_columns("projects")}:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE projects ADD COLUMN owner VARCHAR NOT NULL DEFAULT ''"))


def has_users() -> bool:
    with Session() as s:
        return s.scalar(select(func.count()).select_from(User)) > 0


def add_user(name: str, email: str, password: str) -> User | None:
    """Create an account, or return None if the email is taken."""
    try:
        with Session.begin() as s:
            first = s.scalar(select(func.count()).select_from(User)) == 0
            user = User(name=name, email=email, password=password)
            s.add(user)
            s.flush()
            if first:  # projects made before accounts existed go to the first person
                s.execute(update(Project).where(Project.owner == "").values(owner=user.id))
        return user
    except IntegrityError:
        return None


def find_user(email: str) -> User | None:
    with Session() as s:
        return s.scalar(select(User).where(User.email == email))


def add_session(token_hash: str, user_id: str, expires_at: float) -> None:
    with Session.begin() as s:
        s.add(SignIn(token_hash=token_hash, user_id=user_id, expires_at=expires_at))


def session_user(token_hash: str, time: float) -> User | None:
    with Session() as s:
        return s.scalar(select(User).join(SignIn, SignIn.user_id == User.id).where(
            SignIn.token_hash == token_hash, SignIn.expires_at > time))


def end_session(token_hash: str) -> None:
    with Session.begin() as s:
        s.execute(delete(SignIn).where(SignIn.token_hash == token_hash))


def add_project(requirement: str, owner: str = "") -> Project:
    with Session.begin() as s:
        project = Project(name=requirement.strip().splitlines()[0][:60], requirement=requirement,
                          owner=owner)
        s.add(project)
    return project


def get_project(project_id: str) -> Project | None:
    with Session() as s:
        return s.get(Project, project_id)


def list_projects(owner: str) -> list[Project]:
    with Session() as s:
        return list(s.scalars(select(Project).where(Project.owner == owner).order_by(Project.created_at.desc())))


def update_project(project_id: str, **values) -> None:
    with Session.begin() as s:
        s.execute(update(Project).where(Project.id == project_id).values(**values))


def claim(project_id: str, from_status: str) -> bool:
    """Move a project to 'running'. Returns False if someone else got there first."""
    with Session.begin() as s:
        result = s.execute(update(Project).values(status="running", error="").where(
            Project.id == project_id, Project.status == from_status))
        return result.rowcount == 1


def fail_unfinished() -> None:
    """After a restart nothing is really running, so let the user press Retry."""
    with Session.begin() as s:
        s.execute(update(Project).where(Project.status == "running").values(
            status="failed", error="The server restarted during this step. Press Retry to continue."))


def add_event(project_id: str, agent: str, message: str) -> None:
    with Session.begin() as s:
        s.add(Event(project_id=project_id, agent=agent, message=message))


def list_events(project_id: str) -> list[Event]:
    with Session() as s:
        return list(s.scalars(select(Event).where(Event.project_id == project_id).order_by(Event.id)))
