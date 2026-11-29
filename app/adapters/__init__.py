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
        elif settings.adapter == "belo_mcp":  # NO probado: requiere cuenta developer de Belo
            from .belo_mcp import BeloMcpAdapter, HttpMcpClient
            if not (settings.belo_mcp_url and settings.belo_mcp_token):
                raise RuntimeError("ADAPTER=belo_mcp necesita BELO_MCP_URL y BELO_MCP_TOKEN en .env")
            _adapter = BeloMcpAdapter(HttpMcpClient(settings.belo_mcp_url, settings.belo_mcp_token))
        else:
            raise NotImplementedError(f"ADAPTER={settings.adapter} no está implementado")
    return _adapter
