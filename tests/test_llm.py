"""La IA solo aporta; nunca puede esconder una señal ni romper el flujo."""
from decimal import Decimal as D

from app import explainer, interpreter, llm
from app.config import settings


def test_provider_selection(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "auto")
    assert llm.provider() == "none"
    monkeypatch.setattr(settings, "aws_bearer_token_bedrock", "tok")
    assert llm.provider() == "bedrock"
    monkeypatch.setattr(settings, "openai_api_key", "sk")
    assert llm.provider() == "openai"                      # OpenAI gana a Bedrock en auto
    monkeypatch.setattr(settings, "anthropic_api_key", "k")
    assert llm.provider() == "anthropic"
    monkeypatch.setattr(settings, "llm_provider", "none")
    assert llm.provider() == "none"


def test_llm_cannot_hide_pressure_signals(monkeypatch):
    monkeypatch.setattr(llm, "provider", lambda: "bedrock")
    monkeypatch.setattr(llm, "tool_call", lambda *a, **k: {
        "amount": "300000", "currency": "COP", "recipient_text": "mi sobrino", "dest_token": "USDT0", "signals": []})
    i = interpreter.interpret("Manda 300.000 a mi sobrino, no le digas a nadie")
    assert i.source == "llm" and "secrecy" in i.signals   # el LLM dijo "sin señales"; las palabras clave mandan


def test_llm_failure_falls_back_to_local_rules(monkeypatch):
    monkeypatch.setattr(llm, "provider", lambda: "bedrock")

    def boom(*a, **k):
        raise RuntimeError("sin acceso al modelo")
    monkeypatch.setattr(llm, "tool_call", boom)
    monkeypatch.setattr(llm, "text", boom)
    i = interpreter.interpret("Mándale 200 mil pesos a mi mamá")
    assert i.source == "fallback" and i.amount == D(200000)
    facts = {"status": "cancelled", "recipient": "Marta"}
    assert explainer.explain(facts) == explainer.template(facts)


def test_llm_garbage_amount_is_rejected(monkeypatch):
    monkeypatch.setattr(llm, "provider", lambda: "anthropic")
    monkeypatch.setattr(llm, "tool_call", lambda *a, **k: {"amount": "-5", "currency": "COP", "dest_token": "USDT0"})
    assert interpreter.interpret("Mándale 200 mil pesos a mi mamá").source == "fallback"


def test_llm_cannot_choose_destination_currency(monkeypatch):
    monkeypatch.setattr(llm, "provider", lambda: "openai")
    monkeypatch.setattr(llm, "tool_call", lambda *a, **k: {
        "amount": "200000", "currency": "COP", "recipient_text": "mi mamá", "dest_token": "ARGt", "signals": []})
    i = interpreter.interpret("Mándale 200 mil pesos a mi mamá en Argentina")
    assert i.dest_token == "USDT0"                       # nadie pidió pesos argentinos
    j = interpreter.interpret("Mándale 200 mil pesos a mi mamá en pesos argentinos")
    assert j.dest_token == "ARGt"                        # aquí sí lo pidió


def test_amount_disagreement_asks_instead_of_guessing(monkeypatch):
    import pytest
    monkeypatch.setattr(llm, "provider", lambda: "openai")
    monkeypatch.setattr(llm, "tool_call", lambda *a, **k: {
        "amount": "2000000", "currency": "COP", "recipient_text": "mi mamá", "signals": []})
    with pytest.raises(interpreter.InterpretError):
        interpreter.interpret("Mándale 200 mil pesos a mi mamá")
