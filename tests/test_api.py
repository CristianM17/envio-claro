from fastapi.testclient import TestClient

from app.main import app

TEXT = "Mándale 200 mil pesos a mi mamá en Argentina"


def test_api_flow_and_receipt_page(db):
    with TestClient(app) as c:
        t = c.post("/transfers/parse", json={"text": TEXT}).json()
        assert t["status"] == "draft" and t["intent"]["amount"] == "200000"

        q = c.post(f"/transfers/{t['id']}/quote").json()
        assert q["status"] == "awaiting_confirmation" and q["risk"]["level"] == "low"
        assert q["comparison"]["options"][0]["live"] is True

        done = c.post(f"/transfers/{t['id']}/confirm").json()
        assert done["status"] == "delivered" and done["dest"]["received"]
        assert c.post(f"/transfers/{t['id']}/confirm").status_code == 409  # no se confirma dos veces

        page = c.get(done["receipt_url"].replace("http://127.0.0.1:8000", ""))
        assert page.status_code == 200
        assert "Modo SIMULADO" in page.text and "Cadena íntegra" in page.text and "Marta" in page.text

        rec = c.get(f"/transfers/{t['id']}/receipt").json()
        assert rec["chain_ok"] and len(rec["audit"]) >= 6

        audit = c.get("/audit").json()
        assert audit["chain_ok"]
        assert c.get("/audit/export").text.startswith("id,ts,actor")
        assert c.get("/quote", params={"pair": "USDT/COLt"}).json()["ask"]
        assert c.get("/health").json()["adapter"] == "sim"


def test_api_errors(db):
    with TestClient(app) as c:
        assert c.post("/transfers/parse", json={"text": "hola qué tal"}).status_code == 422
        assert c.post("/transfers/999/confirm").status_code == 404
        t = c.post("/transfers/parse", json={"text": "Manda 300.000 a mi sobrino, no le digas a nadie"}).json()
        c.post(f"/transfers/{t['id']}/quote")
        r = c.post(f"/transfers/{t['id']}/confirm")
        assert r.status_code == 409 and r.json()["detail"]["code"] == "ack_required"
        assert c.post(f"/transfers/{t['id']}/confirm", json={"acknowledge_risk": True}).status_code == 200
