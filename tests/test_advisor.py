"""Asesor simulado: cifras deterministas, siempre rotulado y la persona decide."""
from decimal import Decimal

from app import advisor
from app import telegram_bot as tg
from app.models import AuditLog
from app.notify import get_notifier

CHAT = 111


def test_future_value_is_deterministic_decimal():
    assert advisor.future_value(Decimal("10"), Decimal("0"), 5) == Decimal("600.00")
    fv = advisor.future_value(Decimal("10"), Decimal("7"), 5)
    assert isinstance(fv, Decimal) and Decimal("700") < fv < Decimal("730")


def test_advisor_without_history_uses_labeled_example(db):
    tg.do_start(CHAT)
    tg.do_advisor(CHAT)
    msg = get_notifier().outbox[-1]
    assert "ejemplo" in msg["text"] and "hipotétic" in msg["text"] and "No es una recomendación" in msg["text"]
    assert any(d == "adv:no" for row in msg["buttons"] for _, d in row)


def test_advisor_uses_account_after_a_delivery(db):
    tg.do_start(CHAT)
    tg.do_text(CHAT, "Mándale 200 mil pesos a mi mamá", update_id=1)
    tid = int(get_notifier().outbox[-1]["buttons"][0][0][1].split(":")[1])
    tg.do_button(CHAT, f"confirm:{tid}")
    assert "/asesor" in get_notifier().outbox[-1]["text"]
    tg.do_advisor(CHAT)
    assert "Tu cuenta: 1 envío" in get_notifier().outbox[-1]["text"]


def test_choice_is_only_recorded_never_moves_money(db):
    tg.do_start(CHAT)
    assert tg.do_button(CHAT, "adv:save10") == "👌 Anotado"
    assert "no se movió plata" in get_notifier().outbox[-1]["text"]
    ev = db.query(AuditLog).filter_by(event="advisor_choice").one()
    assert ev.payload["simulated"] is True
    assert tg.do_button(CHAT, "adv:deep") == "🔍 Profundizando"
    assert tg.do_button(CHAT, "learn:estafas") == "📚"
    assert tg.do_button(999, "adv:save10") == "No autorizado."
