"""Orquestador: une agente, guardián, política, aprobación, adaptador y bitácora.
El LLM solo propone; aquí se decide y se ejecuta (y solo si la política y el humano lo permiten)."""
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app import agent, audit, guardian
from app.adapters import get_adapter
from app.config import settings
from app.models import Action, Budget, IncomeEvent, Payee, Plan, Pocket, Rule, User
from app.notify import get_notifier
from app.policy import (AUTO, BLOCKED, NEEDS_APPROVAL, ActionProposal, PolicyConfig,
                        PolicyContext, RecentTransfer, evaluate)

TZ = ZoneInfo("America/Bogota")
UTC = timezone.utc
STABLES = {"USDT0", "USDT", "USDC"}


class OrchestratorError(Exception):
    pass


# ---------------------------------------------------------------- utilidades

def _cfg() -> PolicyConfig:
    if settings.enforce_schedule:
        return PolicyConfig()
    return PolicyConfig(open_time=time(0, 0), close_time=time(23, 59, 59))


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _usd(token: str, amount: Decimal, adapter) -> Decimal:
    if token in STABLES:
        return amount
    return amount / adapter.get_quote("USDT0", token).price


def _money(x) -> str:
    return f"{Decimal(x):,.2f}"


def _monthly_budget(db: Session, user: User) -> Budget:
    b = db.query(Budget).filter_by(user_id=user.id, period="month").first()
    if not b:
        b = Budget(user_id=user.id, period="month", limit_amount=Decimal("1500"), token="USDT0", spent=Decimal("0"))
        db.add(b)
        db.flush()
    return b


def _recent_transfers(db: Session, user: User) -> list[RecentTransfer]:
    """Pagos recientes que cuentan para detectar duplicados: ejecutados o esperando aprobación."""
    rows = (db.query(Action).join(Plan).filter(Plan.user_id == user.id, Action.type == "transfer")
            .order_by(Action.id.desc()).limit(50).all())
    return [RecentTransfer(r.params.get("to"), r.amount, r.token, _utc(r.approved_at or r.created_at))
            for r in rows if r.exec_status == "done" or r.approval_status == "pending"]


def _past_usd(db: Session, user: User, address: str) -> list[Decimal]:
    rows = (db.query(Action).join(Plan).filter(Plan.user_id == user.id, Action.type == "transfer",
                                               Action.exec_status == "done").all())
    return [r.usd_value for r in rows if r.params.get("to") == address]


def _facts(a: Action) -> dict:
    p = a.params
    hour = None
    if a.approved_at and a.approved_via != "auto":
        hour = f"{a.approved_at.replace(tzinfo=UTC).astimezone(TZ):%I:%M %p}".lstrip("0")
    return {"type": a.type, "token": a.token, "amount": _money(a.amount), "pocket": p.get("pocket"),
            "to_token": p.get("to_token"), "payee": p.get("payee"), "price": p.get("price"),
            "reason": p.get("reason", ""), "decision": a.policy_decision, "reasons": a.policy_reasons,
            "approval": a.approval_status, "exec_status": a.exec_status, "approved_hour": hour,
            "detail": p.get("exec_detail")}


def _line(a: Action) -> str:
    p = a.params
    what = {"allocate": f"Apartar {_money(a.amount)} {a.token} → {p.get('pocket')}",
            "swap": f"Convertir {_money(a.amount)} {a.token} → {p.get('to_token')}",
            "transfer": f"Pagar {_money(a.amount)} {a.token} a {p.get('payee')}",
            "deposit": f"Depositar {_money(a.amount)} {a.token} en ahorro"}[a.type]
    tag = {AUTO: "se hace sola", NEEDS_APPROVAL: "necesita tu aprobación", BLOCKED: "bloqueada"}[a.policy_decision]
    return f"• {what} ({tag})"


# ---------------------------------------------------------------- flujo principal

def simulate_income(db: Session, user: User, token: str, amount: Decimal, now: datetime | None = None) -> Plan:
    adapter = get_adapter()
    if hasattr(adapter, "credit"):  # solo el SimAdapter "recibe" dinero de la nada
        adapter.credit(token, amount)
    return handle_income(db, user, token, amount, tx_hash="0xsim-income", now=now)


def handle_income(db: Session, user: User, token: str, amount: Decimal, tx_hash: str = "",
                  now: datetime | None = None) -> Plan:
    adapter, cfg, notifier = get_adapter(), _cfg(), get_notifier()
    now = now or datetime.now(TZ)

    income = IncomeEvent(user_id=user.id, token=token, amount=amount, tx_hash=tx_hash)
    db.add(income)
    db.flush()
    audit.append(db, user.id, "system", "income_detected", {"income_id": income.id, "token": token, "amount": amount})

    rules = [{"id": r.id, "kind": r.kind, "params": r.params, "source_text": r.source_text}
             for r in db.query(Rule).filter_by(user_id=user.id, active=True)]
    payees = {p.alias: p for p in db.query(Payee).filter_by(user_id=user.id)}
    tools = agent.ReadTools(adapter, user.wallet_address, rules)

    proposal = agent.propose_plan(token, amount, rules, tools)
    try:
        _validate(proposal, token, amount, payees)
    except ValueError as e:  # el LLM propuso algo inválido: se descarta y se usa el plan por reglas
        audit.append(db, user.id, "system", "plan_rejected_invalid", {"error": str(e), "source": proposal.source})
        proposal = agent.fallback_plan(token, amount, rules, tools)
        _validate(proposal, token, amount, payees)
    audit.append(db, user.id, "agent", "plan_proposed", {
        "source": proposal.source, "reasoning": proposal.reasoning,
        "actions": [vars(a) for a in proposal.actions]})

    plan = Plan(user_id=user.id, income_event_id=income.id, llm_reasoning=proposal.reasoning, status="proposed")
    db.add(plan)
    db.flush()

    allowlist = {p.address for p in payees.values() if p.allowlisted}
    budget = _monthly_budget(db, user)
    session_total = Decimal("0")
    for idx, pa in enumerate(proposal.actions):
        payee = payees.get(pa.to_payee) if pa.to_payee else None
        params = {"reason": pa.reason, "pocket": pa.pocket, "to_token": pa.to_token}
        quote_price = exec_price = None
        if pa.type == "transfer":
            params.update(to=payee.address, payee=payee.alias)
        elif pa.type == "swap":
            quote_price = exec_price = adapter.get_quote(pa.token, pa.to_token).price
            params.update(price=str(quote_price),
                          min_out=str(pa.amount * quote_price * (1 - cfg.max_slippage)))
        usd = _usd(pa.token, pa.amount, adapter)
        prop = ActionProposal(pa.type, usd, to=params.get("to"), amount=pa.amount, token=pa.token,
                              quote_price=quote_price, exec_price=exec_price)
        ctx = PolicyContext(now=now, allowlist=allowlist, spent_month=budget.spent,
                            session_total=session_total, recent_transfers=_recent_transfers(db, user))

        decision = evaluate(prop, ctx, cfg)
        alerts = guardian.check(prop, ctx, _past_usd(db, user, prop.to), cfg) if pa.type == "transfer" else []
        level, reasons = decision.decision, list(decision.reasons)
        for al in alerts:
            if al.severity == "approve" and level == AUTO:
                level = NEEDS_APPROVAL
            if al.message not in reasons:
                reasons.append(al.message)
        params["guardian"] = [al.message for al in alerts]

        approval = "n/a"
        if level == NEEDS_APPROVAL or (level == BLOCKED and decision.overridable):
            approval = "pending"
        action = Action(plan_id=plan.id, type=pa.type, params=params, amount=pa.amount, token=pa.token,
                        usd_value=usd, policy_decision=level, policy_reasons=reasons,
                        approval_status=approval, idempotency_key=f"income{income.id}:{idx}:{pa.type}",
                        exec_status="skipped" if level == BLOCKED and approval == "n/a" else "pending")
        db.add(action)
        db.flush()
        if level != BLOCKED and pa.type != "allocate":
            session_total += usd

        audit.append(db, user.id, "policy", "policy_decision", {
            "action_id": action.id, "type": pa.type, "amount": pa.amount, "token": pa.token,
            "decision": level, "reasons": reasons, "idempotency_key": action.idempotency_key})
        for al in alerts:
            audit.append(db, user.id, "guardian", f"alert_{al.kind}", {"action_id": action.id, "message": al.message})

    db.commit()
    db.refresh(plan)

    for action in plan.actions:  # solo se ejecuta lo que la política dejó en "auto"
        if action.policy_decision == AUTO:
            execute_action(db, action, user)

    lines = "\n".join(_line(a) for a in plan.actions)
    notifier.send(user.telegram_chat_id, f"Te llegaron {_money(amount)} {token}. Propongo:\n{lines}")
    for a in plan.actions:
        if a.approval_status == "pending":
            notifier.send(user.telegram_chat_id, _approval_text(a), action_id=a.id)
        elif a.policy_decision == BLOCKED:
            notifier.send(user.telegram_chat_id, f"🛑 Bloqueé {_line(a)[2:]}: {'; '.join(a.policy_reasons)}")
    _finalize(db, plan, user)
    return plan


def _validate(p: agent.PlanProposal, token: str, income: Decimal, payees: dict[str, Payee]) -> None:
    spent = Decimal("0")
    for a in p.actions:
        if a.type not in agent.ALLOWED_TYPES:
            raise ValueError(f"tipo no permitido: {a.type}")
        if a.amount <= 0:
            raise ValueError("monto no positivo")
        if a.type == "transfer" and a.to_payee not in payees:
            raise ValueError(f"destinatario desconocido: {a.to_payee}")
        if a.type == "swap" and not a.to_token:
            raise ValueError("swap sin token destino")
        if a.type == "allocate" and not a.pocket:
            raise ValueError("allocate sin bolsillo")
        if a.token == token and a.type != "transfer":
            spent += a.amount
    if spent > income:
        raise ValueError(f"el plan gasta {spent} y el ingreso es {income}")


def _approval_text(a: Action) -> str:
    p = a.params
    if a.policy_decision == BLOCKED:  # duplicado: el guardián explica
        return "🛡️ " + " ".join(p.get("guardian") or a.policy_reasons)
    return (f"¿Apruebas {_line(a)[2:].split(' (')[0].lower()}?\n"
            f"Motivo: {'; '.join(a.policy_reasons)}")


# ---------------------------------------------------------------- ejecución y aprobación

def execute_action(db: Session, action: Action, user: User) -> Action:
    """Ejecuta una acción SOLO si la política y la aprobación lo permiten. Idempotente."""
    if action.exec_status != "pending":
        return action
    allowed = (action.policy_decision == AUTO) or action.approval_status == "approved"
    if not allowed:
        return action

    adapter, p = get_adapter(), action.params
    key = action.idempotency_key
    if action.type == "allocate":
        pocket = db.query(Pocket).filter_by(user_id=user.id, name=p["pocket"]).first()
        pocket.balance += action.amount
        ok, tx, detail = True, None, f"bolsillo {p['pocket']}"
    else:
        if action.type == "transfer":
            res = adapter.transfer(action.token, p["to"], action.amount, key)
        elif action.type == "swap":
            res = adapter.swap(action.token, p["to_token"], action.amount, Decimal(p["min_out"]), key)
        else:
            res = adapter.deposit_savings(action.token, action.amount, key)
        ok, tx, detail = res.ok, res.tx_hash or None, res.detail
        if ok:
            _monthly_budget(db, user).spent += action.usd_value

    action.exec_status = "done" if ok else "failed"
    action.tx_hash = tx
    action.params = {**p, "exec_detail": detail}
    action.explanation = agent.describe_action(_facts(action))
    audit.append(db, user.id, "system", "executed" if ok else "execution_failed", {
        "action_id": action.id, "type": action.type, "amount": action.amount, "token": action.token,
        "tx_hash": tx, "detail": detail, "idempotency_key": key})
    db.commit()
    return action


def _get_pending(db: Session, action_id: int) -> tuple[Action, User]:
    action = db.get(Action, action_id)
    if not action:
        raise OrchestratorError("acción no existe")
    if action.approval_status != "pending":
        raise OrchestratorError(f"la acción no está pendiente (estado: {action.approval_status})")
    return action, db.get(User, action.plan.user_id)


def approve_action(db: Session, action_id: int, via: str = "api") -> Action:
    action, user = _get_pending(db, action_id)
    override = action.policy_decision == BLOCKED
    action.approval_status, action.approved_via = "approved", via
    action.approved_at = datetime.now(UTC)
    audit.append(db, user.id, "user", "approved", {"action_id": action.id, "via": via, "override_block": override})
    db.commit()
    execute_action(db, action, user)
    _finalize(db, action.plan, user)
    return action


def reject_action(db: Session, action_id: int, via: str = "api") -> Action:
    action, user = _get_pending(db, action_id)
    action.approval_status, action.approved_via, action.exec_status = "rejected", via, "skipped"
    action.approved_at = datetime.now(UTC)
    action.explanation = agent.describe_action(_facts(action))
    audit.append(db, user.id, "user", "rejected", {"action_id": action.id, "via": via})
    db.commit()
    _finalize(db, action.plan, user)
    return action


def _finalize(db: Session, plan: Plan, user: User) -> None:
    """Cuando ya no queda nada por decidir ni ejecutar, explica el lote en lenguaje simple."""
    if plan.status == "done":
        return
    if any(a.exec_status == "pending" for a in plan.actions):
        plan.status = "awaiting_approval"
        db.commit()
        return
    income = db.get(IncomeEvent, plan.income_event_id)
    savings = sum((a.amount for a in plan.actions if a.type == "allocate" and a.params.get("pocket") == "ahorro"
                   and a.exec_status == "done"), Decimal("0"))
    plan.summary = agent.explain_plan(f"{_money(income.amount)} {income.token}",
                                      [_facts(a) for a in plan.actions], f"{_money(savings)} {income.token}")
    plan.status = "done"
    audit.append(db, user.id, "agent", "plan_explained", {"plan_id": plan.id, "summary": plan.summary})
    db.commit()
    get_notifier().send(user.telegram_chat_id, plan.summary)
