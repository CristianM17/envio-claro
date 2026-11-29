from app.config import settings

from .base import BankingAdapter, ExecResult, Quote
from .sim import SimAdapter

_adapter: BankingAdapter | None = None


def make_sim_adapter() -> SimAdapter:
    return SimAdapter(settings.demo_wallet, {"COLt": settings.sim_initial_colt})


def get_adapter() -> BankingAdapter:
    global _adapter
    if _adapter is None:
        if settings.adapter == "sim":
            _adapter = make_sim_adapter()
        elif settings.adapter == "onchain":
            from .onchain import OnchainAdapter
            _adapter = OnchainAdapter()
        else:
            raise NotImplementedError(f"ADAPTER={settings.adapter} no está implementado")
    return _adapter
