"""Revisión de riesgo y límites: reglas deterministas en Python puro (sin LLM, sin red, sin base de datos).

La IA solo aporta *señales* (urgencia, secreto...). Aquí una regla fija decide qué hacer con ellas.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal

LOW, MEDIUM, HIGH = "low", "medium", "high"
_ORDER = {LOW: 0, MEDIUM: 1, HIGH: 2}


@dataclass(frozen=True)
class RiskConfig:
    per_transfer_usd: Decimal = Decimal("1000")
    per_day_usd: Decimal = Decimal("1500")
    duplicate_window: timedelta = timedelta(minutes=10)
    odd_amount_factor: Decimal = Decimal("3")   # más de 3 veces su mayor envío previo a esa persona


@dataclass
class RecentSend:
    recipient_id: int
    source_amount: Decimal
    ts: datetime


@dataclass
class RiskContext:
    now: datetime
    recipient_id: int
    recipient_verified: bool
    signals: set[str] = field(default_factory=set)
    source_amount: Decimal = Decimal(0)
    usd_equiv: Decimal = Decimal(0)
    spent_today_usd: Decimal = Decimal(0)
    past_usd_to_recipient: list[Decimal] = field(default_factory=list)
    recent_sends: list[RecentSend] = field(default_factory=list)


@dataclass
class RiskResult:
    level: str
    reasons: list[str]
    hard_block: bool = False       # límites: no se pueden confirmar a mano

    @property
    def needs_ack(self) -> bool:
        """Medio o alto: la persona debe reconocer el riesgo para poder enviar."""
        return self.level in (MEDIUM, HIGH) and not self.hard_block


def evaluate(ctx: RiskContext, cfg: RiskConfig = RiskConfig()) -> RiskResult:
    level, reasons, hard = LOW, [], False

    def raise_to(new: str, why: str):
        nonlocal level
        reasons.append(why)
        if _ORDER[new] > _ORDER[level]:
            level = new

    # Límites duros (protegen a la persona; no se saltan)
    if ctx.usd_equiv > cfg.per_transfer_usd:
        hard = True
        raise_to(HIGH, f"supera el límite por envío ({cfg.per_transfer_usd} USD)")
    if ctx.spent_today_usd + ctx.usd_equiv > cfg.per_day_usd:
        hard = True
        raise_to(HIGH, f"supera el límite diario ({cfg.per_day_usd} USD)")

    # Duplicado: mismo destinatario y monto en pocos minutos
    for r in ctx.recent_sends:
        if r.recipient_id == ctx.recipient_id and r.source_amount == ctx.source_amount \
                and abs(ctx.now - r.ts) < cfg.duplicate_window:
            mins = int((ctx.now - r.ts).total_seconds() // 60)
            when = "hace menos de 1 min" if mins < 1 else f"hace {mins} min"
            raise_to(HIGH, f"envío repetido: igual al de {when} (mismo destinatario y monto)")
            break

    # Señales de presión o estafa (la IA marca, la regla decide)
    if "secrecy" in ctx.signals:
        raise_to(HIGH, "te piden mantenerlo en secreto, una señal típica de estafa")
    if "new_account" in ctx.signals:
        raise_to(HIGH, "mencionan una cuenta o billetera nueva, una señal típica de estafa")
    if "authority" in ctx.signals:
        raise_to(HIGH, "hay presión de una supuesta autoridad (policía, banco, multa...)")
    if "urgency" in ctx.signals:
        raise_to(HIGH if not ctx.recipient_verified else MEDIUM, "te están apurando para enviar")

    if not ctx.recipient_verified:
        raise_to(MEDIUM, "destinatario nuevo: aún no lo has verificado")

    if ctx.past_usd_to_recipient and ctx.usd_equiv > cfg.odd_amount_factor * max(ctx.past_usd_to_recipient):
        raise_to(MEDIUM, "monto mucho mayor al que sueles enviar a esta persona")

    return RiskResult(level, reasons or ["todo normal"], hard)
