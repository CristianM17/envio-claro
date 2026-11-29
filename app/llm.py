"""Capa mínima de IA con proveedor intercambiable: Anthropic, OpenAI, Amazon Bedrock o ninguno.

El resto del código no sabe qué proveedor hay. Si no hay ninguno (o falla), quien llama usa sus reglas locales.
"""
import json
import os

from app.config import settings


def provider() -> str:
    """'anthropic' | 'openai' | 'bedrock' | 'none'. Con LLM_PROVIDER=auto usa el primero que tenga credenciales."""
    want = settings.llm_provider.lower()
    if want in ("anthropic", "openai", "bedrock", "none"):
        return want
    if settings.anthropic_api_key:
        return "anthropic"
    if settings.openai_api_key:
        return "openai"
    if settings.aws_bearer_token_bedrock or (settings.aws_access_key_id and settings.aws_secret_access_key):
        return "bedrock"
    return "none"


def _bedrock_client():
    import boto3
    if settings.aws_bearer_token_bedrock:  # clave de API de Bedrock: boto3 la lee del entorno
        os.environ["AWS_BEARER_TOKEN_BEDROCK"] = settings.aws_bearer_token_bedrock
    kwargs = {"region_name": settings.aws_region}
    if settings.aws_access_key_id and settings.aws_secret_access_key:
        kwargs.update(aws_access_key_id=settings.aws_access_key_id, aws_secret_access_key=settings.aws_secret_access_key)
        if settings.aws_session_token:
            kwargs["aws_session_token"] = settings.aws_session_token
    return boto3.client("bedrock-runtime", **kwargs)


def _openai_client():
    from openai import OpenAI
    return OpenAI(api_key=settings.openai_api_key, timeout=30)


def tool_call(model: str, system: str, user: str, tool: dict, max_tokens: int = 400) -> dict:
    """Pide al modelo que responda llamando a `tool` (nombre, descripción, input_schema). Devuelve sus argumentos."""
    p = provider()
    if p == "anthropic":
        import anthropic
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        resp = client.messages.create(model=model, max_tokens=max_tokens, system=system, tools=[tool],
                                      tool_choice={"type": "tool", "name": tool["name"]},
                                      messages=[{"role": "user", "content": user}])
        return next(b.input for b in resp.content if b.type == "tool_use")
    if p == "openai":
        resp = _openai_client().chat.completions.create(
            model=model, max_completion_tokens=max_tokens + 600,  # margen por si el modelo razona antes de responder
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            tools=[{"type": "function", "function": {"name": tool["name"], "description": tool["description"],
                                                     "parameters": tool["input_schema"]}}],
            tool_choice={"type": "function", "function": {"name": tool["name"]}})
        calls = resp.choices[0].message.tool_calls
        if not calls:
            raise RuntimeError("el modelo no llamó a la herramienta")
        return json.loads(calls[0].function.arguments)
    if p == "bedrock":
        client = _bedrock_client()
        spec = {"tools": [{"toolSpec": {"name": tool["name"], "description": tool["description"],
                                        "inputSchema": {"json": tool["input_schema"]}}}]}
        args = dict(modelId=model, system=[{"text": system}], messages=[{"role": "user", "content": [{"text": user}]}],
                    inferenceConfig={"maxTokens": max_tokens})
        try:  # forzar la herramienta; si el modelo no lo soporta, se reintenta sin forzar
            resp = client.converse(**args, toolConfig={**spec, "toolChoice": {"tool": {"name": tool["name"]}}})
        except Exception:
            resp = client.converse(**args, toolConfig=spec)
        for part in resp["output"]["message"]["content"]:
            if "toolUse" in part:
                return part["toolUse"]["input"]
        raise RuntimeError("el modelo no llamó a la herramienta")
    raise RuntimeError("no hay proveedor de IA configurado")


def text(model: str, system: str, user: str, max_tokens: int = 350) -> str:
    p = provider()
    if p == "anthropic":
        import anthropic
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        resp = client.messages.create(model=model, max_tokens=max_tokens, system=system,
                                      messages=[{"role": "user", "content": user}])
        return "".join(b.text for b in resp.content if b.type == "text").strip()
    if p == "openai":
        resp = _openai_client().chat.completions.create(
            model=model, max_completion_tokens=max_tokens + 600,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        return (resp.choices[0].message.content or "").strip()
    if p == "bedrock":
        resp = _bedrock_client().converse(modelId=model, system=[{"text": system}],
                                          messages=[{"role": "user", "content": [{"text": user}]}],
                                          inferenceConfig={"maxTokens": max_tokens})
        return "".join(part.get("text", "") for part in resp["output"]["message"]["content"]).strip()
    raise RuntimeError("no hay proveedor de IA configurado")
