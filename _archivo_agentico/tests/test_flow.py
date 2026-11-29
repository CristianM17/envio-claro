from decimal import Decimal as D

import pytest

from app import audit, orchestrator as orch
from app.adapters import get_adapter
from app.models import Action, AuditLog, Pocket
from app.notify import get_notifier


def test_full_demo_flow_with_approval(db, user):
    plan = orch.simulate_income(db, user, "USDT0", D("500"))
    by_type = {(a.type, a.params.get("pocket")): a for a in plan.actions}

    assert [a.type for a in plan.actions] == ["allocate", "swap", "transfer", "allocate"]
    assert plan.actions[0].amount == D("75.00") and plan.actions[0].exec_status == "done"
    assert plan.actions[1].policy_decision == "auto" and plan.actions[1].exec_status == "done"
    rent = plan.actions[2]
    assert rent.policy_decision == "needs_approval" and rent.exec_status == "pending"
    assert plan.status == "awaiting_approval"
    # El mensaje con botones salió por el notificador
    assert any(m["action_id"] == rent.id for m in get_notifier().outbox)

    orch.approve_action(db, rent.id, via="test")
    db.refresh(plan)
    assert rent.exec_status == "done" and rent.tx_hash.startswith("0xsim")
    assert plan.status == "done" and "Pagué" in plan.summary
    assert get_adapter().get_balances("x")["COLt"] == D("3000")  # 300*4010 - 1.200.000
    ahorro = db.query(Pocket).filter_by(name="ahorro").one()
    assert ahorro.balance == D("125.00")
    assert audit.verify(db) == (True, None)


def test_reject_skips_execution(db, user):
    plan = orch.simulate_income(db, user, "USDT0", D("500"))
    rent = plan.actions[2]
    orch.reject_action(db, rent.id)
    assert rent.exec_status == "skipped" and plan.status == "done"
    assert get_adapter().get_balances("x")["COLt"] == D("1203000")


def test_guardian_blocks_duplicate_rent_and_allows_override(db, user):
    p1 = orch.simulate_income(db, user, "USDT0", D("500"))
    orch.approve_action(db, p1.actions[2].id)
    p2 = orch.simulate_income(db, user, "USDT0", D("500"))
    dup = p2.actions[2]
    assert dup.policy_decision == "blocked" and dup.approval_status == "pending"
    assert any("repetido" in m["text"] for m in get_notifier().outbox)
    assert dup.exec_status == "pending"  # no se ejecutó
    orch.approve_action(db, dup.id)  # "sí era intencional"
    assert dup.exec_status == "done"
    events = [r.event for r in db.query(AuditLog)]
    assert "alert_duplicate" in events


def test_hard_block_cannot_be_approved(db, user):
    plan = orch.simulate_income(db, user, "USDT0", D("500"))
    action = plan.actions[2]
    action.policy_decision, action.approval_status = "blocked", "n/a"
    db.commit()
    with pytest.raises(orch.OrchestratorError):
        orch.approve_action(db, action.id)


def test_approve_twice_fails_and_idempotency_key_is_unique(db, user):
    plan = orch.simulate_income(db, user, "USDT0", D("500"))
    rent = plan.actions[2]
    orch.approve_action(db, rent.id)
    with pytest.raises(orch.OrchestratorError):
        orch.approve_action(db, rent.id)
    keys = [a.idempotency_key for a in db.query(Action)]
    assert len(keys) == len(set(keys))


def test_invalid_llm_plan_falls_back(db, user, monkeypatch):
    from app import agent
    bad = agent.PlanProposal("x", [agent.ProposedAction("transfer", "COLt", D("5"), to_payee="Hacker")], "llm")
    monkeypatch.setattr(agent, "propose_plan", lambda *a, **k: bad)
    plan = orch.simulate_income(db, user, "USDT0", D("500"))
    assert all(a.params.get("payee") in (None, "Juan") for a in plan.actions)
    assert "plan_rejected_invalid" in [r.event for r in db.query(AuditLog)]


def test_plan_spending_more_than_income_is_rejected(db, user, monkeypatch):
    from app import agent
    bad = agent.PlanProposal("x", [agent.ProposedAction("swap", "USDT0", D("900"), to_token="COLt")], "llm")
    monkeypatch.setattr(agent, "propose_plan", lambda *a, **k: bad)
    plan = orch.simulate_income(db, user, "USDT0", D("500"))
    assert sum(a.amount for a in plan.actions if a.type == "swap") <= D("500")
