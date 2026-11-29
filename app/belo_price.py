"""Cliente de la API pública de precios de Belo, con caché y respaldo local.

Convención de Belo: en el par BASE/QUOTE, `bid` es lo que te pagan por vender 1 BASE y `ask` lo que
cuesta comprar 1 BASE, ambos expresados en QUOTE. USDT0 se trata como USDT.
"""
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import httpx

from app.config import settings

log = logging.getLogger("belo_price")
URL = "https://api.belo.app/public/price"
SNAPSHOT = Path(__file__).resolve().parent.parent / "data" / "price_snapshot.json"
ALIASES = {"USDT0": "USDT"}
TTL_SECONDS = 60  # la API pública limita las peticiones (devuelve 429): se cachea


@dataclass(frozen=True)
class Pair:
    bid: Decimal
    ask: Decimal

    @property
    def mid(self) -> Decimal:
        return (self.bid + self.ask) / 2


class BeloPrices:
    def __init__(self):
        self._pairs: dict[str, Pair] = {}
        self._loaded_at = 0.0
        self.source = "snapshot"   # "live" | "snapshot"
        self.as_of = ""

    def _load(self) -> None:
        if self._pairs and time.time() - self._loaded_at < TTL_SECONDS:
            return
        data = None
        if not settings.belo_price_offline:
            try:
                resp = httpx.get(URL, timeout=5)
                resp.raise_for_status()
                data = resp.json()
                self.source, self.as_of = "live", datetime.now(timezone.utc).isoformat(timespec="seconds")
            except Exception as e:  # límite de peticiones (429), sin red o API caída
                log.warning("API de precios de Belo no disponible (%s)", e)
                if self._pairs and self.source == "live":
                    self._loaded_at = time.time()  # conserva el último dato en vivo (as_of dice de cuándo es)
                    return
        if data is None:
            snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
            data, self.source, self.as_of = snap["pairs"], "snapshot", snap["as_of"]
        self._pairs = {d["pairCode"]: Pair(Decimal(d["bid"]), Decimal(d["ask"])) for d in data}
        self._loaded_at = time.time()

    def pair(self, code: str) -> Pair | None:
        self._load()
        return self._pairs.get(code)

    def rate(self, frm: str, to: str) -> Decimal:
        """Unidades de `to` que recibes por 1 `frm`, sin comisiones del pool (solo el spread de Belo)."""
        frm, to = ALIASES.get(frm, frm), ALIASES.get(to, to)
        if frm == to:
            return Decimal(1)
        p = self.pair(f"{to}/{frm}")      # compras `to` pagando `frm`: precio ask
        if p:
            return 1 / p.ask
        p = self.pair(f"{frm}/{to}")      # vendes `frm` recibiendo `to`: precio bid
        if p:
            return p.bid
        raise ValueError(f"Par no disponible: {frm}/{to}")

    def mid(self, base: str, quote: str) -> Decimal:
        p = self.pair(f"{ALIASES.get(base, base)}/{ALIASES.get(quote, quote)}")
        if not p:
            raise ValueError(f"Par no disponible: {base}/{quote}")
        return p.mid


prices = BeloPrices()
