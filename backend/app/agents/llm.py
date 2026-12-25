"""Gemini access. Every caller must cope with LLMUnavailable, so the app still works without a key."""
import json
import logging
import re
import threading
import time
from functools import lru_cache

from pydantic import BaseModel

from app.config import get_settings

log = logging.getLogger(__name__)


class LLMUnavailable(Exception):
    """Carries a message that is safe to show to the user."""


MODEL_TIMEOUT_SECONDS = 20
BUSY_SECONDS = 300              # after a failure, go straight to the fallback model for this long
_busy_until = 0.0
_used = threading.local()       # agents run in parallel threads, so each remembers its own model


@lru_cache
def _client(model: str):
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(model=model, api_key=get_settings().gemini_api_key, timeout=MODEL_TIMEOUT_SECONDS, max_retries=1)


def model_used() -> str:
    """The model that answered the last call in this thread."""
    return getattr(_used, "model", None) or get_settings().gemini_model


def is_busy(exc: Exception) -> bool:
    """True when another model may work: overloaded, too slow, or this model's own limit is reached."""
    text = f"{type(exc).__name__} {exc}".lower()
    return any(w in text for w in ("503", "504", "unavailable", "deadline", "timeout", "timed out", "429", "resource_exhausted"))


def explain_error(exc: Exception) -> str:
    """Turn a provider error into plain words. The raw text goes to the server log only."""
    text = str(exc).lower()
    model = get_settings().gemini_model
    if "api key" in text or "api_key" in text or "permission" in text or "unauthenticated" in text:
        return "Gemini rejected the API key. Check GEMINI_API_KEY in the .env file."
    if "429" in text or "quota" in text or "resource_exhausted" in text:
        return "The Gemini usage limit was reached. Wait a minute, or check your plan in Google AI Studio."
    if "404" in text or "not found" in text or "not_found" in text:
        return f"The Gemini model '{model}' is not available to this key. Change GEMINI_MODEL in the .env file."
    if "503" in text or "unavailable" in text or "504" in text or "deadline" in text or "timeout" in text or "timed out" in text:
        return "Google's Gemini service is busy, so the built-in rules were used. Your API key is fine. Try again in a few minutes."
    return f"Gemini could not be reached ({type(exc).__name__})."


def _call(action):
    global _busy_until
    s = get_settings()
    if not s.llm_configured:
        raise LLMUnavailable("No Gemini API key is set, so the built-in rules were used. Add GEMINI_API_KEY to the .env file to turn on AI reasoning.")
    main, backup = s.gemini_model, s.gemini_fallback_model.strip()
    models = [main] + ([backup] if backup and backup != main else [])
    if len(models) == 2 and time.monotonic() < _busy_until:
        models = [backup]
    for model in models:
        try:
            result = action(_client(model))
        except Exception as exc:
            log.warning("Gemini call to %s failed: %s", model, str(exc).replace(s.gemini_api_key, "[key]")[:400])
            if is_busy(exc) and model != models[-1]:
                _busy_until = time.monotonic() + BUSY_SECONDS
                log.info("Using %s for the next %d minutes", backup, BUSY_SECONDS // 60)
                continue
            raise LLMUnavailable(explain_error(exc)) from exc
        if result is None:
            raise LLMUnavailable("Gemini returned an answer that could not be read.")
        _used.model = model
        return result


def ask_structured(schema: type[BaseModel], system: str, user: str) -> BaseModel:
    """Ask Gemini for an answer in a fixed format."""
    return _call(lambda llm: llm.with_structured_output(schema).invoke([("system", system), ("human", user)]))


def choose_tool_calls(tools: list, system: str, user: str) -> list[dict]:
    """Let Gemini pick from the agent's own tools. Returns [{name, args}]."""
    message = _call(lambda llm: llm.bind_tools(tools).invoke([("system", system), ("human", user)]))
    return [{"name": c["name"], "args": c["args"]} for c in message.tool_calls]


def as_json(value) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")


def numbers_in(text: str) -> set[float]:
    return {float(n.replace(",", "")) for n in NUMBER.findall(text)}


def unsupported_numbers(text: str, sources: str) -> set[float]:
    """Numbers in AI-written text that appear nowhere in the evidence."""
    return numbers_in(text) - numbers_in(sources)
