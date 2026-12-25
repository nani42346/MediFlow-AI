"""Switching between Gemini models, with stand-in models. Google is never called."""
import pytest

from app.agents import llm
from app.config import get_settings


@pytest.fixture
def models(monkeypatch):
    s, calls, errors = get_settings(), [], {}
    for k, v in dict(gemini_api_key="test-key", gemini_model="main", gemini_fallback_model="backup").items():
        monkeypatch.setattr(s, k, v)
    monkeypatch.setattr(llm, "_busy_until", 0.0)
    monkeypatch.setattr(llm, "_client", lambda m: m)

    def action(model):
        calls.append(model)
        if model in errors:
            raise RuntimeError(errors[model])
        return "answer"
    return action, calls, errors


def test_busy_model_switches_to_the_backup_and_stays_there(models):
    action, calls, errors = models
    errors["main"] = "503 UNAVAILABLE high demand"
    assert llm._call(action) == "answer" and llm.model_used() == "backup"
    llm._call(action)
    assert calls == ["main", "backup", "backup"]


def test_main_model_is_used_when_it_works(models):
    assert llm._call(models[0]) == "answer" and llm.model_used() == "main"


def test_wrong_key_does_not_try_the_backup(models):
    action, calls, errors = models
    errors["main"] = "400 API key not valid"
    with pytest.raises(llm.LLMUnavailable, match="rejected the API key"):
        llm._call(action)
    assert calls == ["main"]


def test_both_busy_gives_a_clear_message(models):
    action, calls, errors = models
    errors.update(main="503 UNAVAILABLE", backup="504 DEADLINE_EXCEEDED")
    with pytest.raises(llm.LLMUnavailable, match="service is busy"):
        llm._call(action)


def test_backup_can_be_turned_off(models, monkeypatch):
    action, calls, errors = models
    monkeypatch.setattr(get_settings(), "gemini_fallback_model", "")
    errors["main"] = "503"
    with pytest.raises(llm.LLMUnavailable):
        llm._call(action)
    assert calls == ["main"]
