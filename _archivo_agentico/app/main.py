import csv
import io
from contextlib import asynccontextmanager
from decimal import Decimal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import agent, audit, orchestrator
from app.adapters import get_adapter
from app.db import SessionLocal, get_db, init_db
from app.models import Action, AuditLog, Plan, Pocket, Rule, User
from app.seed import seed_demo
from app.telegram_bot import start_telegram


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed_demo(db)
    stop = start_telegram()  # no hace nada si no hay TELEGRAM_BOT_TOKEN
    yield
    stop()


app = FastAPI(title="Agente Freelancer · Belo", version="0.1.0", lifespan=lifespan)


def current_user(db: Session = Depends(get_db)) -> User:
    """MVP de un solo usuario (Laura). La autenticación queda fuera del alcance."""
    return db.query(User).first()


# ---------------------------------------------------------------- esquemas

class ParseIn(BaseModel):
    text: str = Field(min_length=3)


class RuleIn(BaseModel):
    kind: str
    params: dict
    source_text: str = ""


class IncomeIn(BaseModel):
    amount: Decimal = Field(gt=0)  # llega como texto o número JSON; se parsea directo a Decimal
    token: str = "USDT0"


def action_out(a: Action) -> dict:
    return {"id": a.id, "type": a.type, "token": a.token, "amount": str(a.amount), "usd_value": f"{a.usd_value:.2f}",
            "params": a.params, "policy_decision": a.policy_decision, "policy_reasons": a.policy_reasons,
            "approval_status": a.approval_status, "approved_via": a.approved_via,
            "approved_at": a.approved_at.isoformat() if a.approved_at else None,
            "exec_status": a.exec_status, "tx_hash": a.tx_hash, "idempotency_key": a.idempotency_key,
            "explanation": a.explanation}


def plan_out(p: Plan) -> dict:
    return {"id": p.id, "status": p.status, "reasoning": p.llm_reasoning, "summary": p.summary,
            "actions": [action_out(a) for a in p.actions]}


# ---------------------------------------------------------------- reglas

@app.post("/rules/parse")
def parse_rule(body: ParseIn):
    """Propuesta de regla estructurada (no se guarda hasta confirmar con POST /rules)."""
    try:
        return agent.parse_rule(body.text)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/rules", status_code=201)
def create_rule(body: RuleIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if body.kind not in agent.RULE_KINDS:
        raise HTTPException(422, f"kind debe ser uno de {agent.RULE_KINDS}")
    rule = Rule(user_id=user.id, kind=body.kind, params=body.params, source_text=body.source_text)
    db.add(rule)
    db.flush()
    audit.append(db, user.id, "user", "rule_confirmed", {"rule_id": rule.id, "kind": rule.kind, "params": rule.params})
    db.commit()
    return {"id": rule.id, "kind": rule.kind, "params": rule.params, "source_text": rule.source_text}


@app.get("/rules")
def list_rules(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.query(Rule).filter_by(user_id=user.id, active=True).order_by(Rule.id)
    return [{"id": r.id, "kind": r.kind, "params": r.params, "source_text": r.source_text} for r in rows]


# ---------------------------------------------------------------- demo, planes y aprobaciones

@app.post("/simulate/income", status_code=201)
def simulate_income(body: IncomeIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    plan = orchestrator.simulate_income(db, user, body.token, body.amount)
    return plan_out(plan)


@app.get("/plans/{plan_id}")
def get_plan(plan_id: int, db: Session = Depends(get_db)):
    plan = db.get(Plan, plan_id)
    if not plan:
        raise HTTPException(404, "plan no existe")
    return plan_out(plan)


def _decide(fn, action_id: int, db: Session):
    try:
        return action_out(fn(db, action_id, via="api"))
    except orchestrator.OrchestratorError as e:
        raise HTTPException(409, str(e))


@app.post("/actions/{action_id}/approve")
def approve(action_id: int, db: Session = Depends(get_db)):
    return _decide(orchestrator.approve_action, action_id, db)


@app.post("/actions/{action_id}/reject")
def reject(action_id: int, db: Session = Depends(get_db)):
    return _decide(orchestrator.reject_action, action_id, db)


# ---------------------------------------------------------------- bitácora, bolsillos, cotización

@app.get("/audit")
def get_audit(db: Session = Depends(get_db)):
    ok, broken = audit.verify(db)
    rows = db.query(AuditLog).order_by(AuditLog.id).all()
    return {"chain_ok": ok, "first_broken_id": broken,
            "entries": [{"id": r.id, "ts": r.ts.isoformat(), "actor": r.actor, "event": r.event,
                         "payload": r.payload, "hash_prev": r.hash_prev, "hash": r.hash} for r in rows]}


@app.get("/audit/export")
def export_audit(db: Session = Depends(get_db)):
    """Exportación CSV (el PDF queda para después)."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "ts", "actor", "event", "payload", "hash_prev", "hash"])
    for r in db.query(AuditLog).order_by(AuditLog.id):
        w.writerow([r.id, r.ts.isoformat(), r.actor, r.event, r.payload, r.hash_prev, r.hash])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=bitacora.csv"})


@app.get("/pockets")
def pockets(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.query(Pocket).filter_by(user_id=user.id).order_by(Pocket.id)
    return [{"name": p.name, "token": p.token, "balance": str(p.balance)} for p in rows]


@app.get("/quote")
def quote(pair: str = "USDT/COP"):
    base, _, quote_ = pair.partition("/")
    base = "USDT0" if base.upper() == "USDT" else base
    try:
        q = get_adapter().get_quote(base, quote_)
    except ValueError as e:
        raise HTTPException(404, str(e))
    return {"pair": pair, "price": str(q.price)}
