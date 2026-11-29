"""Fondea la billetera de prueba en el FORK local de Anvil (no gasta nada real).

Toma COLt de la cuenta del pool de Curve (suplantación de Anvil) y lo deja en la billetera que firma.
Uso:  python scripts/fund_fork.py [monto_COLt]      (por defecto 5.000.000)
Requiere: docker compose -f docker-compose.anvil.yml up -d   y   ADAPTER=onchain en .env
"""
import os
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("ADAPTER", "onchain")

from app.adapters.onchain import OnchainAdapter  # noqa: E402

amount = Decimal(sys.argv[1]) if len(sys.argv) > 1 else Decimal(5_000_000)
a = OnchainAdapter()
if not a.is_fork:
    sys.exit("✗ Este script solo funciona contra un fork local de Anvil.")
print("Billetera de prueba:", a.wallet)
print("ETH (gas):", a.w3.from_wei(a.w3.eth.get_balance(a.wallet), "ether"))
print("Saldos antes:", {k: str(v) for k, v in a.get_balances(a.wallet).items()})
tx = a.fund_from_pool("COLt", amount)
print(f"✓ Fondeada con {amount} COLt (tx {tx[:18]}…)")
print("Saldos después:", {k: str(v) for k, v in a.get_balances(a.wallet).items()})
