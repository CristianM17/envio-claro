import os

# Antes de importar la app: base de pruebas aparte, sin LLM real, sin red.
os.environ.update(DATABASE_URL="sqlite:///./test_envio.db", ANTHROPIC_API_KEY="", OPENAI_API_KEY="", LLM_PROVIDER="none", AWS_BEARER_TOKEN_BEDROCK="", AWS_ACCESS_KEY_ID="",
                  AWS_SECRET_ACCESS_KEY="", BELO_PRICE_OFFLINE="true", ONCHAIN_QUOTES="false",
                  TELEGRAM_BOT_TOKEN="", TELEGRAM_CHAT_ID="")

import pytest  # noqa: E402

from app import adapters, belo_price, notify  # noqa: E402
from app.db import Base, SessionLocal, engine, init_db  # noqa: E402
from app.seed import seed_demo  # noqa: E402


@pytest.fixture
def db():
    Base.metadata.drop_all(engine)
    init_db()
    adapters._adapter = adapters.make_sim_adapter()
    notify.set_notifier(notify.Notifier())
    belo_price.prices._pairs = {}  # fuerza a recargar la foto
    session = SessionLocal()
    seed_demo(session)
    yield session
    session.close()


@pytest.fixture
def user(db):
    from app.models import User
    return db.query(User).first()
