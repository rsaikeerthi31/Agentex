import io
import time
import uuid
import zipfile

import pytest
from fastapi.testclient import TestClient

from app import db, graph, memory, sandbox, workspace
from app.api import app
from app.config import settings
from app.schemas import CodeChange, CodeFile


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(memory, "recall", lambda query: [])  # avoids downloading the embedding model
    monkeypatch.setattr(memory, "remember", lambda *args: None)
    with TestClient(app) as c:
        sign_up(c)
        yield c


def sign_up(client):
    """Make a new account and use it for every following request."""
    account = {"name": "Asha", "email": f"{uuid.uuid4().hex}@example.com", "password": "correct-horse"}
    client.headers["Authorization"] = "Bearer " + client.post("/sign-up", json=account).json()["token"]
    return account


def wait(client, project_id):
    for _ in range(600):
        project = client.get(f"/projects/{project_id}").json()
        if project["status"] != "running":
            return project
        time.sleep(0.1)
    raise AssertionError("The project did not finish in time")


def create(client):
    response = client.post("/projects", json={"requirement": "Build an employee management app"})
    assert response.status_code == 201
    return response.json()["id"]


def decide(client, project_id, approved=True, feedback=""):
    return client.post(f"/projects/{project_id}/decision", json={"approved": approved, "feedback": feedback})


def test_full_project_from_request_to_approved_application(client):
    project_id = create(client)
    project = wait(client, project_id)
    assert (project["status"], project["step"]) == ("waiting", "approve_plan")
    assert not project["state"].get("files")  # nothing is built before approval

    assert decide(client, project_id).status_code == 202
    project = wait(client, project_id)
    assert (project["status"], project["step"]) == ("waiting", "approve_release"), project["error"]
    messages = [e["message"] for e in project["events"]]
    assert any(m.startswith("Tests failed: 1 failed, 8 passed") for m in messages)  # the real bug is caught
    assert any(m.startswith("Tests passed: 9 passed") for m in messages)  # and really fixed
    assert project["state"]["fix_rounds"] == 1

    archive = zipfile.ZipFile(io.BytesIO(client.get(f"/projects/{project_id}/download").content))
    assert {"main.py", "README.md", "tests/test_app.py"} <= set(archive.namelist())

    decide(client, project_id)
    assert wait(client, project_id)["status"] == "completed"
    assert decide(client, project_id).status_code == 409


def test_rejecting_the_plan_sends_it_back_to_the_analyst(client):
    project_id = create(client)
    wait(client, project_id)
    assert decide(client, project_id, approved=False).status_code == 422  # must say what to change
    decide(client, project_id, approved=False, feedback="Add departments")
    project = wait(client, project_id)
    assert project["step"] == "approve_plan"
    assert project["state"]["feedback"] == "Add departments"


def test_failed_project_can_be_retried_from_the_last_step(client, monkeypatch):
    project_id = create(client)
    wait(client, project_id)
    with monkeypatch.context() as broken:
        def fail(state):
            raise RuntimeError("Claude is unavailable")
        broken.setattr(graph.agents, "review", fail)
        decide(client, project_id)
        project = wait(client, project_id)
    assert project["status"] == "failed" and "Claude is unavailable" in project["error"]

    assert client.post(f"/projects/{project_id}/retry").status_code == 202
    project = wait(client, project_id)
    assert project["step"] == "approve_release"
    assert sum(e["message"].startswith("Task 1 of") for e in project["events"]) == 1  # work was not repeated


def test_team_stops_fixing_after_the_limit():
    failing = {"test_result": {"passed": False}, "fix_rounds": settings.max_fix_rounds}
    assert graph.after_tests(failing) == "document"
    assert graph.after_tests({**failing, "fix_rounds": 0}) == "debug"


def test_changes_add_replace_and_delete_files():
    change = CodeChange(summary="", files=[CodeFile(path="./a.py", content="new")], delete=["b.py"])
    assert graph.apply_change({"a.py": "old", "b.py": "", "c.py": "same"}, change) == {"a.py": "new", "c.py": "same"}


@pytest.mark.parametrize("path", ["../x", "a/../../x", "/etc/passwd", "C:\\x", "..\\x", ""])
def test_agents_cannot_write_outside_the_project(path):
    with pytest.raises(ValueError):
        workspace.clean_path(path)


def test_generated_code_is_never_run_without_docker(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "anthropic_api_key", "test")
    monkeypatch.setattr(settings, "sandbox", "docker")
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: None)
    with pytest.raises(RuntimeError, match="Docker is not installed"):
        sandbox.run_tests(tmp_path)


def test_stuck_docker_is_reported_before_a_project_starts(client, monkeypatch):
    def stuck(command, **kwargs):
        if command[1] == "run":
            raise sandbox.subprocess.TimeoutExpired(command, 20)
        return sandbox.subprocess.CompletedProcess(command, 0, "", "")
    monkeypatch.setattr(settings, "anthropic_api_key", "test")
    monkeypatch.setattr(settings, "sandbox", "docker")
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: name)
    monkeypatch.setattr(sandbox.subprocess, "run", stuck)
    response = client.post("/projects", json={"requirement": "Build a to-do list"})
    assert response.status_code == 503 and "cannot start containers" in response.json()["detail"]


def test_unknown_project(client):
    assert client.get("/projects/nope").status_code == 404


def test_only_one_decision_wins(client):
    project = db.add_project("Something to build")
    db.update_project(project.id, status="waiting")
    assert db.claim(project.id, "waiting") is True
    assert db.claim(project.id, "waiting") is False
