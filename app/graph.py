"""The team's workflow, built with LangGraph.

analyse -> plan -> design -> [human approves plan] -> develop (one task at a time)
  -> review <-> revise -> write_tests -> run_tests <-> debug -> document -> [human approves release]
"""
import json
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app import agents, db, memory
from app.config import settings
from app.schemas import CodeChange
from app.tools import call_tool
from app.workspace import clean_path


class TeamState(TypedDict, total=False):
    """Everything the team knows. Every agent reads from it and adds to it."""
    project_id: str
    requirement: str
    memories: list[str]
    spec: dict
    tasks: list[dict]
    architecture: dict
    files: dict[str, str]
    task_index: int
    review: dict
    review_rounds: int
    test_result: dict
    fix_rounds: int
    fixes: list[str]
    docs: dict
    feedback: str
    approved: bool


def say(state, agent, message):
    db.add_event(state["project_id"], agent, message)


def apply_change(files: dict[str, str], change: CodeChange) -> dict[str, str]:
    updated = dict(files)
    for path in change.delete:
        updated.pop(clean_path(path), None)
    for file in change.files:
        updated[clean_path(file.path)] = file.content
    return updated


# --- Steps. Each returns only the parts of the state it changes. ---

def analyse(state):
    say(state, "Business Analyst", "Reading the request and writing requirements…")
    state = {**state, "memories": memory.recall(state["requirement"])}
    spec = agents.analyse(state)
    say(state, "Business Analyst", f"Defined {len(spec.features)} features for “{spec.project_name}”.")
    db.update_project(state["project_id"], name=spec.project_name[:80])
    return {"spec": spec.model_dump(), "memories": state["memories"]}


def plan(state):
    say(state, "Project Manager", "Breaking the work into tasks…")
    tasks = agents.plan(state).model_dump()["tasks"]
    say(state, "Project Manager", f"Planned {len(tasks)} development tasks.")
    return {"tasks": tasks}


def design(state):
    say(state, "Architect", "Designing the architecture and project structure…")
    architecture = agents.design(state)
    say(state, "Architect", f"Designed {len(architecture.files)} files. The plan is ready for your approval.")
    return {"architecture": architecture.model_dump()}


def approve_plan(state):
    decision = interrupt("plan")  # pauses here until a human decides
    return {"approved": decision["approved"], "feedback": decision["feedback"],
            "files": {}, "task_index": 0, "review": {}, "review_rounds": 0, "fix_rounds": 0, "fixes": []}


def develop(state):
    index, tasks = state["task_index"], state["tasks"]
    task = tasks[index]
    say(state, "Developer", f"Task {index + 1} of {len(tasks)}: {task['title']}…")
    change = agents.develop(state, task)
    say(state, "Developer", change.summary)
    return {"files": apply_change(state["files"], change), "task_index": index + 1}


def review(state):
    say(state, "Code Reviewer", "Reviewing the code…")
    result = agents.review(state)
    say(state, "Code Reviewer", f"{result.summary} (Issues found: {len(result.issues)})")
    return {"review": result.model_dump()}


def revise(state):
    say(state, "Developer", "Addressing the feedback…")
    change = agents.revise(state)
    say(state, "Developer", change.summary)
    return {"files": apply_change(state["files"], change), "review_rounds": state["review_rounds"] + 1}


def write_tests(state):
    say(state, "QA Engineer", "Writing automated tests…")
    change = agents.write_tests(state)
    # QA may only touch tests, never the application itself.
    change.files = [f for f in change.files if _is_test(f.path)]
    change.delete = [p for p in change.delete if _is_test(p)]
    say(state, "QA Engineer", change.summary)
    return {"files": apply_change(state["files"], change)}


def _is_test(path):
    path = clean_path(path)
    return path.startswith("tests/") or path == "conftest.py"


def run_tests(state):
    say(state, "QA Engineer", "Running the tests…")
    call_tool("save_project", project_id=state["project_id"], files=state["files"])
    result = json.loads(call_tool("run_tests", project_id=state["project_id"]))
    lines = result["output"].splitlines() or ["no output"]
    say(state, "QA Engineer", ("Tests passed: " if result["passed"] else "Tests failed: ") + lines[-1].strip("= "))
    return {"test_result": result}


def debug(state):
    say(state, "Debugger", f"Investigating the failure (attempt {state['fix_rounds'] + 1})…")
    change = agents.debug(state)
    say(state, "Debugger", change.summary)
    return {"files": apply_change(state["files"], change), "fix_rounds": state["fix_rounds"] + 1,
            "fixes": state["fixes"] + [change.summary]}


def document(state):
    say(state, "Technical Writer", "Writing the documentation and final report…")
    docs = agents.document(state)
    files = {**state["files"], "README.md": docs.readme, "docs/TECHNICAL.md": docs.technical,
             "docs/REPORT.md": docs.report}
    call_tool("save_project", project_id=state["project_id"], files=files)
    say(state, "Technical Writer", "Documentation finished. The application is ready for your approval.")
    return {"docs": docs.model_dump(), "files": files}


def approve_release(state):
    decision = interrupt("release")
    if decision["approved"]:
        lessons = "\n".join(state["fixes"]) or "No bugs were found by the tests."
        memory.remember(state["project_id"], f"Project: {state['spec']['summary']}\n"
                        f"Architecture: {state['architecture']['overview']}\nProblems fixed: {lessons}")
        return {"approved": True}
    return {"approved": False, "feedback": decision["feedback"], "review": {}, "review_rounds": 0, "fix_rounds": 0}


# --- Decisions: which step comes next? ---

def after_plan(state):
    return "develop" if state["approved"] else "analyse"


def after_develop(state):
    return "develop" if state["task_index"] < len(state["tasks"]) else "review"


def after_review(state):
    must_fix = any(issue["severity"] != "low" for issue in state["review"]["issues"])
    return "revise" if must_fix and state["review_rounds"] < settings.max_review_rounds else "write_tests"


def after_tests(state):
    if state["test_result"]["passed"] or state["fix_rounds"] >= settings.max_fix_rounds:
        return "document"  # failing tests are reported to the human, never hidden
    return "debug"


def after_release(state):
    return END if state["approved"] else "revise"


def tracked(step):
    """Record the current step so the website can show progress."""
    def run(state):
        db.update_project(state["project_id"], step=step.__name__)
        return step(state)
    return run


def build(checkpointer):
    graph = StateGraph(TeamState)
    for step in (analyse, plan, design, approve_plan, develop, review, revise,
                 write_tests, run_tests, debug, document, approve_release):
        graph.add_node(step.__name__, tracked(step))

    graph.add_edge(START, "analyse")
    graph.add_edge("analyse", "plan")
    graph.add_edge("plan", "design")
    graph.add_edge("design", "approve_plan")
    graph.add_conditional_edges("approve_plan", after_plan, ["develop", "analyse"])
    graph.add_conditional_edges("develop", after_develop, ["develop", "review"])
    graph.add_conditional_edges("review", after_review, ["revise", "write_tests"])
    graph.add_edge("revise", "review")
    graph.add_edge("write_tests", "run_tests")
    graph.add_conditional_edges("run_tests", after_tests, ["debug", "document"])
    graph.add_edge("debug", "run_tests")
    graph.add_edge("document", "approve_release")
    graph.add_conditional_edges("approve_release", after_release, [END, "revise"])
    return graph.compile(checkpointer=checkpointer)
