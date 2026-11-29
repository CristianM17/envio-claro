from decimal import Decimal as D

import pytest

from app import audit, transfers as svc
from app.adapters import get_adapter
from app.models import AuditLog, Recipient
from app.notify import get_notifier

TEXT = "Mándale 200 mil pesos a mi mamá en Argentina"


def test_happy_path_usdt0(db, user):
    t = svc.request_transfer(db, user, TEXT)
    assert t.status == "awaiting_confirmation" and t.risk_level == "low"
    assert t.source_amount == D(200000) and t.dest_amount_est > 0
    sent = get_notifier().outbox[-1]
    assert sent["buttons"][0][0][1] == f"confirm:{t.id}"            # botones de confirmación
    assert "Comparación" in sent["text"] and "(estimación)" in sent["text"] and "Remesadora" in sent["text"]

    svc.confirm(db, t.id, via="test")
    assert t.status == "delivered" and t.dest_amount > 0
    assert [s.kind for s in t.steps] == ["convert", "send", "notify"]
    assert all(s.status == "done" for s in t.steps)
    assert t.steps[0].tx_hash.startswith("0xsim") and len(t.steps[1].tx_hash) == 66
    marta = db.query(Recipient).filter_by(alias="Marta").one()
    assert get_adapter().get_balances(marta.wallet_address)["USDT0"] == t.dest_amount
    assert get_adapter().get_balances(user.wallet_address)["COLt"] == D(5000000) - D(200000)
    assert "Enviaste" in t.summary and "SIMULADO" in t.summary
    assert audit.verify(db) == (True, None)


def test_dest_argt_does_two_swaps(db, user):
    t = svc.request_transfer(db, user, "Mándale 100 mil pesos a mi mamá en pesos argentinos")
    svc.confirm(db, t.id)
    assert [s.kind for s in t.steps] == ["convert", "convert", "send", "notify"]
    assert t.dest_token == "ARGt" and t.status == "delivered"


def test_receive_in_usd_mode(db, user):
    t = svc.request_transfer(db, user, "Quiero que a Marta le lleguen 50 dólares")
    assert abs(t.dest_amount_est - D(50)) < D("0.5")


def test_duplicate_is_flagged_and_needs_ack(db, user):
    svc.confirm(db, svc.request_transfer(db, user, TEXT).id)
    t2 = svc.request_transfer(db, user, TEXT)
    assert t2.risk_level == "high" and "repetido" in t2.risk_reasons[0]
    with pytest.raises(svc.TransferError) as e:
        svc.confirm(db, t2.id)
    assert e.value.code == "ack_required"
    svc.confirm(db, t2.id, acknowledge_risk=True)  # "sí era intencional"
    assert t2.status == "delivered" and t2.risk_ack


def test_scam_scenario_stops_and_explains(db, user):
    t = svc.request_transfer(db, user, "Manda 300.000 a mi sobrino, es urgente, no le digas a nadie, cambió de cuenta")
    assert t.risk_level == "high" and t.status == "awaiting_confirmation"
    assert any("secreto" in r for r in t.risk_reasons)
    with pytest.raises(svc.TransferError):
        svc.confirm(db, t.id)
    assert get_adapter().get_balances(user.wallet_address)["COLt"] == D(5000000)  # no se movió nada
    svc.cancel(db, t.id)
    assert t.status == "cancelled"


def test_limit_blocks_and_cannot_be_confirmed(db, user):
    t = svc.request_transfer(db, user, "Mándale 6 millones de pesos a mi mamá")
    assert t.status == "blocked"
    with pytest.raises(svc.TransferError):
        svc.confirm(db, t.id, acknowledge_risk=True)


def test_slippage_cancels_conversion_and_reports_nothing_moved(db, user):
    get_adapter().extra_slippage = D("0.05")  # el pool se mueve 5% entre la cotización y la ejecución
    t = svc.request_transfer(db, user, TEXT)
    svc.confirm(db, t.id)
    assert t.status == "failed"
    assert [s.status for s in t.steps] == ["failed", "skipped", "skipped"]
    assert "No se movió tu plata" in t.summary
    assert get_adapter().get_balances(user.wallet_address)["COLt"] == D(5000000)


def test_insufficient_balance_fails_cleanly(db, user):
    get_adapter().balances[user.wallet_address]["COLt"] = D(100)
    t = svc.request_transfer(db, user, "Mándale 200 mil a mi mamá")
    svc.confirm(db, t.id)
    assert t.status == "failed"


def test_cannot_confirm_twice_and_idempotent_request(db, user):
    t = svc.request_transfer(db, user, TEXT, idempotency_key="tg:1")
    again = svc.request_transfer(db, user, TEXT, idempotency_key="tg:1")
    assert again.id == t.id
    svc.confirm(db, t.id)
    with pytest.raises(svc.TransferError):
        svc.confirm(db, t.id)
    assert db.query(AuditLog).filter(AuditLog.event == "confirmed").count() == 1


def test_not_understood(db, user):
    with pytest.raises(svc.TransferError) as e:
        svc.request_transfer(db, user, "hola cómo estás")
    assert e.value.code == "not_understood"
