"""Motor de políticas: Python puro y determinista. Sin LLM, sin red, sin base de datos."""
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from decimal import Decimal

AUTO, NEEDS_APPROVAL, BLOCKED = "auto", "needs_approval", "blocked"
_SEVERITY = {AUTO: 0, NEEDS_APPROVAL: 1, BLOCKED: 2}


@dataclass(frozen=True)
class PolicyConfig:
    auto_limit: Decimal = Decimal("100")        # sobre esto pide aprobación
    max_per_op: Decimal = Decimal("1000")       # sobre esto se bloquea
    monthly_budget: Decimal = Decimal("1500")
    session_cap: Decimal = Decimal("600")
    duplicate_window: timedelta = timedelta(minutes=10)
    open_time: time = time(7, 0)
    close_time: time = time(22, 0)
    max_slippage: Decimal = Decimal("0.01")     # 1%


@dataclass
class ActionProposal:
    type: str                       # transfer | swap | deposit | allocate
    usd_value: Decimal
    to: str | None = None           # destino (transfer)
    amount: Decimal = Decimal("0")
    token: str = ""
    quote_price: Decimal | None = None  # cotización Belo (swap)
    exec_price: Decimal | None = None   # precio efectivo esperado (swap)


@dataclass
class RecentTransfer:
    to: str
    amount: Decimal
    token: str
    ts: datetime


@dataclass
class PolicyContext:
    now: datetime
    allowlist: set[str] = field(default_factory=set)
    spent_month: Decimal = Decimal("0")
    session_total: Decimal = Decimal("0")   # USD ya acumulados en el lote, sin contar esta acción
    recent_transfers: list[RecentTransfer] = field(default_factory=list)


@dataclass
class Decision:
    decision: str
    reasons: list[str]
    overridable: bool = False  # bloqueado, pero un humano puede aprobarlo (solo duplicados)


def find_duplicate(a: ActionProposal, ctx: PolicyContext, cfg: PolicyConfig = PolicyConfig()) -> RecentTransfer | None:
    """Mismo destino, monto y token dentro de la ventana (lo usan la política y el guardián)."""
    if a.type != "transfer":
        return None
    for r in ctx.recent_transfers:
        if r.to == a.to and r.amount == a.amount and r.token == a.token and abs(ctx.now - r.ts) < cfg.duplicate_window:
            return r
    return None


def evaluate(a: ActionProposal, ctx: PolicyContext, cfg: PolicyConfig = PolicyConfig()) -> Decision:
    # Movimientos internos entre bolsillos: no salen de la billetera del usuario.
    if a.type == "allocate":
        return Decision(AUTO, ["movimiento interno entre bolsillos"])

    decision, reasons, hard_block = AUTO, [], False

    def raise_to(level: str, reason: str, hard: bool = False):
        nonlocal decision, hard_block
        reasons.append(reason)
        hard_block = hard_block or (hard and level == BLOCKED)
        if _SEVERITY[level] > _SEVERITY[decision]:
            decision = level

    if a.usd_value > cfg.max_per_op:
        raise_to(BLOCKED, f"supera el tope por operación ({cfg.max_per_op} USD)", hard=True)
    elif a.type == "transfer" and a.usd_value > cfg.auto_limit:
        # El límite automático aplica a dinero que sale hacia terceros, no a conversiones propias.
        raise_to(NEEDS_APPROVAL, f"supera el límite automático ({cfg.auto_limit} USD)")

    if ctx.spent_month + a.usd_value > cfg.monthly_budget:
        raise_to(BLOCKED, f"se pasa del presupuesto mensual ({cfg.monthly_budget} USD)", hard=True)

    if ctx.session_total + a.usd_value > cfg.session_cap:
        raise_to(NEEDS_APPROVAL, f"el lote supera el tope por sesión ({cfg.session_cap} USD)")

    if a.type == "transfer" and a.to not in ctx.allowlist:
        raise_to(NEEDS_APPROVAL, "destinatario fuera de la lista permitida")

    dup = find_duplicate(a, ctx, cfg)
    if dup:
        mins = int((ctx.now - dup.ts).total_seconds() // 60)
        raise_to(BLOCKED, f"duplicado: mismo destino y monto hace {mins} min")

    if a.type == "swap" and a.quote_price and a.exec_price:
        slippage = (a.quote_price - a.exec_price) / a.quote_price
        if slippage > cfg.max_slippage:
            raise_to(BLOCKED, f"deslizamiento {slippage:.2%} supera el máximo {cfg.max_slippage:.0%}", hard=True)

    if not (cfg.open_time <= ctx.now.time() < cfg.close_time):
        # Fuera de horario: no se ejecuta sola; queda esperando aprobación humana (cola).
        raise_to(NEEDS_APPROVAL, "fuera del horario permitido (7 a. m. a 10 p. m.), queda en cola")

    # Un bloqueo solo por duplicado se puede aprobar a mano ("si sí era intencional"); los demás no.
    overridable = decision == BLOCKED and not hard_block
    return Decision(decision, reasons or ["dentro de todas las reglas"], overridable)
