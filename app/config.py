from decimal import Decimal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    adapter: str = "sim"
    database_url: str = "sqlite:///./envio_claro.db"
    public_base_url: str = "http://127.0.0.1:8000"  # para los enlaces de recibo que manda el bot

    # IA: auto = Anthropic, luego OpenAI, luego Bedrock (el primero con credenciales); si no hay, reglas locales
    llm_provider: str = "auto"                 # auto | anthropic | openai | bedrock | none
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    aws_region: str = "us-east-1"
    aws_bearer_token_bedrock: str = ""         # clave de API de Bedrock (la opción más simple)
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_session_token: str = ""
    # ID del modelo según el proveedor (en Bedrock, el ID o perfil de inferencia que muestre scripts/check_bedrock.py)
    model_interpreter: str = "claude-haiku-5-5"
    model_explainer: str = "claude-haiku-5-5"

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""  # opcional: restringe quién puede usar el bot

    onchain_quotes: bool = True        # lee el pool real de Curve (solo consulta); si falla, usa precios de Belo
    arbitrum_rpc_url: str = "https://arb1.arbitrum.io/rpc"
    # Ejecución on-chain (ADAPTER=onchain). Por defecto apunta al fork local de Anvil.
    onchain_rpc_url: str = "http://127.0.0.1:8545"
    onchain_label: str = "fork local de Arbitrum (Anvil)"   # cómo se nombra el modo en el recibo
    explorer_tx_url: str = ""                               # p. ej. https://arbiscan.io/tx/ (solo en mainnet real)
    wallet_private_key: str = ""                            # SOLO billetera de prueba, siempre en .env
    # ADAPTER=belo_mcp (no probado: requiere cuenta developer de Belo). Ver docs/BELO_MCP.md
    belo_mcp_url: str = ""
    belo_mcp_token: str = ""
    belo_price_offline: bool = False  # true = usa solo la foto de precios (tests y demo sin red)

    # Parámetros de la simulación (etiquetados como simulados en el recibo)
    sim_pool_fee: Decimal = Decimal("0.003")       # comisión estimada por swap (solo si no hay lectura del pool real)
    gas_estimate_usd: Decimal = Decimal("0.03")    # gas estimado en Arbitrum por envío
    sim_initial_colt: Decimal = Decimal("5000000")

    demo_user_name: str = "Andrés"
    demo_wallet: str = "0xAndresSim000000000000000000000000000001"


settings = Settings()
