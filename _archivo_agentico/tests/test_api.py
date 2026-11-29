from fastapi.testclient import TestClient

from app.main import app


def test_api_demo_end_to_end(db):
    with TestClient(app) as c:
        r = c.post("/simulate/income", json={"amount": "500"})
        assert r.status_code == 201
        plan = r.json()
        rent = plan["actions"][2]
        assert rent["policy_decision"] == "needs_approval" and plan["status"] == "awaiting_approval"

        assert c.post(f"/actions/{rent['id']}/approve").json()["exec_status"] == "done"
        assert c.post(f"/actions/{rent['id']}/approve").status_code == 409  # no se aprueba dos veces
        assert "Pagué" in c.get(f"/plans/{plan['id']}").json()["summary"]

        # Escena del guardián: segundo arriendo idéntico
        dup = c.post("/simulate/income", json={"amount": "500"}).json()["actions"][2]
        assert dup["policy_decision"] == "blocked"

        audit = c.get("/audit").json()
        assert audit["chain_ok"] and len(audit["entries"]) > 10
        assert c.get("/audit/export").text.startswith("id,ts,actor")
        assert {p["name"]: p["balance"] for p in c.get("/pockets").json()}["impuestos"] == "150.00"
        assert c.get("/quote", params={"pair": "USDT/COP"}).json()["price"] == "4010"


def test_rules_parse_and_confirm(db):
    with TestClient(app) as c:
        proposal = c.post("/rules/parse", json={"text": "aparta 10% para ahorro"}).json()
        assert proposal["kind"] == "split_percent" and proposal["params"]["percent"] == "10"
        saved = c.post("/rules", json={**proposal, "source_text": "aparta 10% para ahorro"})
        assert saved.status_code == 201
        assert len(c.get("/rules").json()) == 3
        assert c.post("/rules", json={"kind": "inventada", "params": {}}).status_code == 422
