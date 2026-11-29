"""Datos de demo: Laura, sus reglas, su arrendador y sus bolsillos. Solo datos simulados."""
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Budget, Payee, Pocket, Rule, User

JUAN_ADDRESS = "0xJuanArrendadorSim0000000000000000000001"


def seed_demo(db: Session) -> User:
    user = db.query(User).first()
    if user:
        return user
    user = User(name=settings.demo_user_name, wallet_address=settings.demo_wallet,
                telegram_chat_id=settings.telegram_chat_id or None)
    db.add(user)
    db.flush()
    db.add_all([
        Rule(user_id=user.id, kind="split_percent", params={"percent": "15", "pocket": "impuestos"},
             source_text="aparta 15% para impuestos"),
        Rule(user_id=user.id, kind="fixed_payment",
             params={"payee": "Juan", "amount_cop": "1200000", "convert_usd": "300"},
             source_text="paga el arriendo de 1,2 millones a Juan; convierte 300 USD a pesos digitales"),
        Payee(user_id=user.id, alias="Juan", address=JUAN_ADDRESS, allowlisted=True),
        Budget(user_id=user.id, period="month", limit_amount="1500", token="USDT0", spent="0"),
        *[Pocket(user_id=user.id, name=n, token="USDT0", balance="0") for n in ("impuestos", "fijos", "ahorro")],
    ])
    db.commit()
    return user
