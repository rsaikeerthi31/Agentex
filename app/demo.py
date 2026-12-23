"""Scripted answers used when there is no API key.

The workflow, tests, bug and fix are all real. Only the agents' words and code are prepared in
advance, so demo mode always builds the same employee management app (see the demo_app folder).
"""
import time

from app.config import ROOT, settings
from app.schemas import (Architecture, CodeChange, CodeFile, Docs, PlannedFile, Requirements, Review,
                         ReviewIssue, Task, TaskPlan)

# The first draft of update_employee forgets that the new email may already be in use.
GOOD_UPDATE = '''        try:
            cursor = db.execute(
                "UPDATE employees SET name = ?, email = ?, department = ?, position = ? WHERE id = ?",
                (data.name, data.email.lower(), data.department, data.position, employee_id))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Another employee has this email")
'''
BUGGY_UPDATE = '''        cursor = db.execute(
            "UPDATE employees SET name = ?, email = ?, department = ?, position = ? WHERE id = ?",
            (data.name, data.email.lower(), data.department, data.position, employee_id))
'''

TASKS = [
    ("Set up the project and database", "Tables for users, sessions and employees.",
     ["requirements.txt", "database.py"]),
    ("Add user authentication", "Hashed passwords, login sessions and an administrator role.",
     ["security.py"]),
    ("Build the employee API and dashboard", "Register, view, update and delete employees, plus totals.",
     ["main.py"]),
    ("Create the web interface", "One responsive page for sign-in, employees and the dashboard.",
     ["static/index.html"]),
]

README = """# Employee Management

Manage employee records with secure sign-in and an admin dashboard.

## Run it

```
pip install -r requirements.txt
uvicorn main:app
```

Open http://localhost:8000 and create an account. **The first account is the administrator**,
so create yours before sharing the address.

## Test it

```
pytest
```

## Settings

`DATABASE_PATH`: where data is stored (default `employees.db`).
"""

TECHNICAL = """# Technical documentation

- `main.py`: routes and validation
- `security.py`: scrypt password hashes; session tokens are stored hashed and expire after 8 hours
- `database.py`: SQLite tables
- `static/index.html`: the interface

Administrators can change employees and see the dashboard. Staff can only view employees.

Interactive API documentation is served at `/docs`.
"""

REPORT = """# Final report

All requested features are built and have automated tests. Testing found one bug (a crash when
reusing an email address), which was fixed.

**Before going public:** serve the app over HTTPS with secure cookies, and limit sign-in attempts.
"""


def _change(summary, *paths) -> CodeChange:
    files = [CodeFile(path=p, content=(ROOT / "demo_app" / p).read_text(encoding="utf-8")) for p in paths]
    return CodeChange(summary=summary, files=files, delete=[])


def _develop(prompt) -> CodeChange:
    request = prompt.rsplit("<your_task_now>", 1)[-1]
    for title, _, paths in TASKS:
        if title in request:
            change = _change(f"Finished: {title.lower()}.", *paths)
            for file in change.files:
                if file.path == "main.py":
                    file.content = file.content.replace(GOOD_UPDATE, BUGGY_UPDATE)
            return change
    return CodeChange(summary="Demo mode: feedback noted, but scripted agents cannot change the code. "
                      "Add an API key to have it acted on.", files=[], delete=[])


def answer(agent: str, prompt: str):
    time.sleep(settings.demo_delay)
    match agent:
        case "Business Analyst":
            return Requirements(
                project_name="Employee Management",
                summary="A web application where administrators manage employee records securely.",
                features=["User registration, sign-in and sign-out", "Register new employees",
                          "View employee details", "Update and delete employees",
                          "Admin dashboard with totals by department"],
                acceptance_criteria=["Visitors must sign in before seeing any employee",
                                     "Only administrators can add, change or delete employees",
                                     "Two employees cannot share an email address",
                                     "The dashboard shows the number of employees per department"],
                assumptions=["The first account created is the administrator",
                             "Other accounts can view employees but not change them"])
        case "Project Manager":
            return TaskPlan(tasks=[Task(title=t, description=d) for t, d, _ in TASKS])
        case "Architect":
            return Architecture(
                overview="A FastAPI application with a small SQLite database and a single web page. "
                "Permissions are always checked on the server.",
                tech_stack=["Python 3.12", "FastAPI", "SQLite", "HTML, CSS and JavaScript", "pytest"],
                files=[PlannedFile(path="main.py", purpose="API routes and validation"),
                       PlannedFile(path="security.py", purpose="Passwords, sessions and permissions"),
                       PlannedFile(path="database.py", purpose="Tables and connections"),
                       PlannedFile(path="static/index.html", purpose="The web interface"),
                       PlannedFile(path="tests/test_app.py", purpose="Automated tests")],
                data_model=["users: email, password hash, role", "sessions: token hash, user, expiry",
                            "employees: name, email, department, position"],
                endpoints=["POST /api/register, /api/login, /api/logout", "GET, POST /api/employees",
                           "GET, PUT, DELETE /api/employees/{id}", "GET /api/dashboard"])
        case "Developer":
            return _develop(prompt)
        case "Code Reviewer":
            return Review(summary="The code is clear and permissions are checked on the server.", issues=[
                ReviewIssue(severity="low", file="security.py", problem="Sign-in attempts are not limited.",
                            suggestion="Add rate limiting before putting this on the public internet.")])
        case "QA Engineer":
            return _change("Wrote 9 tests covering every acceptance criterion.", "tests/test_app.py")
        case "Debugger":
            return _change("Changing an employee's email to one already in use crashed the app. "
                           "It now returns a clear “already in use” error.", "main.py")
        case "Technical Writer":
            return Docs(readme=README, technical=TECHNICAL, report=REPORT)
    raise ValueError(f"No demo answer for {agent}")
