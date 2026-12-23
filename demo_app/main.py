"""Employee management application."""
import sqlite3
from pathlib import Path

from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr, Field

from database import connect
from security import (SESSION_SECONDS, admin_user, check_password, create_session, current_user,
                      end_session, hash_password)

app = FastAPI(title="Employee Management")
INDEX = Path(__file__).parent / "static" / "index.html"


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Employee(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    department: str = Field(min_length=1, max_length=100)
    position: str = Field(min_length=1, max_length=100)


@app.get("/")
def home():
    return FileResponse(INDEX)


@app.post("/api/register", status_code=201)
def register(data: Credentials):
    """Create an account. The first account becomes the administrator."""
    with connect() as db:
        first = db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
        role = "admin" if first else "staff"
        try:
            db.execute("INSERT INTO users (email, password, role) VALUES (?, ?, ?)",
                       (data.email.lower(), hash_password(data.password), role))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "This email is already registered")
    return {"email": data.email.lower(), "role": role}


@app.post("/api/login")
def login(data: Credentials, response: Response):
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE email = ?", (data.email.lower(),)).fetchone()
        if not user or not check_password(data.password, user["password"]):
            raise HTTPException(401, "Wrong email or password")
        token = create_session(db, user["id"])
    response.set_cookie("session", token, httponly=True, samesite="strict", max_age=SESSION_SECONDS)
    return {"email": user["email"], "role": user["role"]}


@app.post("/api/logout", status_code=204)
def logout(response: Response, session: str = Cookie(default="")):
    with connect() as db:
        end_session(db, session)
    response.delete_cookie("session")


@app.get("/api/me")
def me(user: dict = Depends(current_user)):
    return user


@app.get("/api/employees")
def list_employees(user: dict = Depends(current_user)):
    with connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM employees ORDER BY name")]


@app.get("/api/employees/{employee_id}")
def get_employee(employee_id: int, user: dict = Depends(current_user)):
    with connect() as db:
        row = db.execute("SELECT * FROM employees WHERE id = ?", (employee_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Employee not found")
    return dict(row)


@app.post("/api/employees", status_code=201)
def add_employee(data: Employee, admin: dict = Depends(admin_user)):
    with connect() as db:
        try:
            cursor = db.execute(
                "INSERT INTO employees (name, email, department, position) VALUES (?, ?, ?, ?)",
                (data.name, data.email.lower(), data.department, data.position))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Another employee has this email")
    return {**data.model_dump(), "id": cursor.lastrowid, "email": data.email.lower()}


@app.put("/api/employees/{employee_id}")
def update_employee(employee_id: int, data: Employee, admin: dict = Depends(admin_user)):
    with connect() as db:
        try:
            cursor = db.execute(
                "UPDATE employees SET name = ?, email = ?, department = ?, position = ? WHERE id = ?",
                (data.name, data.email.lower(), data.department, data.position, employee_id))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Another employee has this email")
    if cursor.rowcount == 0:
        raise HTTPException(404, "Employee not found")
    return {**data.model_dump(), "id": employee_id, "email": data.email.lower()}


@app.delete("/api/employees/{employee_id}", status_code=204)
def delete_employee(employee_id: int, admin: dict = Depends(admin_user)):
    with connect() as db:
        if db.execute("DELETE FROM employees WHERE id = ?", (employee_id,)).rowcount == 0:
            raise HTTPException(404, "Employee not found")


@app.get("/api/dashboard")
def dashboard(admin: dict = Depends(admin_user)):
    with connect() as db:
        departments = db.execute(
            "SELECT department, COUNT(*) AS total FROM employees GROUP BY department ORDER BY total DESC")
        by_department = {row["department"]: row["total"] for row in departments}
        accounts = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    return {"employees": sum(by_department.values()), "accounts": accounts, "by_department": by_department}
