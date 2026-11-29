import csv
import io
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import logging

from app import audit, llm, texts
from app import transfers as svc
from app.adapters import get_adapter
from app.belo_price import prices
from app.config import settings
from app.db import SessionLocal, get_db, init_db
from app.models import AuditLog, Recipient, Transfer, User
from app.seed import seed_demo
from app.telegram_bot import STATE as TELEGRAM_STATE
from app.telegram_bot import start_telegram


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed_demo(db)
    prices.pair("USDT/COLt")  # precalienta la cotización de Belo (y deja ver si hay red)
    stop = start_telegram()  # no hace nada si no hay TELEGRAM_BOT_TOKEN
    yield
    stop()


logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
# httpx registra cada URL en INFO, y la de Telegram lleva el token del bot: nunca debe salir en el log
for _noisy in ("httpx", "httpcore", "telegram.ext"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)
app = FastAPI(title="Envío claro · Plata sin fronteras", version="0.2.0", lifespan=lifespan)
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
templates.env.filters["es_num"] = lambda v, d=2: texts.es_num(Decimal(v), d)
templates.env.filters["money"] = lambda v, token: texts.money(Decimal(v), token)


def current_user(db: Session = Depends(get_db)) -> User:
    """MVP de un solo usuario (Andrés). La autenticación queda fuera del alcance."""
    return db.query(User).first()


class ParseIn(BaseModel):
    text: str = Field(min_length=3)
    idempotency_key: str | None = None


class ConfirmIn(BaseModel):
    acknowledge_risk: bool = False


_HTTP = {"not_found": 404, "not_understood": 422, "no_recipient": 422}


def _wrap(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except svc.TransferError as e:
        raise HTTPException(_HTTP.get(e.code, 409), {"code": e.code, "message": e.message})


def transfer_out(t: Transfer, db: Session) -> dict:
    recipient = db.get(Recipient, t.recipient_id)
    return {
        "id": t.id, "status": t.status, "recipient": recipient.alias, "raw_text": t.raw_text, "intent": t.intent,
        "source": {"token": t.source_token, "amount": str(t.source_amount)},
        "dest": {"token": t.dest_token, "estimated": str(t.dest_amount_est) if t.dest_amount_est is not None else None,
                 "received": str(t.dest_amount) if t.dest_amount is not None else None},
        "risk": {"level": t.risk_level, "reasons": t.risk_reasons, "acknowledged": t.risk_ack},
        "comparison": t.quote_snapshot, "summary": t.summary, "mode": get_adapter().name,
        "steps": [{"seq": s.seq, "kind": s.kind, "title": s.title, "status": s.status, "tx_hash": s.tx_hash,
                   "detail": s.detail, "simulated": s.simulated, "ts": s.ts.isoformat() if s.ts else None}
                  for s in t.steps],
        "receipt_url": f"{settings.public_base_url.rstrip('/')}/t/{t.public_token}"}


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/docs")


@app.get("/health")
def health():
    return {"ok": True, "adapter": get_adapter().name, "price_source": prices.source, "price_as_of": prices.as_of,
            "llm": llm.provider(), "telegram": TELEGRAM_STATE,
            "chain": _chain_status()}


def _chain_status():
    a = get_adapter()
    if not hasattr(a, "status"):
        return None
    try:
        return a.status()
    except Exception as e:
        return {"error": str(e)[:120]}


# ---------------------------------------------------------------- envíos

@app.post("/transfers/parse", status_code=201)
def parse(body: ParseIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Texto libre -> envío estructurado (aún sin cotizar)."""
    return transfer_out(_wrap(svc.parse_request, db, user, body.text, body.idempotency_key), db)


@app.post("/transfers/{transfer_id}/quote")
def quote(transfer_id: int, db: Session = Depends(get_db)):
    """Compara caminos, revisa el riesgo y deja el envío listo para confirmar."""
    t = _wrap(svc._get, db, transfer_id)
    return transfer_out(_wrap(svc.quote_and_check, db, t), db)


@app.post("/transfers/{transfer_id}/confirm")
def confirm(transfer_id: int, body: ConfirmIn | None = None, db: Session = Depends(get_db)):
    ack = body.acknowledge_risk if body else False
    return transfer_out(_wrap(svc.confirm, db, transfer_id, "api", ack), db)


@app.post("/transfers/{transfer_id}/cancel")
def cancel(transfer_id: int, db: Session = Depends(get_db)):
    return transfer_out(_wrap(svc.cancel, db, transfer_id, "api"), db)


@app.get("/transfers/{transfer_id}")
def get_transfer(transfer_id: int, db: Session = Depends(get_db)):
    return transfer_out(_wrap(svc._get, db, transfer_id), db)


@app.get("/transfers/{transfer_id}/receipt")
def get_receipt(transfer_id: int, db: Session = Depends(get_db)):
    t = _wrap(svc._get, db, transfer_id)
    r = svc.receipt(db, t)
    return {**transfer_out(t, db), "chain_ok": r["chain_ok"], "first_broken_id": r["first_broken_id"],
            "audit": [{"id": a.id, "ts": a.ts.isoformat(), "actor": a.actor, "event": a.event, "payload": a.payload,
                       "hash_prev": a.hash_prev, "hash": a.hash} for a in r["audit"]]}


@app.get("/t/{public_token}", response_class=HTMLResponse)
def receipt_page(public_token: str, request: Request, db: Session = Depends(get_db)):
    """Página pública de seguimiento y recibo (el enlace que manda el bot)."""
    t = db.query(Transfer).filter_by(public_token=public_token).first()
    if not t:
        raise HTTPException(404, "Recibo no encontrado")
    return templates.TemplateResponse(request, "receipt.html", svc.receipt(db, t))


# ---------------------------------------------------------------- bitácora y cotización

@app.get("/audit")
def get_audit(db: Session = Depends(get_db)):
    ok, broken = audit.verify(db)
    rows = db.query(AuditLog).order_by(AuditLog.id).all()
    return {"chain_ok": ok, "first_broken_id": broken,
            "entries": [{"id": r.id, "ts": r.ts.isoformat(), "actor": r.actor, "event": r.event,
                         "payload": r.payload, "hash_prev": r.hash_prev, "hash": r.hash} for r in rows]}


@app.get("/audit/export")
def export_audit(db: Session = Depends(get_db)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "ts", "actor", "event", "payload", "hash_prev", "hash"])
    for r in db.query(AuditLog).order_by(AuditLog.id):
        w.writerow([r.id, r.ts.isoformat(), r.actor, r.event, r.payload, r.hash_prev, r.hash])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=bitacora.csv"})


@app.get("/quote")
def quote_pair(pair: str = "USDT/COLt"):
    """Pasa la cotización pública de Belo (bid, ask y mid)."""
    p = prices.pair(pair.replace("USDT0", "USDT"))
    if not p:
        raise HTTPException(404, f"Par no disponible: {pair}")
    return {"pair": pair, "bid": str(p.bid), "ask": str(p.ask), "mid": str(p.mid),
            "source": prices.source, "as_of": prices.as_of}
