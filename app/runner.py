"""Runs projects in the background. Progress is saved after every step, so runs can resume."""
import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import logfire
from langgraph.types import Command

from app import db
from app.config import settings
from app.graph import build

log = logging.getLogger(__name__)
pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="project")
team = None


def setup() -> None:
    """Connect the team to its saved progress. Called once when the API starts."""
    global team
    if settings.is_postgres:
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool
        saver = PostgresSaver(ConnectionPool(settings.db_url, open=True, kwargs={
            "autocommit": True, "row_factory": dict_row, "prepare_threshold": 0}))
    else:
        from langgraph.checkpoint.sqlite import SqliteSaver
        saver = SqliteSaver(sqlite3.connect(settings.data_dir / "checkpoints.db", check_same_thread=False))
    saver.setup()
    team = build(saver)


def start(project_id: str, decision: dict | None = None) -> None:
    """Start, resume after a human decision, or retry a failed project."""
    pool.submit(_run, project_id, decision)


def _run(project_id: str, decision: dict | None) -> None:
    config = {"configurable": {"thread_id": project_id}, "recursion_limit": 200}
    try:
        with logfire.span("Project {project_id}", project_id=project_id):
            if decision:
                todo = Command(resume=decision)
            elif team.get_state(config).values:
                todo = None  # continue from the last saved step
            else:
                project = db.get_project(project_id)
                todo = {"project_id": project_id, "requirement": project.requirement}
            for state in team.stream(todo, config, stream_mode="values"):
                state = {k: v for k, v in state.items() if not k.startswith("__")}
                if state:
                    db.update_project(project_id, state=state)
            waiting = bool(team.get_state(config).next)
        db.update_project(project_id, status="waiting" if waiting else "completed")
    except Exception as error:
        log.exception("Project %s failed", project_id)
        db.update_project(project_id, status="failed", error=f"{type(error).__name__}: {error}"[:2000])
