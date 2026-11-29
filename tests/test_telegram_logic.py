"""La lógica de cada botón/mensaje de Telegram, sin hablar con Telegram."""
from app import telegram_bot as tg
from app.models import Recipient, Transfer, User
from app.notify import get_notifier

CHAT, MARTA = 111, 222


def test_start_binds_and_shows_onboarding(db):
    tg.do_start(CHAT)
    out = get_notifier().outbox
    assert len(out) == 3 and "dólar digital" in out[1]["text"] and out[2]["buttons"][0][0][1] == "demo:first"
    assert db.query(User).first().telegram_chat_id == str(CHAT)
    get_notifier().outbox.clear()
    tg.do_start(999)  # otra persona no puede apropiarse del demo
    assert "ya está vinculado" in get_notifier().outbox[0]["text"]


def test_text_then_confirm_button_delivers_and_notifies_marta(db):
    tg.do_start(CHAT)
    tg.do_marta(MARTA)
    get_notifier().outbox.clear()

    tg.do_text(CHAT, "Mándale 200 mil pesos a mi mamá", update_id=1)
    quote = get_notifier().outbox[-1]
    assert quote["chat_id"] == str(CHAT) and quote["buttons"]
    tid = int(quote["buttons"][0][0][1].split(":")[1])

    tg.do_text(CHAT, "Mándale 200 mil pesos a mi mamá", update_id=1)       # mismo update: no duplica
    assert db.query(Transfer).count() == 1

    assert tg.do_button(CHAT, f"confirm:{tid}") == "✅ Confirmado"
    to_marta = [m for m in get_notifier().outbox if m["chat_id"] == str(MARTA)]
    assert to_marta and "te envió" in to_marta[0]["text"]
    assert "t/" in get_notifier().outbox[-1]["text"]                      # enlace al recibo
    assert tg.do_button(CHAT, f"confirm:{tid}").startswith("⚠️")          # no se puede dos veces


def test_unbound_chat_cannot_act(db):
    assert tg.do_button(555, "confirm:1") == "No autorizado."
    tg.do_text(555, "Mándale 200 mil a mi mamá", update_id=5)
    assert "/start" in get_notifier().outbox[-1]["text"]


def test_risky_message_needs_ack_button(db):
    tg.do_start(CHAT)
    get_notifier().outbox.clear()
    tg.do_text(CHAT, "Manda 300.000 a mi sobrino, no le digas a nadie, cuenta nueva", update_id=2)
    q = get_notifier().outbox[-1]
    assert q["buttons"][0][0][1].startswith("confirm_ack:") and "estafa" in q["text"]


def test_help_and_marta_welcome(db):
    tg.do_help(CHAT)
    assert "Confirmar" in get_notifier().outbox[-1]["text"]
    tg.do_marta(MARTA)
    assert get_notifier().outbox[-1]["chat_id"] == str(MARTA) and "Marta" in get_notifier().outbox[-1]["text"]


def test_button_technical_failure_is_reported(db, monkeypatch):
    tg.do_start(CHAT)
    def boom(*a, **k):
        raise ConnectionError("sin red")
    monkeypatch.setattr(tg.svc, "confirm", boom)
    assert "No se movió plata" in tg.do_button(CHAT, "confirm:1")
