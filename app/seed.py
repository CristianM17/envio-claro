"""Datos de demo: Andrés (Medellín) y su mamá Marta (Córdoba, Argentina). Solo personas simuladas."""
from sqlalchemy.orm import Session

from app.adapters import get_adapter
from app.config import settings
from app.models import Recipient, User
from app.transfers import sim_address


def seed_demo(db: Session) -> User:
    user = db.query(User).first()
    if user:
        return user
    wallet = get_adapter().wallet if settings.adapter == "onchain" else settings.demo_wallet  # la billetera que firma
    user = User(name=settings.demo_user_name, wallet_address=wallet, country="CO",
                telegram_chat_id=settings.telegram_chat_id or None)
    db.add(user)
    db.flush()
    db.add(Recipient(user_id=user.id, alias="Marta", country="AR", verified=True, wallet_address=sim_address("Marta"),
                     keywords=["mamá", "mama", "madre", "mi vieja", "mamita"]))
    db.commit()
    return user
