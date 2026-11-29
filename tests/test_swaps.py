"""Cotización con el pool real de Curve (simulado aquí con dobles): fuente, respaldo y falta de liquidez."""
from decimal import Decimal as D

import pytest

from app import quoter, swaps
from app import transfers as svc
from app.config import settings
from app.curve import CurveUnavailable, PoolLiquidityError, curve


@pytest.fixture
def pool(monkeypatch):
    """Pool de mentira con impacto de precio: ~3.480 COLt por USDT0 y peor mientras más grande el monto."""
    monkeypatch.setattr(settings, "onchain_quotes", True)
    monkeypatch.setattr(curve, "_down_until", 0.0)

    def fake(frm, to, amount):
        if frm == "COLt":
            return (amount / D(3480)) * (1 - amount / D(40_000_000))
        return amount * D(1730)  # USDT0 -> ARGt
    monkeypatch.setattr(curve, "swap_out", fake)


def test_quote_uses_real_pool_when_available(pool):
    comp = quoter.compare(D(200000))
    assert "Curve" in comp.ours.source and comp.ours.live
    assert comp.ours.received_dest == D(200000) / D(3480) * (1 - D(200000) / D(40_000_000))
    assert comp.rates["COLt>USDT0"] < D(1) / D(3480)  # la tasa efectiva incluye el impacto de precio


def test_falls_back_to_belo_when_rpc_is_down(pool, monkeypatch):
    def down(*a):
        raise CurveUnavailable("rpc caído")
    monkeypatch.setattr(curve, "swap_out", down)
    q = swaps.swap_out("COLt", "USDT0", D(200000))
    assert q.source == "belo" and "Belo" in quoter.compare(D(200000)).ours.source


def test_bigger_amounts_get_worse_price_and_cost_shows_it(pool):
    small, big = quoter.compare(D(200000)), quoter.compare(D(2_000_000))
    assert big.ours.cost_pct > small.ours.cost_pct


def test_receive_in_usd_converges_with_nonlinear_pool(pool):
    colt = quoter.source_for_target_usd(D(100), "USDT0")
    got = quoter.compare(colt).ours.received_dest
    assert abs(got - D(100)) / D(100) < D("0.002")


def test_pool_without_liquidity_blocks_the_transfer(db, user, pool, monkeypatch):
    def broke(*a):
        raise PoolLiquidityError("sin liquidez", D(1136))
    monkeypatch.setattr(curve, "swap_out", broke)
    t = svc.request_transfer(db, user, "Mándale 9 millones de pesos a mi mamá")
    assert t.status == "blocked" and "no alcanza" in t.risk_reasons[0] and "1.136" in t.risk_reasons[0]
    with pytest.raises(svc.TransferError):
        svc.confirm(db, t.id, acknowledge_risk=True)


def test_execution_matches_quote_with_real_pool(db, user, pool):
    t = svc.request_transfer(db, user, "Mándale 200 mil pesos a mi mamá")
    quoted = t.dest_amount_est
    svc.confirm(db, t.id)
    assert t.status == "delivered" and abs(t.dest_amount - quoted) < D("0.000001")
