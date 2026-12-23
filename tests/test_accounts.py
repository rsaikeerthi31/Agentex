import sqlite3
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app import auth, db
from app.api import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def account():
    return {"name": "Asha", "email": f"{uuid.uuid4().hex}@Example.com", "password": "correct-horse"}


def use(client, response):
    client.headers["Authorization"] = "Bearer " + response.json()["token"]


def test_sign_up_sign_out_and_sign_in(client):
    person = account()
    use(client, client.post("/sign-up", json=person))
    assert client.get("/me").json()["name"] == "Asha"
    assert client.post("/sign-up", json=person).status_code == 409

    client.post("/sign-out")
    assert client.get("/me").status_code == 401  # the old token no longer works
    use(client, client.post("/sign-in", json=person))
    assert client.get("/me").status_code == 200


def test_passwords_and_tokens_are_not_stored(client):
    person = account()
    token = client.post("/sign-up", json=person).json()["token"]
    dump = "\n".join(sqlite3.connect(db.engine.url.database).iterdump())
    assert person["email"].lower() in dump
    assert person["password"] not in dump and token not in dump


def test_repeated_wrong_passwords_are_slowed_down(client):
    person = account()
    client.post("/sign-up", json=person)
    wrong = {**person, "password": "wrong"}
    codes = [client.post("/sign-in", json=wrong).status_code for _ in range(auth.MAX_FAILURES + 1)]
    assert codes == [401] * auth.MAX_FAILURES + [429]
    assert client.post("/sign-in", json=person).status_code == 429


@pytest.mark.parametrize("change", [{"password": "short"}, {"email": "nope"}, {"name": "  "}])
def test_bad_details_are_rejected(client, change):
    assert client.post("/sign-up", json={**account(), **change}).status_code == 422


def test_projects_are_private(client):
    use(client, client.post("/sign-up", json=account()))
    project = db.add_project("Something to build", owner=db.session_user(
        auth._token_hash(client.headers["Authorization"][7:]), 0).id)
    assert client.get(f"/projects/{project.id}").status_code == 200

    use(client, client.post("/sign-up", json=account()))  # someone else
    assert client.get("/projects").json() == []
    for method, path in [("GET", ""), ("GET", "/download"), ("POST", "/retry")]:
        assert client.request(method, f"/projects/{project.id}{path}").status_code == 404
    assert client.post(f"/projects/{project.id}/decision", json={"approved": True}).status_code == 404

    del client.headers["Authorization"]
    assert client.get("/projects").status_code == 401
    assert client.post("/projects", json={"requirement": "Build something"}).status_code == 401


def test_old_projects_go_to_the_first_account(tmp_path, monkeypatch):
    """A database from before accounts existed is upgraded without losing anything."""
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as old:
        old.execute("CREATE TABLE projects (id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL, requirement TEXT NOT NULL,"
                    " status VARCHAR NOT NULL, step VARCHAR NOT NULL, error TEXT NOT NULL, state JSON NOT NULL,"
                    " created_at VARCHAR NOT NULL)")
        old.execute("INSERT INTO projects VALUES ('1', 'Old', 'r', 'completed', 'analyse', '', '{}', '2026')")
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "Session", db.sessionmaker(engine, expire_on_commit=False))
    db.create_tables()
    db.create_tables()  # safe to repeat
    first, second = db.add_user("A", "a@example.com", "x"), db.add_user("B", "b@example.com", "x")
    assert [p.name for p in db.list_projects(first.id)] == ["Old"]
    assert db.list_projects(second.id) == []
    engine.dispose()
