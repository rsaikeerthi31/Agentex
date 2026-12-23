# AGENTEX

An autonomous AI software team.

Describe an application in plain words, and a team of AI agents plans, writes, reviews, tests, fixes
and documents it. You approve the plan before anything is built, and the application at the end.

## Start it

**Windows:** double-click `start.bat`, then open http://localhost:8501.

**Any system** (Python 3.12):

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip
.venv/bin/python run.py                        # Windows: .venv\Scripts\python
```

### Demo mode

Without an API key the platform runs in demo mode. The workflow, tests, bug and fix are real, but
the agents follow a script and always build the same employee management application.

### Building your own ideas

1. Copy `.env.example` to `.env` and set `GROQ_API_KEY` (from
   https://console.groq.com/keys). To use Claude, set `ANTHROPIC_API_KEY` instead.
2. Install Docker Desktop and start it. Generated code is only tested inside an isolated container.
3. Build that container once: `docker build -t ai-team-sandbox sandbox`
4. Restart the platform.

### Full stack with PostgreSQL

Set `POSTGRES_PASSWORD` in `.env` (letters and digits only), then run `docker compose up --build`.

## How it works

```
Business Analyst -> Project Manager -> Architect -> YOU approve the plan
  -> Developer (one task at a time) -> Code Reviewer (sends problems back to the Developer)
  -> QA Engineer writes and runs tests -> Debugger (fixes and re-tests, up to 3 times)
  -> Technical Writer -> YOU approve the application
```

If tests still fail after three fixes, the team stops and tells you.

| File | What it does |
|---|---|
| `app/agents.py` | The team: each agent's role and its function |
| `app/graph.py` | The workflow and shared state (LangGraph) |
| `app/llm.py` | The only place that calls the AI model (Groq or Claude) |
| `app/schemas.py` | The answers agents must give (Pydantic) |
| `app/mcp_server.py`, `app/tools.py` | Tools for saving files and running tests (MCP) |
| `app/sandbox.py` | Runs generated code in Docker |
| `app/memory.py` | Lessons from past projects (ChromaDB) |
| `app/db.py` | Projects and activity (PostgreSQL or SQLite) |
| `app/runner.py` | Runs projects in the background and resumes them |
| `app/api.py` | Backend (FastAPI), documented at http://localhost:8000/docs |
| `app/auth.py` | Accounts and sign-in |
| `ui/website.py` | Website (Streamlit) |
| `ui/art.py`, `ui/style.css` | Logo, metro map, dashboard board, colours and movement |
| `demo_app/` | The application that demo mode builds |

To change how an agent behaves, edit its role in `app/agents.py`.

## Tests

```
.venv/bin/python -m pytest
```

They use demo mode, so they never call a paid model. The memory test downloads an 80 MB model the first time.

## Good to know

- **Groq's free plan is small** (8,000 tokens a minute and 200,000 a day in December 2026). Larger applications
  need the paid Developer plan. A stopped project can be retried without losing finished steps.
- **Generated applications** use Python, FastAPI and SQLite. To allow other libraries, change `STACK` in
  `app/agents.py` and `sandbox/Dockerfile` together.
- **Monitoring** starts when you set `LOGFIRE_TOKEN`. Traces then include prompts and generated code.
- **Accounts.** Everyone signs in and sees only their own projects. The first account also receives any projects
  made before accounts existed. Passwords are stored as salted hashes. There is no "forgot password" yet.
- **Anyone who can open the website can create an account** and start projects on your API key, so it only listens
  on your own computer. Before putting it on the internet, use HTTPS and limit who can sign up.
- **Docker Compose gives the backend control of Docker**, which amounts to full control of that machine.
  Use a machine that does nothing else.
- Always review generated code before using it for real.

## AWS (optional)

The simplest route is one EC2 server that runs Docker Compose:

1. Start an Ubuntu server (4 GB of memory or more) and allow only SSH in its security group.
2. Install Docker, copy this folder over, and create `.env` there.
3. Run `docker compose up --build -d`.
4. Open a private tunnel from your computer, then visit http://localhost:8501:
   `ssh -L 8501:localhost:8501 ubuntu@YOUR_SERVER`
