from decimal import Decimal as D

import pytest

from app import interpreter as I


@pytest.mark.parametrize("text,amount,currency", [
    ("Mándale 200 mil pesos a mi mamá", "200000", "COP"),
    ("manda 1,5 millones a Marta", "1500000", "COP"),
    ("envía 200.000 a mi mamá", "200000", "COP"),
    ("quiero que le lleguen 100 dólares a Marta", "100", "USD"),
])
def test_parse_amount(text, amount, currency):
    assert I.parse_amount(text) == (D(amount), currency)


def test_no_amount_raises():
    with pytest.raises(I.InterpretError):
        I.fallback_interpret("mándale plata a mi mamá")


@pytest.mark.parametrize("text,who", [
    ("Mándale 200 mil pesos a mi mamá en Argentina", "mi mamá"),
    ("mándale 1,5 millones a mi tío Pedro", "Pedro"),
    ("pasa 50 mil a la doña Luz", "Luz"),
])
def test_recipient_extraction(text, who):
    assert I.fallback_interpret(text).recipient_text == who


def test_destination_token():
    assert I.fallback_interpret("manda 100 mil a Marta en pesos argentinos").dest_token == "ARGt"
    assert I.fallback_interpret("manda 100 mil a Marta").dest_token == "USDT0"


def test_pressure_signals_detected_by_keywords():
    i = I.fallback_interpret("Manda 300.000 a mi sobrino, es urgente, no le digas a nadie, cambió de cuenta")
    assert i.signals == {"urgency", "secrecy", "new_account"}
    assert I.fallback_interpret("Mándale 200 mil a mi mamá").signals == set()
