import os

# Antes de importar la app: base de pruebas aparte, sin LLM real, sin horario.
os.environ.update(DATABASE_URL="sqlite:///./test_agente.db", ANTHROPIC_API_KEY="",
                  ENFORCE_SCHEDULE="false", TELEGRAM_BOT_TOKEN="", TELEGRAM_CHAT_ID="")

import pytest  # noqa: E402

from app import adapters, notify  # noqa: E402
from app.adapters.sim import SimAdapter  # noqa: E402
from app.db import Base, SessionLocal, engine, init_db  # noqa: E402
from app.seed import seed_demo  # noqa: E402


@pytest.fixture
def db():
    Base.metadata.drop_all(engine)
    init_db()
    adapters._adapter = SimAdapter()
    notify.set_notifier(notify.Notifier())
    session = SessionLocal()
    seed_demo(session)
    yield session
    session.close()


@pytest.fixture
def user(db):
    from app.models import User
    return db.query(User).first()
