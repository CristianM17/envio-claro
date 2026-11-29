"""Lectura on-chain (solo consulta, sin fondos ni claves) de los pools de Curve de Twin en Arbitrum.

`get_dy` da la salida exacta que daría el pool hoy, incluyendo comisión e impacto de precio.
Ojo con los decimales: los tokens Twin (COLt, ARGt) tienen 18; USDT0 tiene 6.
"""
import logging
import time
from decimal import Decimal

from app.config import settings

log = logging.getLogger("curve")

POOLS = {  # token local -> pool Curve (par token/USDT0) en Arbitrum One
    "COLt": "0x7d2dffa9e903b8377c96196da424c7965b06bcc3",
    "ARGt": "0x356d349da9add7efb56a35fab939a2c6d852f853",
}
TOKENS = {  # direcciones de los tokens Twin en Arbitrum (la misma dirección es otro token en otras redes)
    "COLt": "0xa16d5DB80A45157E0e451750B81FF0CC0b61d558",
    "ARGt": "0x59863989d080B22476DB95656d0C3CC18be92214",
}
USDT0 = "USDT0"
USDT0_ADDRESS = "0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9"  # USD₮0 en Arbitrum One (es la moneda 1 de los pools)
CACHE_SECONDS = 15
DOWN_SECONDS = 30


class CurveUnavailable(Exception):
    """Sin red o RPC caído: quien llama puede usar otra fuente de precios."""


class PoolLiquidityError(Exception):
    """El pool respondió, pero no tiene liquidez para ese monto."""

    def __init__(self, message: str, depth_usdt0: Decimal | None = None):
        super().__init__(message)
        self.depth_usdt0 = depth_usdt0


def _abi() -> list:
    u = "uint256"
    fn = lambda name, ins, outs: {"name": name, "type": "function", "stateMutability": "view",  # noqa: E731
                                  "inputs": [{"type": t} for t in ins], "outputs": [{"type": t} for t in outs]}
    return [fn("coins", [u], ["address"]), fn("balances", [u], [u]), fn("get_dy", [u, u, u], [u]),
            fn("decimals", [], ["uint8"])]


class Curve:
    def __init__(self):
        self._w3 = None
        self._url = ""
        self._meta: dict[str, dict] = {}
        self._cache: dict[tuple, tuple[float, Decimal]] = {}
        self._down_until = 0.0

    def enabled(self) -> bool:
        return settings.onchain_quotes and time.time() >= self._down_until

    def _web3(self):
        # Se cotiza desde el mismo nodo donde se ejecuta: el fork en modo onchain, el RPC público en los demás.
        url = settings.onchain_rpc_url if settings.adapter == "onchain" else settings.arbitrum_rpc_url
        if self._w3 is None or self._url != url:
            from web3 import Web3
            self._w3, self._url = Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": 6})), url
            self._meta, self._cache = {}, {}
        return self._w3

    def _pool(self, token: str) -> dict:
        """Contrato, orden de las monedas y decimales de cada una (se descubre una vez y se guarda)."""
        if token not in self._meta:
            from web3 import Web3
            w3 = self._web3()
            pool = w3.eth.contract(Web3.to_checksum_address(POOLS[token]), abi=_abi())
            coins = [pool.functions.coins(i).call() for i in (0, 1)]
            local = Web3.to_checksum_address(TOKENS[token])
            if local not in [Web3.to_checksum_address(c) for c in coins]:
                raise CurveUnavailable(f"el pool de {token} no contiene el token esperado")
            idx = {token: [Web3.to_checksum_address(c) for c in coins].index(local)}
            idx[USDT0] = 1 - idx[token]
            erc20 = lambda a: w3.eth.contract(Web3.to_checksum_address(a), abi=_abi())  # noqa: E731
            dec = {token: erc20(coins[idx[token]]).functions.decimals().call(),
                   USDT0: erc20(coins[idx[USDT0]]).functions.decimals().call()}
            self._meta[token] = {"pool": pool, "idx": idx, "dec": dec}
        return self._meta[token]

    def depth_usdt0(self, token: str) -> Decimal:
        m = self._pool(token)
        return Decimal(m["pool"].functions.balances(m["idx"][USDT0]).call()) / 10 ** m["dec"][USDT0]

    def swap_out(self, frm: str, to: str, amount: Decimal) -> Decimal:
        """Cuánto `to` entregaría hoy el pool real por `amount` de `frm`."""
        key = (frm, to, amount)
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < CACHE_SECONDS:
            return hit[1]
        local = frm if to == USDT0 else to
        if local not in POOLS or USDT0 not in (frm, to):
            raise CurveUnavailable(f"no hay pool para {frm}→{to}")
        try:
            m = self._pool(local)
            dx = int(amount * 10 ** m["dec"][frm])
            dy = m["pool"].functions.get_dy(m["idx"][frm], m["idx"][to], dx).call()
        except CurveUnavailable:
            raise
        except Exception as e:
            from web3.exceptions import ContractLogicError
            if isinstance(e, ContractLogicError):  # el pool contestó y rechazó: no hay liquidez para ese monto
                depth = None
                try:
                    depth = self.depth_usdt0(local)
                except Exception:
                    pass
                raise PoolLiquidityError("el pool no tiene liquidez suficiente para ese monto", depth)
            self._down_until = time.time() + DOWN_SECONDS  # RPC caído o lento: no insistir por un rato
            raise CurveUnavailable(str(e)[:120])
        out = Decimal(dy) / 10 ** m["dec"][to]
        self._cache[key] = (time.time(), out)
        return out


curve = Curve()
