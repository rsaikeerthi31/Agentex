"""The backend API. Interactive documentation is at /docs."""
import io
import re
import zipfile
from contextlib import asynccontextmanager
from typing import Annotated

import logfire
from fastapi import Depends, FastAPI, HTTPException, Response

from app import auth, db, runner, sandbox
from app.config import settings
from app.schemas import Decision, NewAccount, NewProject, SignInDetails

logfire.configure(service_name="ai-software-team", token=settings.logfire_token or None,
                  send_to_logfire="if-token-present", console=False)
if settings.provider == "groq":
    logfire.instrument_openai()
elif settings.provider == "claude":
    logfire.instrument_anthropic()


@asynccontextmanager
async def lifespan(_):
    db.create_tables()
    db.fail_unfinished()
    runner.setup()
    yield


app = FastAPI(title="AGENTEX", lifespan=lifespan)
logfire.instrument_fastapi(app, excluded_urls="/health")


User = Annotated[db.User, Depends(auth.current_user)]


def my_project(project_id: str, user: User) -> db.Project:
    project = db.get_project(project_id)
    if not project or project.owner != user.id:
        raise HTTPException(404, "Project not found")
    return project


Mine = Annotated[db.Project, Depends(my_project)]


@app.get("/health")
def health():
    return {"demo_mode": settings.demo_mode, "model": settings.model, "problem": sandbox.problem(),
            "first_run": not db.has_users()}


@app.post("/sign-up", status_code=201)
def sign_up(new: NewAccount):
    return auth.sign_up(new.name, new.email, new.password)


@app.post("/sign-in")
def sign_in(details: SignInDetails):
    return auth.sign_in(details.email, details.password)


@app.post("/sign-out", status_code=204)
def sign_out(token_hash: Annotated[str, Depends(auth.token)]):
    db.end_session(token_hash)


@app.get("/me")
def me(user: User):
    return {"name": user.name, "email": user.email}


@app.get("/projects")
def list_projects(user: User):
    return [{"id": p.id, "name": p.name, "status": p.status, "step": p.step, "created_at": p.created_at,
             "files": len(p.state.get("files") or {}),
             "tests_passed": (p.state.get("test_result") or {}).get("passed")} for p in db.list_projects(user.id)]


@app.post("/projects", status_code=201)
def create_project(new: NewProject, user: User):
    if reason := sandbox.cannot_start():  # find out now, not after paying for generated code
        raise HTTPException(503, reason)
    project = db.add_project(new.requirement, user.id)
    runner.start(project.id)
    return {"id": project.id}


@app.get("/projects/{project_id}")
def get_project(project: Mine):
    p = project
    events = [{"agent": e.agent, "message": e.message, "time": e.created_at} for e in db.list_events(p.id)]
    return {"id": p.id, "name": p.name, "requirement": p.requirement, "status": p.status, "step": p.step,
            "error": p.error, "state": p.state, "events": events}


@app.post("/projects/{project_id}/decision", status_code=202)
def decide(project: Mine, decision: Decision):
    project_id = project.id
    if not decision.approved and not decision.feedback.strip():
        raise HTTPException(422, "Please describe the changes you want")
    if not db.claim(project_id, "waiting"):
        raise HTTPException(409, "This project is not waiting for a decision")
    what = "plan" if project.step == "approve_plan" else "release"
    db.add_event(project_id, "You", f"Approved the {what}." if decision.approved
                 else f"Asked for changes: {decision.feedback}")
    runner.start(project_id, decision.model_dump())
    return {"status": "running"}


@app.post("/projects/{project_id}/retry", status_code=202)
def retry(project: Mine):
    project_id = project.id
    if not db.claim(project_id, "failed"):
        raise HTTPException(409, "Only a failed project can be retried")
    runner.start(project_id)
    return {"status": "running"}


@app.get("/projects/{project_id}/download")
def download(project: Mine):
    files = project.state.get("files")
    if not files:
        raise HTTPException(409, "There is no code to download yet")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for path, content in files.items():
            z.writestr(path, content)
    name = re.sub(r"[^a-z0-9]+", "-", project.name.lower()).strip("-") or "project"
    return Response(archive.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}.zip"'})
