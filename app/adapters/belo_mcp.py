"""Adaptador para el Agentic Banking MCP de Belo (ADAPTER=belo_mcp).

ESTADO: NO PROBADO contra Belo. No tenemos cuenta developer y los nombres exactos de las herramientas del MCP no
son públicos. Lo que sí es público (oct. 2026): el MCP expone transferencias, consulta de saldo, compras/conversiones,
pagos, pedido de aprobación y límites, con la regla "el usuario instruye, el agente propone y el humano aprueba".

Por eso:
- Los nombres de herramientas y campos viven en TOOLS / FIELDS y se ajustan con la documentación developer sin
  tocar el resto del producto. Es el único archivo que cambia para pasar de `sim`/`onchain` a Belo.
- Envío claro NO se salta la aprobación de Belo: después de que la persona confirma en nuestro chat, la operación
  queda "pendiente de aprobación" en Belo y solo se ejecuta cuando la persona la aprueba allí. Nunca opera sola.
- Los límites que informe Belo se pueden usar para alimentar las reglas de riesgo (`limits()`).
"""
from __future__ import annotations

import json
import time
from decimal import Decimal
from typing import Any, Protocol

import httpx

from .base import ExecResult, Quote

# Herramientas del MCP (SUPUESTAS: confirmar con la doc developer de Belo)
TOOLS = {
    "balance": "get_balance",
    "quote": "get_quote",
    "transfer": "create_transfer",
    "convert": "convert",
    "approval_status": "get_approval_status",
    "limits": "get_limits",
}
# Estados de aprobación que esperamos (SUPUESTOS)
APPROVED, REJECTED, PENDING = {"approved", "executed", "completed"}, {"rejected", "cancelled", "expired"}, {"pending"}


class McpClient(Protocol):
    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


class HttpMcpClient:
    """Cliente MCP mínimo por HTTP (JSON-RPC 2.0, transporte "streamable HTTP"): initialize + tools/call."""

    def __init__(self, url: str, token: str, timeout: float = 20):
        self.url, self.timeout = url, timeout
        self.headers = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream",
                        "Content-Type": "application/json"}
        self._id = 0
        self._ready = False

    def _rpc(self, method: str, params: dict | None = None, notify: bool = False) -> dict:
        body: dict[str, Any] = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if not notify:
            self._id += 1
            body["id"] = self._id
        r = httpx.post(self.url, json=body, headers=self.headers, timeout=self.timeout)
        r.raise_for_status()
        if sid := r.headers.get("mcp-session-id"):
            self.headers["Mcp-Session-Id"] = sid
        if notify or not r.content:
            return {}
        text = r.text
        if r.headers.get("content-type", "").startswith("text/event-stream"):  # respuesta en SSE: último "data:"
            text = [ln[5:].strip() for ln in text.splitlines() if ln.startswith("data:")][-1]
        msg = json.loads(text)
        if "error" in msg:
            raise RuntimeError(f"MCP {method}: {msg['error'].get('message', msg['error'])}")
        return msg.get("result", {})

    def _init(self):
        if not self._ready:
            self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                     "clientInfo": {"name": "envio-claro", "version": "0.2"}})
            self._rpc("notifications/initialized", notify=True)
            self._ready = True

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self._init()
        res = self._rpc("tools/call", {"name": name, "arguments": arguments})
        if res.get("isError"):
            raise RuntimeError(f"La herramienta {name} respondió con error")
        if "structuredContent" in res:
            return res["structuredContent"]
        for part in res.get("content", []):  # contenido en texto con JSON
            if part.get("type") == "text":
                try:
                    return json.loads(part["text"])
                except ValueError:
                    return {"text": part["text"]}
        return {}


class BeloMcpAdapter:
    name = "belo_mcp"
    label = "Belo (Agentic Banking MCP)"

    def __init__(self, client: McpClient, approval_timeout_s: float = 300, poll_s: float = 3):
        self.client, self.approval_timeout_s, self.poll_s = client, approval_timeout_s, poll_s

    # --- lectura
    def get_balances(self, wallet: str) -> dict[str, Decimal]:
        res = self.client.call_tool(TOOLS["balance"], {})
        return {b["currency"]: Decimal(str(b["amount"])) for b in res.get("balances", [])}

    def get_quote(self, base: str, quote: str) -> Quote:
        res = self.client.call_tool(TOOLS["quote"], {"from": base, "to": quote})
        return Quote(base, quote, Decimal(str(res["price"])))

    def limits(self) -> dict[str, Decimal]:
        """Límites que informa Belo (por operación, por día...), para sumarlos a las reglas de riesgo."""
        res = self.client.call_tool(TOOLS["limits"], {})
        return {k: Decimal(str(v)) for k, v in res.items() if isinstance(v, (int, float, str))}

    # --- ejecución: siempre pasa por la aprobación humana en Belo
    def _await_approval(self, op: dict, idem_key: str) -> ExecResult:
        op_id, status = op.get("id", ""), str(op.get("status", "pending")).lower()
        deadline = time.monotonic() + self.approval_timeout_s
        while status in PENDING and time.monotonic() < deadline:
            time.sleep(self.poll_s)
            op = self.client.call_tool(TOOLS["approval_status"], {"id": op_id})
            status = str(op.get("status", "pending")).lower()
        if status in APPROVED:
            out = op.get("amount_out")
            return ExecResult(True, str(op.get("tx_id") or op_id), "Aprobado por la persona en Belo",
                              Decimal(str(out)) if out is not None else None, simulated=False)
        why = "la persona no lo aprobó en Belo" if status in REJECTED else "venció el tiempo para aprobarlo en Belo"
        return ExecResult(False, str(op_id), f"No se ejecutó: {why}. No se movió plata.", simulated=False)

    def transfer(self, token: str, to: str, amount: Decimal, idem_key: str) -> ExecResult:
        op = self.client.call_tool(TOOLS["transfer"], {
            "currency": token, "destination": to, "amount": str(amount), "idempotency_key": idem_key,
            "description": "Envío claro: envío confirmado por la persona"})
        return self._await_approval(op, idem_key)

    def swap(self, from_token: str, to_token: str, amount: Decimal, min_out: Decimal, idem_key: str) -> ExecResult:
        op = self.client.call_tool(TOOLS["convert"], {
            "from": from_token, "to": to_token, "amount": str(amount), "min_amount_out": str(min_out),
            "idempotency_key": idem_key})
        return self._await_approval(op, idem_key)
