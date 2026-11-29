"""Bitácora con hashes encadenados: hash = sha256(hash_prev + payload)."""
import hashlib
import json

from sqlalchemy.orm import Session

from app.models import AuditLog

GENESIS = "0" * 64


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash(prev: str, canonical: str) -> str:
    return hashlib.sha256((prev + canonical).encode()).hexdigest()


def append(db: Session, user_id: int, actor: str, event: str, payload: dict) -> AuditLog:
    canonical = _canonical(json.loads(json.dumps(payload, default=str)))  # Decimal/fechas -> texto
    last = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
    prev = last.hash if last else GENESIS
    row = AuditLog(user_id=user_id, actor=actor, event=event, payload=json.loads(canonical),
                   hash_prev=prev, hash=_hash(prev, canonical))
    db.add(row)
    db.flush()
    return row


def verify(db: Session) -> tuple[bool, int | None]:
    """(True, None) si la cadena está íntegra; (False, id) con la primera fila alterada."""
    prev = GENESIS
    for row in db.query(AuditLog).order_by(AuditLog.id):
        if row.hash_prev != prev or row.hash != _hash(prev, _canonical(row.payload)):
            return False, row.id
        prev = row.hash
    return True, None
