from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass
class Quote:
    base: str
    quote: str
    price: Decimal  # unidades de `quote` por 1 `base`


@dataclass
class ExecResult:
    ok: bool
    tx_hash: str
    detail: str = ""
    amount_out: Decimal | None = None
    simulated: bool = True


class BankingAdapter(Protocol):
    name: str   # "sim" | "onchain" | "belo_mcp"
    label: str  # cómo se nombra el modo ante la persona: "SIMULADO", "fork local de Arbitrum"...

    def get_balances(self, wallet: str) -> dict[str, Decimal]: ...
    def get_quote(self, base: str, quote: str) -> Quote: ...
    def transfer(self, token: str, to: str, amount: Decimal, idem_key: str) -> ExecResult: ...
    def swap(self, from_token: str, to_token: str, amount: Decimal, min_out: Decimal, idem_key: str) -> ExecResult: ...
