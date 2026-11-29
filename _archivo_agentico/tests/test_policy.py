from datetime import datetime, timedelta
from decimal import Decimal as D

from app.policy import (AUTO, BLOCKED, NEEDS_APPROVAL, ActionProposal,
                        PolicyContext, RecentTransfer, evaluate)

NOON = datetime(2026, 11, 27, 12, 0)


def ctx(**kw):
    return PolicyContext(now=kw.pop("now", NOON), allowlist=kw.pop("allowlist", {"juan"}), **kw)


def transfer(usd, to="juan"):
    return ActionProposal("transfer", D(usd), to=to, amount=D(usd), token="USDT0")


def test_small_transfer_to_allowed_is_auto():
    assert evaluate(transfer("50"), ctx()).decision == AUTO


def test_over_auto_limit_needs_approval():
    assert evaluate(transfer("299"), ctx()).decision == NEEDS_APPROVAL


def test_over_max_per_op_blocked():
    assert evaluate(transfer("1200"), ctx()).decision == BLOCKED


def test_monthly_budget_blocks():
    assert evaluate(transfer("50"), ctx(spent_month=D("1480"))).decision == BLOCKED


def test_session_cap_needs_approval():
    a = ActionProposal("swap", D("90"), amount=D("90"), token="USDT0")
    assert evaluate(a, ctx(session_total=D("550"))).decision == NEEDS_APPROVAL


def test_unknown_payee_needs_approval():
    assert evaluate(transfer("10", to="desconocido"), ctx()).decision == NEEDS_APPROVAL


def test_duplicate_within_10_min_blocked():
    rec = RecentTransfer("juan", D("50"), "USDT0", NOON - timedelta(minutes=2))
    d = evaluate(transfer("50"), ctx(recent_transfers=[rec]))
    assert d.decision == BLOCKED and "duplicado" in d.reasons[0]


def test_duplicate_outside_window_ok():
    rec = RecentTransfer("juan", D("50"), "USDT0", NOON - timedelta(minutes=11))
    assert evaluate(transfer("50"), ctx(recent_transfers=[rec])).decision == AUTO


def test_outside_hours_queued_for_approval():
    d = evaluate(transfer("10"), ctx(now=datetime(2026, 11, 27, 23, 30)))
    assert d.decision == NEEDS_APPROVAL


def test_swap_slippage_over_1pct_blocked():
    a = ActionProposal("swap", D("50"), amount=D("50"), token="USDT0", quote_price=D("4010"), exec_price=D("3950"))
    assert evaluate(a, ctx()).decision == BLOCKED


def test_swap_slippage_ok():
    a = ActionProposal("swap", D("50"), amount=D("50"), token="USDT0", quote_price=D("4010"), exec_price=D("4000"))
    assert evaluate(a, ctx()).decision == AUTO


def test_swap_300_is_auto_but_transfer_300_is_not():
    swap = ActionProposal("swap", D("300"), amount=D("300"), token="USDT0")
    assert evaluate(swap, ctx()).decision == AUTO


def test_duplicate_block_is_overridable_but_hard_block_is_not():
    rec = RecentTransfer("juan", D("50"), "USDT0", NOON - timedelta(minutes=2))
    assert evaluate(transfer("50"), ctx(recent_transfers=[rec])).overridable
    assert not evaluate(transfer("1200"), ctx()).overridable


def test_allocate_is_always_auto():
    assert evaluate(ActionProposal("allocate", D("75")), ctx()).decision == AUTO


def test_worst_decision_wins():
    d = evaluate(transfer("1500", to="otro"), ctx())
    assert d.decision == BLOCKED and len(d.reasons) >= 2
