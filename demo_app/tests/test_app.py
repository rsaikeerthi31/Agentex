import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))
from main import app  # noqa: E402

ADMIN = {"email": "admin@example.com", "password": "correct-horse"}
STAFF = {"email": "staff@example.com", "password": "battery-staple"}
ASHA = {"name": "Asha", "email": "asha@example.com", "department": "Sales", "position": "Manager"}
BEN = {"name": "Ben", "email": "ben@example.com", "department": "IT", "position": "Engineer"}


@pytest.fixture(autouse=True)
def temporary_database(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))


def sign_in(account):
    client = TestClient(app)
    client.post("/api/register", json=account)
    assert client.post("/api/login", json=account).status_code == 200
    return client


@pytest.fixture
def admin():
    return sign_in(ADMIN)


def test_home_page_loads():
    assert "Employee Management" in TestClient(app).get("/").text


def test_sign_in_is_required():
    assert TestClient(app).get("/api/employees").status_code == 401


def test_wrong_password_is_rejected(admin):
    assert admin.post("/api/login", json={**ADMIN, "password": "wrong-password"}).status_code == 401


def test_duplicate_account_is_rejected(admin):
    assert admin.post("/api/register", json=ADMIN).status_code == 409


def test_sign_out_ends_the_session(admin):
    admin.post("/api/logout")
    assert admin.get("/api/me").status_code == 401


def test_add_view_update_and_delete_employee(admin):
    employee_id = admin.post("/api/employees", json=ASHA).json()["id"]
    url = f"/api/employees/{employee_id}"
    assert admin.get(url).json()["name"] == "Asha"
    assert admin.put(url, json={**ASHA, "position": "Director"}).status_code == 200
    assert admin.get(url).json()["position"] == "Director"
    assert admin.delete(url).status_code == 204
    assert admin.get(url).status_code == 404


def test_update_to_an_email_already_in_use_is_rejected(admin):
    admin.post("/api/employees", json=ASHA)
    ben = admin.post("/api/employees", json=BEN).json()["id"]
    assert admin.put(f"/api/employees/{ben}", json={**BEN, "email": ASHA["email"]}).status_code == 409


def test_staff_can_view_but_not_change(admin):
    staff = sign_in(STAFF)
    assert staff.get("/api/employees").status_code == 200
    assert staff.post("/api/employees", json=ASHA).status_code == 403
    assert staff.get("/api/dashboard").status_code == 403


def test_dashboard_counts_departments(admin):
    admin.post("/api/employees", json=ASHA)
    admin.post("/api/employees", json=BEN)
    data = admin.get("/api/dashboard").json()
    assert data["employees"] == 2
    assert data["by_department"] == {"Sales": 1, "IT": 1}
