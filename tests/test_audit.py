from app import audit
from app.models import AuditLog


def test_chain_links_and_detects_tampering(db, user):
    for i in range(3):
        audit.append(db, user.id, "system", "evento", {"i": i})
    db.commit()
    rows = db.query(AuditLog).order_by(AuditLog.id).all()
    assert rows[0].hash_prev == "0" * 64 and rows[1].hash_prev == rows[0].hash
    assert audit.verify(db) == (True, None)

    rows[1].payload = {"i": 999}  # alguien edita la bitácora
    db.commit()
    assert audit.verify(db) == (False, rows[1].id)
