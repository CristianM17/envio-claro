import hashlib
from decimal import Decimal

from app import swaps
from app.belo_price import prices

from .base import ExecResult, Quote

ZERO = Decimal("0")
DECIMALS = {"USDT0": 6}  # los tokens Twin tienen 18 decimales; USDT0 tiene 6


class SimAdapter:
    """Simula la blockchain, pero con tasas REALES de la API pública de Belo.

    Mantiene saldos por billetera, descuenta la comisión del pool y es idempotente por idem_key.
    Los hashes son falsos (prefijo 0xsim) y el recibo declara que son simulados.
    """

    name = "sim"
    label = "SIMULADO"

    def __init__(self, wallet: str, initial: dict[str, Decimal] | None = None):
        self.wallet = wallet                          # billetera que controla el usuario
        self.balances: dict[str, dict[str, Decimal]] = {wallet: dict(initial or {})}
        self._done: dict[str, ExecResult] = {}
        self.extra_slippage = ZERO                    # para forzar un deslizamiento en pruebas y demos

    # --- utilidades de simulación
    def credit(self, wallet: str, token: str, amount: Decimal) -> None:
        w = self.balances.setdefault(wallet, {})
        w[token] = w.get(token, ZERO) + amount

    def _debit(self, token: str, amount: Decimal) -> bool:
        w = self.balances[self.wallet]
        if w.get(token, ZERO) < amount:
            return False
        w[token] -= amount
        return True

    @staticmethod
    def _hash(idem_key: str) -> str:
        return "0xsim" + hashlib.sha256(idem_key.encode()).hexdigest()[:61]  # 66 caracteres, como un hash real, pero con prefijo 0xsim

    def _once(self, idem_key: str, fn) -> ExecResult:
        if idem_key not in self._done:  # nunca se ejecuta dos veces
            self._done[idem_key] = fn()
        return self._done[idem_key]

    # --- contrato del adaptador
    def get_balances(self, wallet: str) -> dict[str, Decimal]:
        return dict(self.balances.get(wallet, {}))

    def get_quote(self, base: str, quote: str) -> Quote:
        return Quote(base, quote, prices.rate(base, quote))

    def transfer(self, token, to, amount: Decimal, idem_key) -> ExecResult:
        def go():
            if not self._debit(token, amount):
                return ExecResult(False, "", "saldo insuficiente")
            self.credit(to, token, amount)
            return ExecResult(True, self._hash(idem_key), f"{amount} {token} → {to}", amount)
        return self._once(idem_key, go)

    def swap(self, from_token, to_token, amount: Decimal, min_out: Decimal, idem_key) -> ExecResult:
        def go():
            try:
                out = swaps.swap_out(from_token, to_token, amount).out * (1 - self.extra_slippage)
            except swaps.PoolLiquidityError as e:
                return ExecResult(False, "", str(e))
            out = out.quantize(Decimal(1).scaleb(-DECIMALS.get(to_token, 18)))
            if out < min_out:
                return ExecResult(False, "", f"deslizamiento: recibirías {out:.4f} y el mínimo era {min_out:.4f}")
            if not self._debit(from_token, amount):
                return ExecResult(False, "", "saldo insuficiente")
            self.credit(self.wallet, to_token, out)
            return ExecResult(True, self._hash(idem_key), f"{amount} {from_token} → {out:.6f} {to_token}", out)
        return self._once(idem_key, go)
