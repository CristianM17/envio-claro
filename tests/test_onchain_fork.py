"""Integración REAL contra el fork local de Anvil (contratos reales de Twin y Curve en Arbitrum).
Se omite sola si el fork no está encendido:  docker compose -f docker-compose.anvil.yml up -d
"""
from decimal import Decimal as D

import pytest

from app import adapters, transfers as svc
from app.config import settings
from app.curve import curve
from app.models import Recipient, TransferStep


@pytest.fixture
def fork(db, user, monkeypatch):
    try:
        from app.adapters.onchain import OnchainAdapter
        a = OnchainAdapter()
    except Exception as e:  # sin fork: no es un fallo del código
        pytest.skip(f"fork de Anvil no disponible ({str(e)[:60]})")
    if not a.is_fork:
        pytest.skip("el nodo no es un fork local")
    snap = a.w3.provider.make_request("evm_snapshot", [])["result"]
    monkeypatch.setattr(settings, "adapter", "onchain")
    monkeypatch.setattr(settings, "onchain_quotes", True)   # cotiza el pool real, igual que ejecuta
    monkeypatch.setattr(curve, "_down_until", 0.0)
    adapters._adapter = a
    user.wallet_address = a.wallet
    db.commit()
    a.fund_from_pool("COLt", D(1_000_000))
    a.start_colt = a.get_balances(a.wallet)["COLt"]   # saldo de partida (el fork puede traer fondos previos)
    yield a
    a.w3.provider.make_request("evm_revert", [snap])  # deja el fork como estaba


def test_real_swap_and_transfer_on_fork(db, user, fork):
    t = svc.request_transfer(db, user, "Mándale 200 mil pesos a mi mamá", notify=False)
    assert t.status == "awaiting_confirmation"
    colt_before = fork.get_balances(fork.wallet)["COLt"]
    svc.confirm(db, t.id, via="test")

    assert t.status == "delivered", t.summary
    steps = {s.kind: s for s in t.steps}
    for k in ("convert", "send"):
        assert steps[k].status == "done" and steps[k].simulated is False
        assert len(steps[k].tx_hash) == 66 and not steps[k].tx_hash.startswith("0xsim")
    marta = db.query(Recipient).filter_by(alias="Marta").one()
    on_chain = fork.get_balances(marta.wallet_address)["USDT0"]
    assert on_chain == t.dest_amount > 0                             # lo que dice el recibo es lo que hay en la cadena
    assert abs(t.dest_amount - t.dest_amount_est) / t.dest_amount_est < D("0.001")   # ejecutó lo cotizado
    assert fork.get_balances(fork.wallet)["COLt"] == colt_before - D(200000)
    assert "fork local" in t.summary


def test_pool_rejects_swap_below_min_out(db, user, fork):
    res = fork.swap("COLt", "USDT0", D(200000), D(100), "t:minout")     # pide 100 USDT0 por ≈ 57: imposible
    assert res.ok is False and "rechazó" in res.detail
    assert fork.get_balances(fork.wallet)["COLt"] == fork.start_colt     # no se movió nada


def test_insufficient_balance_and_idempotency(db, user, fork):
    assert fork.swap("COLt", "USDT0", fork.start_colt + D(1), D(0), "t:big").ok is False
    r1 = fork.swap("COLt", "USDT0", D(1000), D(0), "t:same")
    before = fork.get_balances(fork.wallet)["COLt"]
    r2 = fork.swap("COLt", "USDT0", D(1000), D(0), "t:same")             # mismo idem_key: no repite
    assert r1.ok and r2.tx_hash == r1.tx_hash and fork.get_balances(fork.wallet)["COLt"] == before


def test_argt_route_two_real_swaps(db, user, fork):
    t = svc.request_transfer(db, user, "Mándale 100 mil pesos a mi mamá en pesos argentinos", notify=False)
    svc.confirm(db, t.id)
    assert t.status == "delivered", t.summary
    assert [s.kind for s in db.query(TransferStep).filter_by(transfer_id=t.id).order_by(TransferStep.seq)] == \
        ["convert", "convert", "send", "notify"]
    marta = db.query(Recipient).filter_by(alias="Marta").one()
    assert fork.get_balances(marta.wallet_address)["ARGt"] == t.dest_amount
