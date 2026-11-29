"""Adaptador on-chain: ejecuta swaps en el pool real de Curve y transfers ERC-20 en Arbitrum con web3.

Funciona igual contra Arbitrum One o contra un fork local de Anvil (ONCHAIN_RPC_URL). La clave privada
(billetera de PRUEBA) vive solo en .env y nunca pasa por el LLM. Cada operación espera su recibo.
"""
import logging
from decimal import Decimal

from app.config import settings
from app.curve import POOLS, TOKENS, USDT0, USDT0_ADDRESS

from .base import ExecResult, Quote

log = logging.getLogger("onchain")

# Clave pública y conocida de la cuenta #0 de Anvil: sirve SOLO en un fork local.
ANVIL_TEST_KEY = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"
ADDRESSES = {**TOKENS, USDT0: USDT0_ADDRESS}
GAS_BUFFER = 1.25


def _erc20_abi() -> list:
    fn = lambda name, ins, outs, mut="view": {"name": name, "type": "function", "stateMutability": mut,  # noqa: E731
                                              "inputs": [{"name": n, "type": t} for n, t in ins],
                                              "outputs": [{"type": t} for t in outs]}
    return [fn("balanceOf", [("a", "address")], ["uint256"]), fn("decimals", [], ["uint8"]),
            fn("allowance", [("o", "address"), ("s", "address")], ["uint256"]),
            fn("approve", [("s", "address"), ("v", "uint256")], ["bool"], "nonpayable"),
            fn("transfer", [("to", "address"), ("v", "uint256")], ["bool"], "nonpayable")]


def _pool_abi() -> list:
    u = "uint256"
    return [{"name": "coins", "type": "function", "stateMutability": "view", "inputs": [{"type": u}], "outputs": [{"type": "address"}]},
            {"name": "exchange", "type": "function", "stateMutability": "nonpayable",
             "inputs": [{"name": "i", "type": u}, {"name": "j", "type": u}, {"name": "dx", "type": u}, {"name": "min_dy", "type": u}],
             "outputs": [{"type": u}]}]


class OnchainAdapter:
    name = "onchain"

    def __init__(self):
        from web3 import Web3
        self.w3 = Web3(Web3.HTTPProvider(settings.onchain_rpc_url, request_kwargs={"timeout": 30}))
        if not self.w3.is_connected():
            raise RuntimeError(f"No hay conexión con el nodo {settings.onchain_rpc_url} (¿está encendido el fork de Anvil?)")
        self.is_fork = "anvil" in self.w3.client_version.lower()
        key = settings.wallet_private_key or (ANVIL_TEST_KEY if self.is_fork else "")
        if not key:
            raise RuntimeError("Falta WALLET_PRIVATE_KEY en .env (usa SOLO una billetera de prueba)")
        if key == ANVIL_TEST_KEY and not self.is_fork:
            raise RuntimeError("La clave pública de Anvil solo se puede usar en un fork local, nunca en una red real")
        self.account = self.w3.eth.account.from_key(key)
        self.wallet = self.account.address
        self.label = settings.onchain_label if self.is_fork else "Arbitrum One (red real)"
        self._tokens: dict[str, tuple] = {}
        self._done: dict[str, ExecResult] = {}

    # --- utilidades
    def _token(self, symbol: str):
        if symbol not in self._tokens:
            from web3 import Web3
            c = self.w3.eth.contract(Web3.to_checksum_address(ADDRESSES[symbol]), abi=_erc20_abi())
            self._tokens[symbol] = (c, c.functions.decimals().call())
        return self._tokens[symbol]

    def _units(self, symbol: str, amount: Decimal) -> int:
        return int(amount * 10 ** self._token(symbol)[1])

    def _amount(self, symbol: str, raw: int) -> Decimal:
        return Decimal(raw) / 10 ** self._token(symbol)[1]

    def _balance_raw(self, symbol: str, wallet: str | None = None) -> int:
        from web3 import Web3
        return self._token(symbol)[0].functions.balanceOf(Web3.to_checksum_address(wallet or self.wallet)).call()

    def _send(self, fn) -> str:
        """Firma y envía una llamada a contrato; espera el recibo. Devuelve el hash o lanza si revierte."""
        tx = fn.build_transaction({"from": self.wallet, "nonce": self.w3.eth.get_transaction_count(self.wallet, "pending"),
                                   "gasPrice": self.w3.eth.gas_price, "chainId": self.w3.eth.chain_id})
        tx["gas"] = int(self.w3.eth.estimate_gas(tx) * GAS_BUFFER)
        signed = self.account.sign_transaction(tx)
        h = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        try:
            receipt = self.w3.eth.wait_for_transaction_receipt(h, timeout=45)
        except Exception:
            raise RuntimeError("la red no confirmó la transacción a tiempo (si es un fork viejo, reinícialo)")
        if receipt["status"] != 1:
            raise RuntimeError(f"la transacción {h.hex()} revirtió")
        return "0x" + h.hex().removeprefix("0x")

    def _once(self, idem_key: str, fn) -> ExecResult:
        if idem_key not in self._done:  # nunca se ejecuta dos veces
            try:
                self._done[idem_key] = fn()
            except Exception as e:
                log.exception("operación on-chain falló")
                self._done[idem_key] = ExecResult(False, "", f"falló en la red: {str(e)[:160]}", simulated=False)
        return self._done[idem_key]

    # --- contrato del adaptador
    def get_balances(self, wallet: str) -> dict[str, Decimal]:
        return {s: self._amount(s, self._balance_raw(s, wallet)) for s in (*TOKENS, USDT0)}

    def get_quote(self, base: str, quote: str) -> Quote:
        from app.belo_price import prices
        return Quote(base, quote, prices.rate(base, quote))

    def transfer(self, token, to, amount: Decimal, idem_key) -> ExecResult:
        def go():
            from web3 import Web3
            raw = self._units(token, amount)
            if self._balance_raw(token) < raw:
                return ExecResult(False, "", "saldo insuficiente", simulated=False)
            tx = self._send(self._token(token)[0].functions.transfer(Web3.to_checksum_address(to), raw))
            return ExecResult(True, tx, f"{amount} {token} → {to}", amount, simulated=False)
        return self._once(idem_key, go)

    def swap(self, from_token, to_token, amount: Decimal, min_out: Decimal, idem_key) -> ExecResult:
        def go():
            from web3 import Web3
            local = from_token if to_token == USDT0 else to_token
            if local not in POOLS or USDT0 not in (from_token, to_token):
                return ExecResult(False, "", f"no hay pool para {from_token}→{to_token}", simulated=False)
            pool = self.w3.eth.contract(Web3.to_checksum_address(POOLS[local]), abi=_pool_abi())
            coin = lambda addr: Web3.to_checksum_address(addr)  # noqa: E731
            coins = [coin(pool.functions.coins(i).call()) for i in (0, 1)]
            i, j = coins.index(coin(ADDRESSES[from_token])), coins.index(coin(ADDRESSES[to_token]))
            dx, min_dy = self._units(from_token, amount), self._units(to_token, min_out)
            if self._balance_raw(from_token) < dx:
                return ExecResult(False, "", "saldo insuficiente", simulated=False)
            src = self._token(from_token)[0]
            if src.functions.allowance(self.wallet, pool.address).call() < dx:
                self._send(src.functions.approve(pool.address, dx))
            before = self._balance_raw(to_token)
            try:
                tx = self._send(pool.functions.exchange(i, j, dx, min_dy))
            except Exception as e:
                # El pool revierte cuando la salida queda por debajo del mínimo (nuestra protección de deslizamiento).
                return ExecResult(False, "", f"el pool rechazó el swap (deslizamiento o liquidez): {str(e)[:100]}",
                                  simulated=False)
            out = self._amount(to_token, self._balance_raw(to_token) - before)
            return ExecResult(True, tx, f"{amount} {from_token} → {out} {to_token}", out, simulated=False)
        return self._once(idem_key, go)

    def status(self) -> dict:
        """Estado del nodo para /health. En un fork: su edad (con un RPC público, un fork viejo deja de minar)."""
        info = {"rpc": settings.onchain_rpc_url, "fork": self.is_fork, "block": self.w3.eth.block_number}
        if self.is_fork:
            try:
                node = self.w3.provider.make_request("anvil_nodeInfo", [])["result"]
                fork_block = node["forkConfig"]["forkBlockNumber"]
                ts = self.w3.eth.get_block(fork_block)["timestamp"]
                import time
                age = int((time.time() - ts) // 60)
                info.update(fork_block=fork_block, fork_age_min=age,
                            advice="reinicia el fork antes de la demo" if age > 45 else "ok")
            except Exception as e:
                info["error"] = str(e)[:120]
        return info

    # --- solo para el fork local
    def fund_from_pool(self, token: str, amount: Decimal) -> str:
        """Pone `amount` de `token` en la billetera tomándolo de la cuenta del pool (suplantación de Anvil)."""
        if not self.is_fork:
            raise RuntimeError("fund_from_pool solo existe en un fork local")
        from web3 import Web3
        holder = Web3.to_checksum_address(POOLS[token])
        self.w3.provider.make_request("anvil_setBalance", [holder, hex(10**18)])
        self.w3.provider.make_request("anvil_impersonateAccount", [holder])
        try:
            h = self._token(token)[0].functions.transfer(self.wallet, self._units(token, amount)).transact({"from": holder})
            self.w3.eth.wait_for_transaction_receipt(h)
        finally:
            self.w3.provider.make_request("anvil_stopImpersonatingAccount", [holder])
        return "0x" + h.hex().removeprefix("0x")
