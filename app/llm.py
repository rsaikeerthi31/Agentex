"""The one place that talks to the AI model: Groq, Claude, or the demo script."""
import json
from functools import lru_cache

import anthropic
import openai
from pydantic import BaseModel

from app import demo
from app.config import settings


@lru_cache
def groq_client() -> openai.OpenAI:
    # Groq speaks the same language as OpenAI's API. Retries wait when a rate limit is reached.
    return openai.OpenAI(api_key=settings.groq_api_key, base_url="https://api.groq.com/openai/v1", max_retries=6)


@lru_cache
def claude_client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=settings.anthropic_api_key, max_retries=4)


def ask[T: BaseModel](agent: str, role: str, prompt: str, answer_type: type[T]) -> T:
    """Ask the model to act as an agent and return a validated answer."""
    if settings.provider == "demo":
        return demo.answer(agent, prompt)
    schema = anthropic.transform_schema(answer_type)  # the strict form both providers need
    ask_model = ask_groq if settings.provider == "groq" else ask_claude
    return answer_type.model_validate_json(ask_model(agent, role, prompt, schema))


def cut_off(agent: str) -> RuntimeError:
    return RuntimeError(f"The {agent}'s answer was cut off. Raise MAX_TOKENS in .env, restart and retry.")


def ask_groq(agent: str, role: str, prompt: str, schema: dict) -> str:
    try:
        reply = groq_client().chat.completions.create(
            model=settings.groq_model,
            max_completion_tokens=settings.max_tokens,
            messages=[{"role": "system", "content": role}, {"role": "user", "content": prompt}],
            response_format={"type": "json_schema",
                             "json_schema": {"name": "answer", "strict": True, "schema": schema}},
        )
    except openai.AuthenticationError:
        raise RuntimeError("Groq did not accept the key. Check GROQ_API_KEY in .env, restart and retry.")
    except openai.RateLimitError as error:
        raise RuntimeError(f"Your Groq usage limit is reached. Wait, then retry. Groq says: {error.message}")
    except openai.APIStatusError as error:
        if error.status_code == 413:
            raise RuntimeError("This step is too large for your Groq plan. Lower MAX_TOKENS in .env or "
                               f"upgrade the plan, then restart and retry. Groq says: {error.message}")
        if "json_validate_failed" in json.dumps(error.body):
            raise cut_off(agent)
        raise
    choice = reply.choices[0]
    if choice.finish_reason == "length":
        raise cut_off(agent)
    if not choice.message.content:
        raise RuntimeError(f"The {agent} gave no answer. Retry, or reword the requirement.")
    return choice.message.content


def ask_claude(agent: str, role: str, prompt: str, schema: dict) -> str:
    # Streaming avoids HTTP timeouts on long answers such as whole source files.
    with claude_client().messages.stream(
        model=settings.claude_model,
        max_tokens=settings.max_tokens,
        system=role,
        messages=[{"role": "user", "content": prompt}],
        output_config={"format": {"type": "json_schema", "schema": schema}},
    ) as stream:
        message = stream.get_final_message()
    if message.stop_reason == "refusal":
        raise RuntimeError(f"Claude declined the {agent}'s request. Try rewording the requirement.")
    if message.stop_reason == "max_tokens":
        raise cut_off(agent)
    return "".join(block.text for block in message.content if block.type == "text")
