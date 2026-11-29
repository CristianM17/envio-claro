import hashlib
from decimal import Decimal

from .base import ExecResult, Quote

# Cotizaciones simuladas (COP por USD)
SIM_PRICES = {("USDT0", "COLt"): Decimal("4010"), ("USDT0", "COP"): Decimal("4010")}


class SimAdapter:
    """Adaptador simulado: no toca ninguna red. Idempotente por idem_key."""

    def __init__(self):
        self.balances: dict[str, Decimal] = {"USDT0": Decimal("0"), "COLt": Decimal("0")}
        self._done: dict[str, ExecResult] = {}

    def credit(self, token: str, amount: Decimal) -> None:
        self.balances[token] = self.balances.get(token, Decimal("0")) + amount

    def get_balances(self, wallet: str) -> dict[str, Decimal]:
        return dict(self.balances)

    def get_quote(self, base: str, quote: str) -> Quote:
        price = SIM_PRICES.get((base, quote))
        if price is None:
            raise ValueError(f"Par no soportado: {base}/{quote}")
        return Quote(base, quote, price)

    def _fake_hash(self, idem_key: str) -> str:
        return "0xsim" + hashlib.sha256(idem_key.encode()).hexdigest()[:40]

    def _run(self, idem_key: str, fn) -> ExecResult:
        if idem_key in self._done:  # nunca se ejecuta dos veces
            return self._done[idem_key]
        res = fn()
        self._done[idem_key] = res
        return res

    def _debit(self, token: str, amount: Decimal) -> bool:
        if self.balances.get(token, Decimal("0")) < amount:
            return False
        self.balances[token] -= amount
        return True

    def transfer(self, token, to, amount: Decimal, idem_key) -> ExecResult:
        def go():
            if not self._debit(token, amount):
                return ExecResult(False, "", "saldo insuficiente")
            return ExecResult(True, self._fake_hash(idem_key), f"transfer {amount} {token} -> {to}")
        return self._run(idem_key, go)

    def swap(self, from_token, to_token, amount: Decimal, min_out: Decimal, idem_key) -> ExecResult:
        def go():
            out = amount * self.get_quote(from_token, to_token).price
            if out < min_out:
                return ExecResult(False, "", "deslizamiento excede el máximo")
            if not self._debit(from_token, amount):
                return ExecResult(False, "", "saldo insuficiente")
            self.credit(to_token, out)
            return ExecResult(True, self._fake_hash(idem_key), f"swap {amount} {from_token} -> {out} {to_token}")
        return self._run(idem_key, go)

    def deposit_savings(self, token, amount: Decimal, idem_key) -> ExecResult:
        def go():
            if not self._debit(token, amount):
                return ExecResult(False, "", "saldo insuficiente")
            return ExecResult(True, self._fake_hash(idem_key), f"ahorro {amount} {token}")
        return self._run(idem_key, go)
