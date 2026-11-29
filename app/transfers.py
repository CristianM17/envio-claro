"""Servicio de envíos: máquina de estados  draft → awaiting_confirmation → executing → delivered
(o blocked / cancelled / failed). La IA interpreta y explica; aquí decide el código y confirma la persona."""
import hashlib
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app import audit, explainer, interpreter, quoter, risk, swaps, texts
from app.adapters import get_adapter
from app.adapters.base import ExecResult
from app.config import settings
from app.models import AuditLog, Recipient, Transfer, TransferStep, User
from app.notify import get_notifier

UTC = timezone.utc
MAX_SLIPPAGE = Decimal("0.01")  # 1% frente a la cotización mostrada; si se pasa, se cancela el paso
ACTIVE = ("executing", "delivered")


class TransferError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _link(t: Transfer) -> str:
    return f"{settings.public_base_url.rstrip('/')}/t/{t.public_token}"


def sim_address(alias: str) -> str:
    return "0x" + hashlib.sha256(alias.lower().encode()).hexdigest()[:40]


# ---------------------------------------------------------------- 1. interpretar

def _resolve_recipient(db: Session, user: User, intent: interpreter.TransferIntent, text: str) -> Recipient:
    recs = db.query(Recipient).filter_by(user_id=user.id).all()
    low = text.lower()
    for r in recs:  # primero: ¿menciona a alguien que ya conocemos (por nombre o por relación)?
        words = [r.alias.lower(), *[k.lower() for k in r.keywords]]
        if any(re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", low) for w in words):
            return r
    if intent.recipient_text:
        wanted = intent.recipient_text.strip().lower()
        for r in recs:
            if r.alias.lower() == wanted:
                return r
        alias = intent.recipient_text.strip().title()
        new = Recipient(user_id=user.id, alias=alias, country="AR", keywords=[], verified=False,
                        wallet_address=sim_address(alias))
        db.add(new)
        db.flush()
        return new
    raise TransferError("no_recipient", "¿A quién se lo envío? Dime el nombre o la relación, por ejemplo: «a mi mamá».")


def parse_request(db: Session, user: User, text: str, idempotency_key: str | None = None) -> Transfer:
    key = idempotency_key or uuid.uuid4().hex
    existing = db.query(Transfer).filter_by(idempotency_key=key).first()
    if existing:  # reintento del mismo mensaje: no se crea otro envío
        return existing
    known = [r.alias for r in db.query(Recipient).filter_by(user_id=user.id)]
    try:
        intent = interpreter.interpret(text, known)
    except interpreter.InterpretError as e:
        raise TransferError("not_understood", str(e))
    recipient = _resolve_recipient(db, user, intent, text)
    t = Transfer(user_id=user.id, recipient_id=recipient.id, dest_token=intent.dest_token, status="draft",
                 raw_text=text, intent=intent.to_dict(), idempotency_key=key, public_token=secrets.token_urlsafe(9))
    db.add(t)
    db.flush()
    audit.append(db, user.id, "user", "request_received", {"transfer_id": t.id, "text": text})
    audit.append(db, user.id, "assistant", "intent_parsed", {"transfer_id": t.id, "intent": t.intent,
                                                            "recipient": recipient.alias})
    db.commit()
    return t


# ---------------------------------------------------------------- 2. cotizar y revisar riesgo

def _risk_context(db: Session, t: Transfer, now: datetime) -> risk.RiskContext:
    recipient = db.get(Recipient, t.recipient_id)
    window_start = now - timedelta(hours=24)
    rows = [r for r in db.query(Transfer).filter(Transfer.user_id == t.user_id, Transfer.id != t.id).all()
            if r.status in ACTIVE]
    ts = lambda r: _utc(r.confirmed_at or r.created_at)  # noqa: E731
    return risk.RiskContext(
        now=now, recipient_id=recipient.id, recipient_verified=recipient.verified,
        signals=set(t.intent.get("signals", [])), source_amount=t.source_amount, usd_equiv=t.usd_equiv,
        spent_today_usd=sum((r.usd_equiv for r in rows if ts(r) >= window_start), Decimal(0)),
        past_usd_to_recipient=[r.usd_equiv for r in rows if r.recipient_id == recipient.id and r.status == "delivered"],
        recent_sends=[risk.RecentSend(r.recipient_id, r.source_amount, ts(r)) for r in rows])


def quote_and_check(db: Session, t: Transfer, now: datetime | None = None) -> Transfer:
    if t.status not in ("draft", "awaiting_confirmation"):
        raise TransferError("bad_state", f"No se puede cotizar un envío en estado {t.status}.")
    now = now or datetime.now(UTC)
    amount = Decimal(t.intent["amount"])
    try:
        colt = amount if t.intent["currency"] == "COP" else quoter.source_for_target_usd(amount, t.dest_token)
        comp = quoter.compare(colt, t.dest_token)
    except swaps.PoolLiquidityError as e:  # el pool real no puede con ese monto
        depth = f" (hoy tiene ≈ {texts.es_num(e.depth_usdt0, 0)} USDT0)" if e.depth_usdt0 else ""
        t.status, t.risk_level = "blocked", "high"
        t.risk_reasons = [f"el pool de liquidez no alcanza para este monto{depth}; prueba con uno menor"]
        audit.append(db, t.user_id, "system", "quote_failed", {"transfer_id": t.id, "reason": t.risk_reasons[0]})
        db.commit()
        return t
    t.source_amount, t.dest_amount_est = colt, comp.ours.received_dest
    t.usd_equiv, t.quote_snapshot = comp.fair_usd, comp.to_dict()
    audit.append(db, t.user_id, "system", "quoted", {
        "transfer_id": t.id, "source_amount": colt, "dest_token": t.dest_token, "dest_amount_est": t.dest_amount_est,
        "cost_usd": comp.ours.cost_usd, "price_source": comp.price_source, "price_as_of": comp.price_as_of})

    result = risk.evaluate(_risk_context(db, t, now))
    t.risk_level, t.risk_reasons = result.level, result.reasons
    t.status = "blocked" if result.hard_block else "awaiting_confirmation"
    audit.append(db, t.user_id, "risk", "risk_checked", {
        "transfer_id": t.id, "level": result.level, "reasons": result.reasons, "hard_block": result.hard_block})
    db.commit()
    return t


def present(db: Session, t: Transfer) -> None:
    """Manda a la persona la propuesta con sus botones."""
    user, recipient = db.get(User, t.user_id), db.get(Recipient, t.recipient_id)
    if not t.quote_snapshot:  # no hubo cotización (p. ej. el pool no tiene liquidez)
        get_notifier().send(user.telegram_chat_id, "🛑 No puedo cotizar este envío: " + "; ".join(t.risk_reasons))
        return
    text = texts.quote_message(user.name, recipient.alias, t.quote_snapshot, t.risk_level, t.risk_reasons,
                               t.status == "blocked", _link(t), get_adapter().label)
    buttons = None
    if t.status == "awaiting_confirmation":
        if t.risk_level == "low":
            buttons = [[("✅ Confirmar envío", f"confirm:{t.id}"), ("Cancelar", f"cancel:{t.id}")]]
        else:
            buttons = [[("⚠️ Entiendo el riesgo, enviar", f"confirm_ack:{t.id}")], [("Cancelar", f"cancel:{t.id}")]]
    get_notifier().send(user.telegram_chat_id, text, buttons)


def request_transfer(db: Session, user: User, text: str, idempotency_key: str | None = None,
                     notify: bool = True) -> Transfer:
    t = parse_request(db, user, text, idempotency_key)
    if t.status == "draft":
        quote_and_check(db, t)
        if notify:
            present(db, t)
    return t


# ---------------------------------------------------------------- 3. confirmar y ejecutar

def _get(db: Session, transfer_id: int) -> Transfer:
    t = db.get(Transfer, transfer_id)
    if not t:
        raise TransferError("not_found", "Ese envío no existe.")
    return t


def cancel(db: Session, transfer_id: int, via: str = "api") -> Transfer:
    t = _get(db, transfer_id)
    if t.status not in ("draft", "awaiting_confirmation", "blocked"):
        raise TransferError("bad_state", f"No se puede cancelar un envío en estado {t.status}.")
    t.status = "cancelled"
    t.summary = explainer.template(_facts(db, t))
    audit.append(db, t.user_id, "user", "cancelled", {"transfer_id": t.id, "via": via})
    db.commit()
    get_notifier().send(db.get(User, t.user_id).telegram_chat_id, f"❌ Cancelado. {t.summary}")
    return t


def confirm(db: Session, transfer_id: int, via: str = "api", acknowledge_risk: bool = False) -> Transfer:
    t = _get(db, transfer_id)
    if t.status != "awaiting_confirmation":
        raise TransferError("bad_state", f"Este envío está en estado «{t.status}» y no se puede confirmar.")
    if t.risk_level != "low" and not acknowledge_risk:
        raise TransferError("ack_required", "Hay advertencias de seguridad: confirma que entiendes el riesgo para enviar.")
    user, recipient = db.get(User, t.user_id), db.get(Recipient, t.recipient_id)
    t.status, t.confirmed_at, t.confirmed_via = "executing", datetime.now(UTC), via
    t.risk_ack = acknowledge_risk
    audit.append(db, user.id, "user", "confirmed", {"transfer_id": t.id, "via": via,
                                                    "acknowledged_risk": acknowledge_risk, "risk_level": t.risk_level})
    db.commit()
    get_notifier().send(user.telegram_chat_id, "⏳ Enviando… te aviso paso a paso.")
    _execute(db, t, user, recipient)
    return t


def _plan_steps(t: Transfer, recipient: Recipient) -> list[dict]:
    steps = [{"kind": "convert", "frm": "COLt", "to": "USDT0", "title": "Convertir pesos digitales (COLt) a dólares digitales (USDT0)"}]
    if t.dest_token == "ARGt":
        steps.append({"kind": "convert", "frm": "USDT0", "to": "ARGt", "title": "Convertir dólares digitales a pesos argentinos digitales (ARGt)"})
    steps.append({"kind": "send", "title": f"Enviar {t.dest_token} a la billetera de {recipient.alias}"})
    steps.append({"kind": "notify", "title": f"Avisar a {recipient.alias}"})
    return steps


def _execute(db: Session, t: Transfer, user: User, recipient: Recipient) -> None:
    adapter = get_adapter()
    plan = _plan_steps(t, recipient)
    rows = []
    for i, p in enumerate(plan, 1):
        row = TransferStep(transfer_id=t.id, seq=i, kind=p["kind"], title=p["title"],
                           idempotency_key=f"transfer{t.id}:{i}:{p['kind']}")
        db.add(row)
        rows.append(row)
    db.flush()

    token, amount, failed, note = "COLt", t.source_amount, False, ""
    for p, row in zip(plan, rows):
        if failed:
            row.status = "skipped"
            continue
        if p["kind"] == "convert":
            rate = Decimal(t.quote_snapshot["rates"][f"{p['frm']}>{p['to']}"])
            min_out = amount * rate * (1 - MAX_SLIPPAGE)  # la tasa cotizada ya incluye comisión e impacto de precio
            res = adapter.swap(p["frm"], p["to"], amount, min_out, row.idempotency_key)
            if res.ok:
                token, amount = p["to"], res.amount_out
        elif p["kind"] == "send":
            res = adapter.transfer(token, recipient.wallet_address, amount, row.idempotency_key)
            if res.ok:
                t.dest_amount = amount
        else:  # notify
            msg = texts.recipient_message(user.name, recipient.alias, t.dest_amount or amount, t.dest_token,
                                          Decimal(t.quote_snapshot["options"][0]["ars_equiv"]))
            get_notifier().send(recipient.telegram_chat_id, msg)
            res = ExecResult(True, "", "mensaje enviado a la receptora por Telegram" if recipient.telegram_chat_id
                             else "sin chat de la receptora: el mensaje quedó registrado (demo)")

        row.status = "done" if res.ok else "failed"
        row.tx_hash, row.detail, row.ts = res.tx_hash or None, res.detail, datetime.now(UTC)
        row.simulated = res.simulated if p["kind"] != "notify" else False
        audit.append(db, user.id, "system", "step_done" if res.ok else "step_failed", {
            "transfer_id": t.id, "seq": row.seq, "kind": row.kind, "tx_hash": row.tx_hash, "detail": res.detail,
            "mode": adapter.name, "idempotency_key": row.idempotency_key})
        db.commit()
        if not res.ok and p["kind"] != "notify":
            failed = True
            note = ("No se movió tu plata." if token == "COLt" else
                    f"Tu plata no se perdió: quedó como {token} en tu billetera.") + f" Motivo: {res.detail}."
        if p["kind"] == "notify" and not res.ok:
            pass  # un fallo al avisar no revierte un envío ya entregado

    t.status = "failed" if failed else "delivered"
    facts = _facts(db, t, failure_note=note)
    t.summary = explainer.explain(facts)
    audit.append(db, user.id, "system", "delivered" if not failed else "failed", {
        "transfer_id": t.id, "dest_amount": t.dest_amount, "summary": t.summary, "mode": adapter.name})
    db.commit()
    get_notifier().send(user.telegram_chat_id, texts.delivered_message(t.summary, _link(t)))


def _facts(db: Session, t: Transfer, failure_note: str = "") -> dict:
    recipient = db.get(Recipient, t.recipient_id)
    ours = (t.quote_snapshot or {}).get("options", [{}])[0]
    return {
        "status": t.status, "recipient": recipient.alias, "sent": texts.money(t.source_amount, "COLt"),
        "received": texts.money(t.dest_amount, t.dest_token) if t.dest_amount else "—",
        "cost": f"{texts.es_num(Decimal(ours.get('cost_usd', 0)))} USD",
        "cost_pct": f"{texts.es_num(Decimal(ours.get('cost_pct', 0)))}%",
        "warnings": "; ".join(t.risk_reasons) if t.risk_level != "low" else "",
        "mode": get_adapter().label, "failure_note": failure_note}


# ---------------------------------------------------------------- 4. recibo

def receipt(db: Session, t: Transfer) -> dict:
    user, recipient = db.get(User, t.user_id), db.get(Recipient, t.recipient_id)
    entries = [r for r in db.query(AuditLog).order_by(AuditLog.id) if r.payload.get("transfer_id") == t.id]
    ok, broken = audit.verify(db)
    return {"transfer": t, "sender": user, "recipient": recipient, "steps": t.steps, "audit": entries,
            "chain_ok": ok, "first_broken_id": broken, "comparison": t.quote_snapshot, "mode": get_adapter().name, "mode_label": get_adapter().label,
            "explorer": settings.explorer_tx_url,
            "link": _link(t)}
