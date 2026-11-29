"""Agente LLM (Claude con tool use). Solo interpreta, propone y explica: NUNCA ejecuta.

Si no hay ANTHROPIC_API_KEY (o la API falla) se usa un respaldo determinista, para que la
demo siempre corra.
"""
import json
import logging
import re
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal, InvalidOperation

from app.config import settings

log = logging.getLogger("agent")

ALLOWED_TYPES = {"allocate", "swap", "transfer", "deposit"}
RULE_KINDS = ["split_percent", "fixed_payment", "limit", "allowlist", "schedule"]


@dataclass
class ProposedAction:
    type: str                      # allocate | swap | transfer | deposit
    token: str
    amount: Decimal
    to_payee: str | None = None    # alias del destinatario (transfer)
    pocket: str | None = None      # impuestos | fijos | ahorro (allocate)
    to_token: str | None = None    # destino del swap
    reason: str = ""


@dataclass
class PlanProposal:
    reasoning: str
    actions: list[ProposedAction]
    source: str                    # "llm" | "fallback"


# ---------------------------------------------------------------- herramientas

TOOLS = [
    {"name": "get_balances", "description": "Saldos actuales de la billetera del usuario.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_quote", "description": "Cotización: cuántas unidades de `quote` vale 1 `base` (ej. USDT0 -> COLt).",
     "input_schema": {"type": "object", "properties": {"base": {"type": "string"}, "quote": {"type": "string"}},
                      "required": ["base", "quote"]}},
    {"name": "get_rules", "description": "Reglas activas del usuario.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "propose_plan",
     "description": "Entrega el plan final. Solo propone: la política y el usuario deciden y otro módulo ejecuta.",
     "input_schema": {
         "type": "object",
         "properties": {
             "reasoning": {"type": "string", "description": "Por qué este plan, citando las reglas."},
             "actions": {"type": "array", "items": {
                 "type": "object",
                 "properties": {
                     "type": {"type": "string", "enum": sorted(ALLOWED_TYPES)},
                     "token": {"type": "string"},
                     "amount": {"type": "string", "description": "Decimal como texto, ej. '75.00'"},
                     "to_payee": {"type": "string"},
                     "pocket": {"type": "string"},
                     "to_token": {"type": "string"},
                     "reason": {"type": "string"}},
                 "required": ["type", "token", "amount", "reason"]}}},
         "required": ["reasoning", "actions"]}},
]

SAVE_RULE_TOOL = {
    "name": "save_rule",
    "description": "Convierte una instrucción del usuario en una regla estructurada.",
    "input_schema": {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": RULE_KINDS},
            "params": {"type": "object", "description":
                       "split_percent: {percent, pocket}; fixed_payment: {payee, amount_cop, convert_usd?}; "
                       "limit: {amount_usd}; allowlist: {payee}; schedule: {from, to}. Números como texto."},
            "summary": {"type": "string"}},
        "required": ["kind", "params", "summary"]}}

PLANNER_SYSTEM = """Eres el agente financiero de un freelancer colombiano. Llega un ingreso y debes proponer un plan.
Reglas de oro:
- Solo PROPONES. No ejecutas nada: un motor de políticas y el usuario deciden después.
- Usa get_rules, get_balances y get_quote para informarte; termina SIEMPRE llamando propose_plan.
- Aplica las reglas del usuario al pie de la letra. Orden: apartar porcentajes (allocate a bolsillos), convertir a COLt
  (swap USDT0 -> COLt) lo necesario para los pagos fijos, pagar (transfer en COLt a to_payee), y el resto a ahorro
  (allocate pocket 'ahorro').
- La suma de las acciones denominadas en el token del ingreso (allocate + swap + deposit) no puede superar el ingreso.
- Montos como texto decimal. Nunca inventes destinatarios: usa el alias de la regla."""

EXPLAINER_SYSTEM = ("Explicas operaciones financieras en español colombiano, simple, cálido y breve (máx. 5 frases). "
                    "Usa SOLO los hechos entregados; no inventes cifras.")


class ReadTools:
    """Herramientas de solo lectura que el LLM puede invocar."""

    def __init__(self, adapter, wallet: str, rules: list[dict]):
        self.adapter, self.wallet, self.rules = adapter, wallet, rules

    def call(self, name: str, args: dict):
        if name == "get_balances":
            return {k: str(v) for k, v in self.adapter.get_balances(self.wallet).items()}
        if name == "get_quote":
            q = self.adapter.get_quote(args["base"], args["quote"])
            return {"base": q.base, "quote": q.quote, "price": str(q.price)}
        if name == "get_rules":
            return self.rules
        return {"error": f"herramienta desconocida: {name}"}


def _client():
    if not settings.anthropic_api_key:
        return None
    import anthropic
    return anthropic.Anthropic(api_key=settings.anthropic_api_key)


# ---------------------------------------------------------------- plan

def propose_plan(token: str, amount: Decimal, rules: list[dict], tools: ReadTools) -> PlanProposal:
    client = _client()
    if client:
        try:
            return _llm_plan(client, token, amount, rules, tools)
        except Exception as e:  # la demo no se puede caer por la API
            log.warning("Planificador LLM falló (%s); uso respaldo determinista", e)
    return fallback_plan(token, amount, rules, tools)


def _llm_plan(client, token, amount, rules, tools: ReadTools) -> PlanProposal:
    messages = [{"role": "user", "content": f"Llegó un ingreso de {amount} {token}. Propón el plan."}]
    for _ in range(6):
        resp = client.messages.create(model=settings.model_planner, max_tokens=2000,
                                      system=PLANNER_SYSTEM, tools=TOOLS, messages=messages)
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for block in resp.content:
            if block.type != "tool_use":
                continue
            if block.name == "propose_plan":
                return _parse_plan(block.input)
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": json.dumps(tools.call(block.name, block.input), default=str)})
        if not results:
            break
        messages.append({"role": "user", "content": results})
    raise RuntimeError("el LLM no entregó propose_plan")


def _parse_plan(data: dict) -> PlanProposal:
    actions = []
    for a in data["actions"]:
        if a["type"] not in ALLOWED_TYPES:
            raise ValueError(f"tipo de acción no permitido: {a['type']}")
        try:
            amt = Decimal(str(a["amount"]))
        except InvalidOperation:
            raise ValueError(f"monto inválido: {a['amount']}")
        actions.append(ProposedAction(a["type"], a["token"], amt, a.get("to_payee"), a.get("pocket"),
                                      a.get("to_token"), a.get("reason", "")))
    return PlanProposal(data.get("reasoning", ""), actions, "llm")


def fallback_plan(token: str, amount: Decimal, rules: list[dict], tools: ReadTools) -> PlanProposal:
    """Mismo contrato que el LLM, pero con lógica fija. Nunca falla por red."""
    cent = Decimal("0.01")
    actions, remaining, notes = [], amount, []
    for r in rules:
        if r["kind"] == "split_percent":
            p = r["params"]
            part = (amount * Decimal(str(p["percent"])) / 100).quantize(cent)
            actions.append(ProposedAction("allocate", token, part, pocket=p["pocket"],
                                          reason=f"tu regla: {r['source_text'] or str(p['percent']) + '%'}"))
            remaining -= part
            notes.append(f"{p['percent']}% a {p['pocket']}")
    for r in rules:
        if r["kind"] == "fixed_payment":
            p = r["params"]
            cop = Decimal(str(p["amount_cop"]))
            price = tools.adapter.get_quote(token, "COLt").price
            usd = Decimal(str(p["convert_usd"])) if p.get("convert_usd") else \
                (cop / price).quantize(cent, rounding=ROUND_CEILING)
            actions.append(ProposedAction("swap", token, usd, to_token="COLt",
                                          reason="tus gastos fijos son en pesos"))
            actions.append(ProposedAction("transfer", "COLt", cop, to_payee=p["payee"],
                                          reason=f"tu regla: {r['source_text'] or 'pago fijo'}"))
            remaining -= usd
            notes.append(f"pago fijo de {cop} COP a {p['payee']}")
    if remaining > 0:
        actions.append(ProposedAction("allocate", token, remaining, pocket="ahorro",
                                      reason="lo que queda va a ahorro"))
    return PlanProposal("Plan por reglas: " + "; ".join(notes), actions, "fallback")


# ---------------------------------------------------------------- reglas

def parse_rule(text: str) -> dict:
    """Texto libre -> {kind, params, summary}. Es una PROPUESTA: el usuario la confirma con POST /rules."""
    client = _client()
    if client:
        try:
            resp = client.messages.create(
                model=settings.model_planner, max_tokens=500, tools=[SAVE_RULE_TOOL],
                tool_choice={"type": "tool", "name": "save_rule"},
                system="Convierte la instrucción en una regla estructurada. No inventes datos que el usuario no dio.",
                messages=[{"role": "user", "content": text}])
            for b in resp.content:
                if b.type == "tool_use":
                    return dict(b.input)
        except Exception as e:
            log.warning("parse_rule LLM falló (%s); uso respaldo", e)
    return _fallback_rule(text)


def _fallback_rule(text: str) -> dict:
    t = text.lower()
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*%", t)
    if m:
        pocket = "impuestos" if "impuesto" in t else "ahorro" if "ahorr" in t else "fijos"
        pct = m.group(1).replace(",", ".")
        return {"kind": "split_percent", "params": {"percent": pct, "pocket": pocket},
                "summary": f"Apartar {pct}% para {pocket}"}
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*millon", t)
    if m:
        cop = Decimal(m.group(1).replace(",", ".")) * 1_000_000
        return {"kind": "fixed_payment", "params": {"payee": "arrendador", "amount_cop": str(cop)},
                "summary": f"Pago fijo de {cop:,.0f} COP"}
    raise ValueError("No pude convertir esa instrucción en una regla; reformúlala.")


# ---------------------------------------------------------------- explicaciones

def describe_action(f: dict) -> str:
    """Explicación determinista de una acción (barata y siempre disponible). `f` son hechos ya validados."""
    amt, tok = f["amount"], f["token"]
    if f["decision"] == "blocked" and f["approval"] != "approved":
        return f"Detuve {amt} {tok} ({f['type']}): {'; '.join(f['reasons'])}."
    if f["approval"] == "rejected":
        return f"No ejecuté {amt} {tok} ({f['type']}) porque lo rechazaste."
    if f["exec_status"] == "failed":
        return f"No pude ejecutar {amt} {tok} ({f['type']}): {f.get('detail', 'falló la operación')}."
    if f["type"] == "allocate":
        return f"Aparté {amt} {tok} en tu bolsillo de {f['pocket']} ({f['reason']})."
    if f["type"] == "swap":
        return f"Moví {amt} {tok} a {f['to_token']} a {f['price']} COP por dólar, porque {f['reason']}."
    if f["type"] == "transfer":
        extra = f" con tu aprobación de las {f['approved_hour']}" if f.get("approved_hour") else ""
        return f"Pagué {amt} {tok} a {f['payee']}{extra}."
    return f"Ahorré {amt} {tok} ({f['reason']})."


def explain_plan(income: str, facts: list[dict], savings_left: str) -> str:
    base = " ".join(describe_action(f) for f in facts)
    fallback = f"Te llegaron {income}. {base} Quedan {savings_left} de ahorro."
    client = _client()
    if not client:
        return fallback
    try:
        resp = client.messages.create(
            model=settings.model_explainer, max_tokens=400, system=EXPLAINER_SYSTEM,
            messages=[{"role": "user", "content":
                       f"Ingreso: {income}. Ahorro final: {savings_left}. Hechos:\n"
                       + json.dumps(facts, ensure_ascii=False, default=str)}])
        return "".join(b.text for b in resp.content if b.type == "text").strip() or fallback
    except Exception as e:
        log.warning("explain LLM falló (%s); uso plantilla", e)
        return fallback
