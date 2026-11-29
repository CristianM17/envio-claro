from datetime import datetime, timedelta
from decimal import Decimal as D

from app import risk

NOW = datetime(2026, 11, 28, 15, 0)


def ctx(**kw):
    base = dict(now=NOW, recipient_id=1, recipient_verified=True, source_amount=D(200000), usd_equiv=D(57))
    base.update(kw)
    return risk.RiskContext(**base)


def test_normal_is_low():
    r = risk.evaluate(ctx())
    assert r.level == "low" and not r.needs_ack and not r.hard_block


def test_new_recipient_is_medium():
    assert risk.evaluate(ctx(recipient_verified=False)).level == "medium"


def test_duplicate_is_high_but_confirmable():
    recent = [risk.RecentSend(1, D(200000), NOW - timedelta(minutes=2))]
    r = risk.evaluate(ctx(recent_sends=recent))
    assert r.level == "high" and r.needs_ack and "repetido" in r.reasons[0]


def test_duplicate_outside_window_ok():
    recent = [risk.RecentSend(1, D(200000), NOW - timedelta(minutes=11))]
    assert risk.evaluate(ctx(recent_sends=recent)).level == "low"


def test_scam_signals_are_high():
    for s in ("secrecy", "new_account", "authority"):
        assert risk.evaluate(ctx(signals={s})).level == "high"


def test_urgency_medium_if_known_high_if_new():
    assert risk.evaluate(ctx(signals={"urgency"})).level == "medium"
    assert risk.evaluate(ctx(signals={"urgency"}, recipient_verified=False)).level == "high"


def test_limits_are_hard_blocks():
    r = risk.evaluate(ctx(usd_equiv=D(1200)))
    assert r.hard_block and not r.needs_ack
    r = risk.evaluate(ctx(usd_equiv=D(600), spent_today_usd=D(1000)))
    assert r.hard_block


def test_odd_amount_is_medium():
    assert risk.evaluate(ctx(usd_equiv=D(400), past_usd_to_recipient=[D(50)])).level == "medium"
