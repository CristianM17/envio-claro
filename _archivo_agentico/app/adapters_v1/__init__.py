from app.config import settings

from .base import BankingAdapter, ExecResult, Quote
from .sim import SimAdapter

_adapter: BankingAdapter | None = None


def get_adapter() -> BankingAdapter:
    global _adapter
    if _adapter is None:
        if settings.adapter != "sim":
            raise NotImplementedError("Solo ADAPTER=sim está implementado por ahora")
        _adapter = SimAdapter()
    return _adapter
