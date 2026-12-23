"""The AI team. Each agent is a role (its job description) plus one small function."""
import json

from app.llm import ask
from app.schemas import Architecture, CodeChange, Docs, Requirements, Review, TaskPlan

STACK = """The product must run on Python 3.12 and use only these libraries: fastapi, uvicorn,
sqlalchemy, pydantic (with email), jinja2, python-multipart, itsdangerous, bcrypt, pyjwt, httpx, pytest.
Use SQLite for storage and server-rendered or plain HTML/CSS/JavaScript for the user interface.
Do not load anything from a CDN: there is no internet access when tests run.
The app must start with `uvicorn main:app`, with main.py in the project root,
and the project must include a requirements.txt."""

CODE_RULES = """Write complete, working, readable code: no placeholders or TODOs.
Return full file contents, and only the files you add or change.
Validate input, hash passwords, check permissions on the server and never hard-code secrets."""

ROLES = {
    "Business Analyst": "You are a business analyst. Turn a request into clear, testable requirements. "
    "Keep to what was asked, and list any assumption you make.",
    "Project Manager": "You are a project manager. Split the work into 2 to 6 ordered development tasks. "
    "Each must build on the previous ones. Leave out testing and documentation: others do those.",
    "Architect": f"You are a software architect. Design the simplest architecture that meets the requirements.\n{STACK}",
    "Developer": f"You are a senior software developer.\n{STACK}\n{CODE_RULES}",
    "Code Reviewer": "You are a careful code reviewer. Report real bugs, security problems and unmet "
    "requirements. Use 'high' only for things that must be fixed before release. "
    "Do not report style preferences. An empty list of issues is a good answer when the code is sound.",
    "QA Engineer": f"You are a QA engineer. Write pytest tests in tests/ that check the acceptance criteria "
    f"through the app's public interface, using fastapi.testclient. Tests must be independent, use a temporary "
    f"database and need no network. Only change files in tests/ and conftest.py.\n{STACK}",
    "Debugger": f"You are a debugging expert. Find the root cause of the test failures and fix it. "
    f"Fix the application when it is wrong. Change a test only if it contradicts the requirements, and say so "
    f"in your summary. Never delete, skip or weaken a test to make it pass.\n{STACK}\n{CODE_RULES}",
    "Technical Writer": "You are a technical writer. Write clear, accurate documentation based only on the "
    "code and results you are given. Report failing tests or open issues honestly.",
}


def _prompt(**sections) -> str:
    """Lay out the shared context as labelled sections, skipping empty ones."""
    parts = []
    for name, value in sections.items():
        if value:
            text = value if isinstance(value, str) else json.dumps(value, indent=2)
            parts.append(f"<{name}>\n{text}\n</{name}>")
    return "\n\n".join(parts)


def _code(files: dict[str, str]) -> str:
    return "\n\n".join(f"=== {path} ===\n{content}" for path, content in sorted(files.items()))


def _ask(agent, prompt, answer_type):
    return ask(agent, ROLES[agent], prompt, answer_type)


def analyse(state) -> Requirements:
    return _ask("Business Analyst", _prompt(
        request=state["requirement"], previous_version=state.get("spec"),
        human_feedback=state.get("feedback"), similar_past_projects=state.get("memories"),
    ), Requirements)


def plan(state) -> TaskPlan:
    return _ask("Project Manager", _prompt(
        requirements=state["spec"], human_feedback=state.get("feedback")), TaskPlan)


def design(state) -> Architecture:
    return _ask("Architect", _prompt(
        requirements=state["spec"], tasks=state["tasks"],
        human_feedback=state.get("feedback"), lessons_from_past_projects=state.get("memories"),
    ), Architecture)


def develop(state, task) -> CodeChange:
    return _ask("Developer", _prompt(
        requirements=state["spec"], architecture=state["architecture"], all_tasks=state["tasks"],
        code_so_far=_code(state["files"]), your_task_now=task), CodeChange)


def revise(state) -> CodeChange:
    return _ask("Developer", _prompt(
        requirements=state["spec"], architecture=state["architecture"], code=_code(state["files"]),
        human_feedback=state.get("feedback"), review_issues_to_fix=state["review"].get("issues"),
        your_task_now="Address the feedback and review issues above. Keep everything else working.",
    ), CodeChange)


def review(state) -> Review:
    return _ask("Code Reviewer", _prompt(
        requirements=state["spec"], architecture=state["architecture"],
        human_feedback=state.get("feedback"), code=_code(state["files"])), Review)


def write_tests(state) -> CodeChange:
    return _ask("QA Engineer", _prompt(
        requirements=state["spec"], human_feedback=state.get("feedback"),
        code=_code(state["files"])), CodeChange)


def debug(state) -> CodeChange:
    return _ask("Debugger", _prompt(
        requirements=state["spec"], code=_code(state["files"]),
        test_output=state["test_result"]["output"], fixes_already_tried=state.get("fixes")), CodeChange)


def document(state) -> Docs:
    return _ask("Technical Writer", _prompt(
        requirements=state["spec"], architecture=state["architecture"], code=_code(state["files"]),
        last_review=state["review"], test_result=state["test_result"], fixes=state.get("fixes")), Docs)
