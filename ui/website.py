"""The AGENTEX website, built with Streamlit. It only talks to the backend API.

The design is a metro map at night: every agent is a station, and each project travels along the line.
The drawings are in art.py. Colours and movement are in style.css.
"""
import os
from html import escape
from pathlib import Path

import art
import httpx
import streamlit as st

API = os.environ.get("API_URL", "http://127.0.0.1:8000")
COOKIE = "agentex_session"  # keeps you signed in when the page is refreshed
EXAMPLE = ("Build an employee management application with user authentication, employee registration, "
           "employee details, update and delete functionality, and an admin dashboard.")

st.set_page_config(page_title="AGENTEX", page_icon=":material/route:", layout="wide")
st.html(Path(__file__).with_name("style.css"))


def request(method, path, **kwargs):
    """Call the backend. Returns the response and a friendly error message, one of which is None."""
    headers = {"Authorization": f"Bearer {token}"} if (token := st.session_state.get("token")) else {}
    try:
        response = httpx.request(method, API + path, timeout=60, headers=headers, **kwargs)
    except httpx.HTTPError:
        return None, "The backend is not reachable. Start the platform with `python run.py`, then refresh this page."
    if not response.is_error:
        return response, None
    if response.status_code == 401 and token:  # the session ended, so go back to the sign-in page
        st.session_state.token = ""
        st.rerun()
    try:
        detail = response.json()["detail"]
    except (ValueError, KeyError):
        detail = "Something went wrong. Check the backend log."
    return None, detail if isinstance(detail, str) else "Please check what you entered."


def api(method, path, **kwargs):
    """Call the backend, or show what went wrong and stop."""
    response, error = request(method, path, **kwargs)
    if error:
        st.error(error)
        st.stop()
    return response


def bullets(items):
    st.markdown("\n".join(f"- {item}" for item in items))


# --- Signing in ---

def remember(token):
    """Keep the session in a cookie, or remove it when the token is empty."""
    age = 7 * 24 * 60 * 60 if token else 0
    st.html(f'<script>document.cookie = "{COOKIE}={token}; path=/; max-age={age}; SameSite=Strict"</script>',
            unsafe_allow_javascript=True)


def enter(path, details):
    response, error = request("POST", path, json=details)
    if error:
        st.error(error)
        return
    st.session_state.token = response.json()["token"]
    st.rerun()


def gate(health):
    st.html(art.metro_map())
    with st.container(key="gate"):
        st.html(art.logo())
        st.write("Eight AI agents. One line. From your idea to tested software.")
        if health["first_run"]:
            st.write("Create the first account to begin. Projects you have already made will move into it.")
        labels = ["Sign in", "Create account"]
        tabs = dict(zip(labels, st.tabs(labels, default=labels[health["first_run"]])))
        with tabs["Sign in"], st.form("sign-in", border=False):
            email = st.text_input("Email", autocomplete="email")
            password = st.text_input("Password", type="password", autocomplete="current-password")
            if st.form_submit_button("Sign in", type="primary", width="stretch", key="do-sign-in"):
                enter("/sign-in", {"email": email, "password": password})
        with tabs["Create account"], st.form("sign-up", border=False):
            name = st.text_input("Your name", max_chars=60, autocomplete="name")
            email = st.text_input("Email", key="new-email", autocomplete="email")
            password = st.text_input("Password", type="password", key="new-password", autocomplete="new-password",
                                     help="At least 8 characters")
            if st.form_submit_button("Create account", type="primary", width="stretch", key="do-sign-up"):
                if not name.strip() or "@" not in email:
                    st.error("Please enter your name and email address.")
                elif len(password) < 8:
                    st.error("Please choose a password with at least 8 characters.")
                else:
                    enter("/sign-up", {"name": name, "email": email, "password": password})


# --- Dashboard ---

def open_page(**where):
    st.query_params.from_dict(where)
    st.rerun()


@st.fragment(run_every=4)  # keeps the board up to date while projects move
def dashboard():
    projects = api("GET", "/projects").json()
    st.title("Dashboard")
    st.html(art.totals(projects))
    if not projects:
        st.write("Your board is empty. Describe your first application and watch it travel down the line.")
        if st.button("Start your first project", type="primary"):
            open_page(page="new")
        return
    for row, project in enumerate(projects):
        waiting = project["status"] == "waiting"
        with st.container(key=f"row-{project['id']}"):
            board, action = st.columns([7, 1], vertical_alignment="center")
            board.html(art.departure(project, min(row, 8)))
            if action.button("Decide" if waiting else "Open", key=f"open-{project['id']}", width="stretch",
                             type="primary" if waiting else "secondary"):
                open_page(project=project["id"])


# --- New project ---

def new_project(health):
    st.title("What should we build?")
    st.write("Describe your application in plain words. It travels down the line, from agent to agent, "
             "and stops twice for your approval.")
    if health["demo_mode"]:
        st.info("**Demo mode.** No API key is set, so the agents follow a script and always build the "
                "employee management example. To build your own ideas, add `ANTHROPIC_API_KEY` or `GROQ_API_KEY` to the `.env` file.")
    if health["problem"]:
        st.warning(health["problem"])

    with st.form("new_project", border=False):
        requirement = st.text_area("Your requirement", value=EXAMPLE, height=130, max_chars=20000)
        if st.form_submit_button("Start building", type="primary"):
            if len(requirement.strip()) < 10:
                st.error("Please describe the application in a little more detail.")
            else:
                open_page(project=api("POST", "/projects", json={"requirement": requirement}).json()["id"])
    st.subheader("The line")
    st.html(art.line())


# --- Project page ---

def approval(project):
    path = f"/projects/{project['id']}/decision"
    is_plan = project["step"] == "approve_plan"
    with st.container(key="sign"):
        st.subheader("Is this the right plan?" if is_plan else "Is the application ready?")
        if is_plan:
            st.write("Read the plan below. Nothing is built until you approve it.")
        elif project["state"]["test_result"]["passed"]:
            st.write("All tests pass. Look through the result below, or download the code and try it.")
        else:
            st.warning("Some tests still fail after several attempts to fix them. See the Tests tab, then ask "
                       "for changes or accept the application as it is.")
        yes, no = st.columns(2)
        if yes.button("Approve plan" if is_plan else "Approve application", type="primary", width="stretch"):
            api("POST", path, json={"approved": True})
            st.rerun()
        with no.popover("Ask for changes", width="stretch"):
            with st.form("changes", border=False):
                feedback = st.text_area("What should change?", max_chars=10000)
                if st.form_submit_button("Send to the team"):
                    if not feedback.strip():
                        st.error("Please describe what should change.")
                    else:
                        api("POST", path, json={"approved": False, "feedback": feedback})
                        st.rerun()


def plan_tab(state):
    if "spec" not in state:
        st.caption("The plan appears here in a moment.")
        return
    spec = state["spec"]
    st.write(spec["summary"])
    left, right = st.columns(2)
    with left:
        st.markdown("#### Features")
        bullets(spec["features"])
        st.markdown("#### Development tasks")
        for i, task in enumerate(state.get("tasks", [])):
            done = ":green[**Done**]" if i < state.get("task_index", 0) else f"{i + 1}."
            st.markdown(f"{done} **{task['title']}**  \n{task['description']}")
    with right:
        st.markdown("#### How we know it works")
        bullets(spec["acceptance_criteria"])
        if spec["assumptions"]:
            st.markdown("#### Assumptions to check")
            bullets(spec["assumptions"])
    if "architecture" in state:
        design = state["architecture"]
        st.markdown("#### Architecture")
        st.write(design["overview"])
        st.markdown("**Built with:** " + ", ".join(design["tech_stack"]))
        st.dataframe([{"File": f["path"], "Purpose": f["purpose"]} for f in design["files"]], hide_index=True)
        with st.expander("Data and endpoints"):
            bullets(design["data_model"])
            bullets(f"`{endpoint}`" for endpoint in design["endpoints"])


def code_tab(state):
    files = state.get("files")
    if not files:
        st.caption("Code appears here once you approve the plan.")
        return
    path = st.selectbox("File", sorted(files), key="file")
    language = {"py": "python", "html": "html", "js": "javascript", "css": "css", "md": "markdown",
                "json": "json", "sql": "sql"}.get(path.rsplit(".", 1)[-1])
    st.code(files[path], language=language, line_numbers=True, height=520)


def quality_tab(state):
    if result := state.get("test_result"):
        (st.success if result["passed"] else st.error)(
            "The last test run passed." if result["passed"] else "The last test run failed.")
        st.code(result["output"], language=None, height=260)
    else:
        st.caption("Test results appear here once the code is written.")
    if state.get("fixes"):
        st.markdown("#### Problems fixed")
        bullets(state["fixes"])
    if state.get("review"):
        st.markdown("#### Code review")
        st.write(state["review"]["summary"])
        if state["review"]["issues"]:
            st.dataframe([{"Severity": i["severity"], "File": i["file"], "Problem": i["problem"],
                           "Suggestion": i["suggestion"]} for i in state["review"]["issues"]], hide_index=True)


def docs_tab(state):
    docs = state.get("docs")
    if not docs:
        st.caption("The guide and final report appear here at the end.")
        return
    choice = st.segmented_control("Document", ["Final report", "User guide", "Technical"], default="Final report")
    key = {"User guide": "readme", "Technical": "technical"}.get(choice, "report")
    with st.container(border=True):
        st.markdown(docs[key])


def activity(events):
    st.markdown("#### Journey log")
    with st.container(height=560, border=False):
        st.html(art.log(events))


def project_page(project_id):
    project = api("GET", f"/projects/{project_id}").json()
    status = project["status"]
    refresh = 2 if status == "running" else None  # live updates only while the team is working

    @st.fragment(run_every=refresh)
    def body():
        project = api("GET", f"/projects/{project_id}").json()
        if project["status"] != status:
            st.rerun()  # the team finished or needs an answer: redraw the whole page
        state = project["state"]
        title, download = st.columns([4, 1], vertical_alignment="center")
        title.title(project["name"])
        if status in ("waiting", "completed") and state.get("files"):
            file = api("GET", f"/projects/{project_id}/download")
            name = file.headers["content-disposition"].split('"')[1]
            download.download_button("Download code", file.content, name, "application/zip", width="stretch")
        st.html(art.line(project["step"], status))
        if status == "waiting":
            approval(project)
        elif status == "completed":
            st.success("You approved this application. Download the code and follow the user guide to run it.")
        elif status == "failed":
            st.error(f"The team had to stop. {project['error']}")
            if st.button("Retry from the last step", type="primary"):
                api("POST", f"/projects/{project_id}/retry")
                st.rerun()

        main, side = st.columns([2, 1], gap="large")
        with main:
            tabs = st.tabs(["Plan", "Code", "Tests and review", "Documents"], key="tabs")
            for tab, show in zip(tabs, (plan_tab, code_tab, quality_tab, docs_tab)):
                with tab:
                    show(state)
        with side:
            activity(project["events"])

    body()


# --- Page layout ---

health = api("GET", "/health").json()
if "token" not in st.session_state:
    st.session_state.token = st.context.cookies.get(COOKIE, "")

if not st.session_state.token:
    remember("")
    gate(health)
    st.stop()

me = api("GET", "/me").json()
remember(st.session_state.token)
selected, page = st.query_params.get("project"), st.query_params.get("page")

with st.container(key="top", horizontal=True, vertical_alignment="center"):
    st.html(art.logo(small=True), width="stretch")
    st.html(f'<div class="who">{escape(me["name"])}<br>{"Demo mode" if health["demo_mode"] else escape(health["model"])}'
            '</div>', width="content")
    if st.button("Dashboard", disabled=not selected and page != "new"):
        open_page()
    if st.button("New project", disabled=not selected and page == "new"):
        open_page(page="new")
    if st.button("Sign out"):
        request("POST", "/sign-out")
        st.session_state.token = ""
        open_page()
st.html(art.ribbon())

if selected:
    project_page(selected)
elif page == "new":
    new_project(health)
else:
    dashboard()
