# The isolated environment where generated code is tested. Keep in step with STACK in app/agents.py.
FROM python:3.12-slim
RUN pip install --no-cache-dir fastapi uvicorn sqlalchemy "pydantic[email]" jinja2 python-multipart \
    itsdangerous bcrypt pyjwt httpx pytest
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
RUN useradd --create-home runner
USER runner
WORKDIR /work
