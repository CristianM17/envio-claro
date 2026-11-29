"""Cotización de un swap: pool real de Curve si hay lectura on-chain; si no, precios de Belo + comisión estimada.

Es la ÚNICA fuente de salida de swaps: la usan tanto el comparador (lo que se le muestra a la persona)
como el SimAdapter (lo que se ejecuta), para que lo cotizado y lo ejecutado coincidan.
"""
import logging
from dataclasses import dataclass
from decimal import Decimal

from app.belo_price import prices
from app.curve import CurveUnavailable, PoolLiquidityError, curve  # noqa: F401  (PoolLiquidityError se re-exporta)

log = logging.getLogger("swaps")


@dataclass(frozen=True)
class SwapQuote:
    out: Decimal
    source: str  # "curve" | "belo"

    @property
    def label(self) -> str:
        return ("Pool real de Curve en Arbitrum (lectura on-chain, con comisión e impacto de precio)" if self.source == "curve"
                else "Cotización pública de Belo + comisión de pool estimada")


def swap_out(frm: str, to: str, amount: Decimal) -> SwapQuote:
    from app.config import settings
    if curve.enabled():
        try:
            return SwapQuote(curve.swap_out(frm, to, amount), "curve")
        except CurveUnavailable as e:
            log.warning("Lectura de Curve no disponible (%s); uso precios de Belo", e)
    return SwapQuote(amount * prices.rate(frm, to) * (1 - settings.sim_pool_fee), "belo")
