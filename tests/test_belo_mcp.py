"""Adaptador del MCP de Belo con un MCP falso: la ejecución depende de la aprobación humana en Belo."""
import json
from decimal import Decimal

import httpx

from app.adapters import belo_mcp
from app.adapters.belo_mcp import TOOLS, BeloMcpAdapter, HttpMcpClient


class FakeMcp:
    def __init__(self, approval_sequence):
        self.calls, self.seq = [], list(approval_sequence)

    def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        if name == TOOLS["balance"]:
            return {"balances": [{"currency": "COLt", "amount": "250000"}, {"currency": "USDT0", "amount": 3.5}]}
        if name == TOOLS["limits"]:
            return {"per_operation_usd": 1000, "daily_usd": "1500", "note": None}
        if name in (TOOLS["transfer"], TOOLS["convert"]):
            return {"id": "op-1", "status": "pending"}
        if name == TOOLS["approval_status"]:
            return {"id": "op-1", "status": self.seq.pop(0), "tx_id": "belo-tx-9", "amount_out": "57.4"}
        raise AssertionError(name)


def adapter(seq):
    return BeloMcpAdapter(FakeMcp(seq), approval_timeout_s=5, poll_s=0)


def test_reads_balances_and_limits_as_decimal():
    a = adapter([])
    assert a.get_balances("x") == {"COLt": Decimal("250000"), "USDT0": Decimal("3.5")}
    assert a.limits() == {"per_operation_usd": Decimal("1000"), "daily_usd": Decimal("1500")}


def test_transfer_waits_for_human_approval_in_belo():
    a = adapter(["pending", "approved"])
    r = a.transfer("USDT0", "marta", Decimal("57.4"), "idem-1")
    assert r.ok and r.tx_hash == "belo-tx-9" and r.amount_out == Decimal("57.4") and not r.simulated
    name, args = a.client.calls[0]
    assert name == TOOLS["transfer"] and args["idempotency_key"] == "idem-1" and args["amount"] == "57.4"


def test_rejected_in_belo_means_no_money_moves():
    r = adapter(["rejected"]).swap("COLt", "USDT0", Decimal("200000"), Decimal("57"), "idem-2")
    assert not r.ok and "no lo aprobó" in r.detail and "No se movió plata" in r.detail


def test_approval_timeout_is_not_execution():
    a = BeloMcpAdapter(FakeMcp(["pending"] * 50), approval_timeout_s=0, poll_s=0)
    r = a.transfer("USDT0", "marta", Decimal("1"), "idem-3")
    assert not r.ok and "venció" in r.detail


def test_http_client_speaks_mcp_json_rpc(monkeypatch):
    seen = []

    def fake_post(url, json=None, headers=None, timeout=None):
        seen.append((json["method"], dict(headers)))
        req = httpx.Request("POST", url)
        if json["method"] == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": json["id"], "result": {}},
                                  headers={"mcp-session-id": "s-1"}, request=req)
        if json["method"] == "notifications/initialized":
            return httpx.Response(202, request=req)
        payload = {"jsonrpc": "2.0", "id": json["id"], "result": {"structuredContent": {"price": "0.000287"}}}
        return httpx.Response(200, text="event: message\ndata: " + _dumps(payload) + "\n\n",
                              headers={"content-type": "text/event-stream"}, request=req)

    monkeypatch.setattr(belo_mcp.httpx, "post", fake_post)
    q = BeloMcpAdapter(HttpMcpClient("https://mcp.example/belo", "tok")).get_quote("COLt", "USDT0")
    assert q.price == Decimal("0.000287")
    assert [m for m, _ in seen] == ["initialize", "notifications/initialized", "tools/call"]
    assert seen[-1][1]["Mcp-Session-Id"] == "s-1" and seen[-1][1]["Authorization"] == "Bearer tok"


def _dumps(x):
    return json.dumps(x)
