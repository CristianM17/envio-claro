"""Comparador de rutas Colombia -> Argentina.

Nuestra ruta usa el pool real de Curve (lectura on-chain) cuando hay red, y si no los precios públicos de Belo.
Las demás rutas vienen de data/competitors.yaml y se marcan siempre como estimación.
Todo el cálculo usa Decimal; la IA nunca produce una cifra.
"""
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, Decimal
from pathlib import Path

import yaml

from app import swaps
from app.belo_price import prices
from app.config import settings

COMPETITORS = Path(__file__).resolve().parent.parent / "data" / "competitors.yaml"
CENT = Decimal("0.01")
OURS_ETA = "≈ 1 minuto (estimación: red Arbitrum)"


@dataclass
class Option:
    key: str
    name: str
    live: bool                 # True = calculada en vivo (pool real o precios de Belo)
    received_usd: Decimal      # valor en USD que recibe la persona
    cost_usd: Decimal          # lo que se pierde frente al valor justo (spread + comisiones + impacto + gas)
    cost_pct: Decimal
    eta: str
    verified: bool
    source: str
    received_dest: Decimal | None = None   # en el token de llegada (solo nuestra ruta)
    ars_equiv: Decimal | None = None

    def to_dict(self) -> dict:
        return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in self.__dict__.items()}


@dataclass
class Comparison:
    source_amount: Decimal                 # COLt (≈ COP) que se envían
    dest_token: str
    fair_usd: Decimal                      # valor "justo" al precio medio de Belo
    ours: Option
    others: list[Option] = field(default_factory=list)
    price_source: str = ""
    price_as_of: str = ""
    rates: dict = field(default_factory=dict)   # tasas EFECTIVAS (con comisión e impacto) del momento de cotizar

    @property
    def options(self) -> list[Option]:
        return [self.ours, *self.others]

    def to_dict(self) -> dict:
        return {"source_amount": str(self.source_amount), "dest_token": self.dest_token,
                "fair_usd": str(self.fair_usd), "price_source": self.price_source, "price_as_of": self.price_as_of,
                "rates": {k: str(v) for k, v in self.rates.items()},
                "options": [o.to_dict() for o in self.options]}


def _ours(amount_colt: Decimal, dest_token: str) -> tuple[Decimal, Decimal, list[swaps.SwapQuote], dict]:
    """(token de llegada, su valor en USD, cotizaciones de cada swap, tasas efectivas)."""
    q1 = swaps.swap_out("COLt", "USDT0", amount_colt)
    rates = {"COLt>USDT0": q1.out / amount_colt}
    if dest_token == "USDT0":
        return q1.out, q1.out, [q1], rates
    q2 = swaps.swap_out("USDT0", dest_token, q1.out)
    rates[f"USDT0>{dest_token}"] = q2.out / q1.out
    return q2.out, q2.out / prices.mid("USDT", dest_token), [q1, q2], rates


def _ars_equiv(received: Decimal, dest_token: str) -> Decimal:
    if dest_token == "USDT0":
        return received * prices.pair("USDT/ARS").bid   # lo que sacaría vendiendo en Belo
    return received                                      # ARGt ≈ ARS (par 1:1 en la API de Belo)


def compare(amount_colt: Decimal, dest_token: str = "USDT0") -> Comparison:
    fair_usd = amount_colt / prices.mid("USDT", "COLt")
    dest, dest_usd, quotes, rates = _ours(amount_colt, dest_token)
    received_usd = dest_usd - settings.gas_estimate_usd
    cost = max(fair_usd - received_usd, Decimal(0))
    source = quotes[0].label if all(q.source == quotes[0].source for q in quotes) else "Mezcla de pool real y precios de Belo"
    ours = Option("twin_stablecoins", "Stablecoins Twin (Arbitrum)", True, received_usd, cost, _pct(cost, fair_usd),
                  OURS_ETA, True, source + "; gas estimado", received_dest=dest, ars_equiv=_ars_equiv(dest, dest_token))
    others = []
    for r in yaml.safe_load(COMPETITORS.read_text(encoding="utf-8"))["routes"]:
        received = (fair_usd * (1 - Decimal(str(r["fx_margin_pct"])) / 100 - Decimal(str(r["fee_pct"])) / 100)
                    - Decimal(str(r["fee_fixed_usd"])))
        received = max(received, Decimal(0))
        others.append(Option(r["key"], r["name"], False, received, fair_usd - received, _pct(fair_usd - received, fair_usd),
                             r["eta"], bool(r["verified"]), r["source"],
                             ars_equiv=received * prices.pair("USDT/ARS").bid))
    return Comparison(amount_colt, dest_token, fair_usd, ours, others, prices.source, prices.as_of, rates)


def source_for_target_usd(target_usd: Decimal, dest_token: str = "USDT0") -> Decimal:
    """COLt necesarios para que la persona reciba `target_usd` (con el impacto de precio real del pool)."""
    guess = target_usd * prices.mid("USDT", "COLt")
    for _ in range(4):  # el impacto de precio no es lineal: se afina la estimación
        _, got_usd, _, _ = _ours(guess, dest_token)
        if got_usd <= 0 or abs(got_usd - target_usd) / target_usd < Decimal("0.0005"):
            break
        guess *= target_usd / got_usd
    return guess.quantize(CENT, rounding=ROUND_CEILING)


def _pct(part: Decimal, whole: Decimal) -> Decimal:
    return (part / whole * 100) if whole else Decimal(0)
