"""Checks the model calls against fake servers, using the real client libraries."""
import json

import anthropic
import httpx
import openai
import pytest

from app import llm
from app.config import settings
from app.schemas import Architecture, CodeChange, Docs, Requirements, Review, TaskPlan


def fake_claude(monkeypatch, text, stop_reason="end_turn"):
    requests = []
    events = [
        {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": "x",
         "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": {"stop_reason": stop_reason, "stop_sequence": None},
         "usage": {"output_tokens": 5}},
        {"type": "message_stop"}]

    def handle(request):
        requests.append(json.loads(request.content))
        body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    client = anthropic.Anthropic(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    monkeypatch.setattr(settings, "anthropic_api_key", "test")
    monkeypatch.setattr(llm, "claude_client", lambda: client)
    return requests


def fake_groq(monkeypatch, status=200, text="", finish="stop", error=None):
    requests = []

    def handle(request):
        requests.append(json.loads(request.content))
        body = {"error": error} if error else {
            "id": "c", "object": "chat.completion", "created": 1, "model": "x", "choices": [
                {"index": 0, "finish_reason": finish, "message": {"role": "assistant", "content": text}}]}
        return httpx.Response(status, json=body)

    client = openai.OpenAI(api_key="test", base_url="https://groq.test", max_retries=0,
                           http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    monkeypatch.setattr(settings, "groq_api_key", "test")
    monkeypatch.setattr(llm, "groq_client", lambda: client)
    return requests


def test_groq_answer_is_validated(monkeypatch):
    requests = fake_groq(monkeypatch, text='{"tasks": [{"title": "A", "description": "B"}]}')
    assert llm.ask("Project Manager", "role", "prompt", TaskPlan).tasks[0].title == "A"
    assert requests[0]["model"] == settings.groq_model


@pytest.mark.parametrize("reply, message", [
    ({"text": "{", "finish": "length"}, "cut off"),
    ({"status": 400, "error": {"message": "x", "code": "json_validate_failed"}}, "cut off"),
    ({"status": 401, "error": {"message": "x"}}, "did not accept the key"),
    ({"status": 413, "error": {"message": "x"}}, "too large for your Groq plan"),
    ({"status": 429, "error": {"message": "x"}}, "usage limit")])
def test_groq_problems_are_explained(monkeypatch, reply, message):
    fake_groq(monkeypatch, **reply)
    with pytest.raises(RuntimeError, match=message):
        llm.ask("Project Manager", "role", "prompt", TaskPlan)


@pytest.mark.parametrize("answer", [Architecture, CodeChange, Docs, Requirements, Review, TaskPlan])
def test_schemas_meet_groq_strict_rules(answer):
    """Every object must require all its fields and allow no others."""
    def check(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert set(node["required"]) == set(node["properties"])
            node = list(node.values())
        if isinstance(node, list):
            for child in node:
                check(child)
    check(anthropic.transform_schema(answer))


def test_answer_is_validated(monkeypatch):
    requests = fake_claude(monkeypatch, '{"tasks": [{"title": "A", "description": "B"}]}')
    plan = llm.ask("Project Manager", "role", "prompt", TaskPlan)
    assert plan.tasks[0].title == "A"
    assert requests[0]["model"] == settings.claude_model
    assert "json_schema" in json.dumps(requests[0])


@pytest.mark.parametrize("reason, message", [("max_tokens", "cut off"), ("refusal", "declined")])
def test_incomplete_answers_are_explained(monkeypatch, reason, message):
    fake_claude(monkeypatch, '{"tasks": [', reason)
    with pytest.raises(RuntimeError, match=message):
        llm.ask("Project Manager", "role", "prompt", TaskPlan)
