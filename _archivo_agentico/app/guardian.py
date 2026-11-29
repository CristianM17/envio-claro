"""Guardián: detecta anomalías (duplicados, destinatarios nuevos, montos raros) y redacta la alerta."""
from dataclasses import dataclass
from decimal import Decimal

from app.policy import ActionProposal, PolicyConfig, PolicyContext, find_duplicate

ODD_AMOUNT_FACTOR = Decimal("3")  # más de 3 veces el mayor pago previo a ese destino


@dataclass
class Alert:
    kind: str       # duplicate | new_payee | odd_amount
    severity: str   # block | approve
    message: str


def check(a: ActionProposal, ctx: PolicyContext, past_usd_to_payee: list[Decimal],
          cfg: PolicyConfig = PolicyConfig()) -> list[Alert]:
    if a.type != "transfer":
        return []
    alerts = []

    dup = find_duplicate(a, ctx, cfg)
    if dup:
        mins = int((ctx.now - dup.ts).total_seconds() // 60)
        alerts.append(Alert("duplicate", "block",
                            f"Detuve un pago repetido igual al de hace {mins} minutos. "
                            "Si sí era intencional, apruébalo aquí."))

    if a.to not in ctx.allowlist:
        alerts.append(Alert("new_payee", "approve", f"Destinatario nuevo ({a.to}). Confirma que lo conoces."))

    if past_usd_to_payee and a.usd_value > ODD_AMOUNT_FACTOR * max(past_usd_to_payee):
        alerts.append(Alert("odd_amount", "approve",
                            f"Monto raro: {a.usd_value:.2f} USD es mucho más de lo que sueles pagar a este destino."))
    return alerts
